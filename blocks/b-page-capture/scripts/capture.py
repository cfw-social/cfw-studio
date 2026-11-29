#!/usr/bin/env python3
"""Full-page screenshots of public web pages, taken with headless Chrome.

Reads a pages.json list of {"id", "url"}, refuses anything that is not a public https page,
runs one Chrome per page with a fresh temporary profile, and writes <outdir>/<id>.png plus
a captures.json index. Exit codes: 0 ok, 1 failed, 2 bad usage or an unsafe page or path,
3 Chrome is missing. See ../README.md.
"""
import argparse
import datetime
import hashlib
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

MAX_PAGES = 20
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")  # used with fullmatch
CONTROL_RE = re.compile("[\x00-\x20\x7f\x85  ]")  # also space: a URL holds none
LABEL_RE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
# A host whose LAST label is a number is an IP address in disguise (127.1, 0x7f.1, 2130706433, 0xc0.0xa8.1.1) or
# an invalid host: a browser reads it as an address. A number is decimal digits or 0x and hex digits. A real
# name made only of the letters a to f, such as bad.cafe, ends in a word and is not refused here.
NUMERIC_LABEL_RE = re.compile(r"[0-9]+|0x[0-9a-f]*")  # used with fullmatch
ALLOW_HOSTS = ("127.0.0.1", "localhost")
PNG_SIG = b"\x89PNG\r\n\x1a\n"
MAX_PAGES_FILE = 64 * 1024
MAX_URL = 2000
CHROME_FLAGS = ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                "--no-default-browser-check"]


class Stop(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def clean(value, limit=600):
    return re.sub("[\x00-\x1f\x7f\x85  ]", " ", str(value))[:limit]


def inside(path, root):
    return path.resolve().is_relative_to(root)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def place(tmp_path, target, work):
    """Move a finished temporary file onto target. Refuses a target that is a link."""
    if os.path.islink(target):
        raise Stop("%s is a symbolic link; refusing to write through it" % target.name, 2)
    os.replace(tmp_path, target)
    if not target.resolve().is_relative_to(work):
        raise Stop("the written file is not inside the work folder", 2)


# ---------------------------------------------------------------- the page rules

def resolve_host(host, port):
    """All addresses a host resolves to. Tests replace this."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})


def address_is_public(text):
    try:
        addr = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not (addr.is_multicast or addr.is_loopback or addr.is_link_local
                                   or addr.is_private or addr.is_reserved or addr.is_unspecified)


def check_id(value):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise Stop("a page id must match [a-z0-9][a-z0-9-]{0,40}", 2)
    return value


def check_url(url, allow_hosts=(), resolver=None):
    """Return (url, host, pin_ip or None). Raises Stop(…, 2) for any url that is not allowed."""
    resolver = resolver or resolve_host
    if not isinstance(url, str) or not url or len(url) > MAX_URL or CONTROL_RE.search(url):
        raise Stop("a page url must be one line of text with no spaces", 2)
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        raise Stop("a page url could not be read", 2)
    scheme = parts.scheme.lower()
    if scheme not in ("https", "http"):
        raise Stop("only https pages can be captured (not %s:)" % clean(scheme or "a relative url", 40), 2)
    if "@" in parts.netloc:
        raise Stop("a page url may not hold a user name or password", 2)
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise Stop("a page url needs a host name", 2)
    if host in allow_hosts:
        if port is not None and not 1 <= port <= 65535:
            raise Stop("a page url has a bad port", 2)
        return url, host, None
    if scheme != "https":
        raise Stop("only https pages can be captured; http is allowed only for an --allow-host", 2)
    if port not in (None, 443):
        raise Stop("an https page must use the standard port", 2)
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local") or host.endswith(".internal"):
        raise Stop("local host names are refused", 2)
    if ":" in host or NUMERIC_LABEL_RE.fullmatch(host.rsplit(".", 1)[-1]):
        raise Stop("a page url must use a host name, not an IP address", 2)
    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        raise Stop("use the punycode form of the host name", 2)
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not all(LABEL_RE.fullmatch(x) for x in labels):
        raise Stop("the host name is not a public host name", 2)
    try:
        addrs = resolver(host, 443)
    except (OSError, UnicodeError) as err:
        raise Stop("the host %s did not resolve (%s); refusing" % (host, clean(err, 100)), 2)
    if not addrs:
        raise Stop("the host %s did not resolve; refusing" % host, 2)
    for addr in addrs:
        if not address_is_public(addr):
            raise Stop("the host %s resolves to a private or reserved address; refusing" % host, 2)
    v4 = [a for a in addrs if ":" not in a]
    pin = v4[0] if v4 else "[%s]" % addrs[0]
    return url, host, pin


def read_pages(path, work, allow_hosts, resolver=None):
    if not inside(path, work):
        raise Stop("--pages must be inside the work folder", 2)
    if not path.is_file():
        raise Stop("--pages file not found", 2)
    if path.stat().st_size > MAX_PAGES_FILE:
        raise Stop("--pages file is larger than %d bytes" % MAX_PAGES_FILE, 2)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Stop("--pages file is not valid JSON", 2)
    if not isinstance(data, list) or not data:
        raise Stop("--pages must be a JSON list of {\"id\", \"url\"} with at least one page", 2)
    if len(data) > MAX_PAGES:
        raise Stop("--pages lists %d pages; the most is %d" % (len(data), MAX_PAGES), 2)
    pages, seen = [], set()
    for i, item in enumerate(data, 1):
        if not isinstance(item, dict) or set(item) != {"id", "url"}:
            raise Stop("page %d must be an object with exactly the keys id and url" % i, 2)
        pid = check_id(item["id"])
        if pid in seen:
            raise Stop("page id %s is used twice" % pid, 2)
        seen.add(pid)
        try:
            url, host, pin = check_url(item["url"], allow_hosts, resolver)
        except Stop as stop:
            raise Stop("page %s: %s" % (pid, stop), stop.code)
        pages.append({"id": pid, "url": url, "host": host, "pin": pin})
    return pages


# ---------------------------------------------------------------- finding Chrome

def chrome_candidates(platform, env):
    """Ordered places to look, after --chrome and CHROME_BIN. ("path", p) or ("name", n)."""
    if platform == "darwin":
        return [("path", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                ("path", "/Applications/Chromium.app/Contents/MacOS/Chromium")]
    if platform.startswith("win"):
        out = []
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = env.get(var)
            if base:
                out.append(("path", str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")))
        base = env.get("LOCALAPPDATA")
        if base:
            out.append(("path", str(Path(base) / "Chromium" / "Application" / "chrome.exe")))
        return out
    return [("name", "google-chrome"), ("name", "chromium"), ("name", "chromium-browser")]


def find_chrome(chrome_arg=None, env=None, platform=None, which=shutil.which, isfile=os.path.isfile):
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    tried = []

    def usable(path):
        return isfile(path) and os.access(path, os.X_OK)

    if chrome_arg:
        tried.append("--chrome %s" % chrome_arg)
        if usable(chrome_arg):
            return chrome_arg
        raise Stop("Chrome was not found at --chrome. Tried: %s" % "; ".join(tried), 3)
    if env.get("CHROME_BIN"):
        tried.append("CHROME_BIN %s" % env["CHROME_BIN"])
        if usable(env["CHROME_BIN"]):
            return env["CHROME_BIN"]
        raise Stop("Chrome was not found at CHROME_BIN. Tried: %s" % "; ".join(tried), 3)
    for kind, value in chrome_candidates(platform, env):
        tried.append(value)
        if kind == "path":
            if usable(value):
                return value
        else:
            found = which(value)
            if found:
                return found
    raise Stop("Chrome was not found. Install Google Chrome or Chromium, or pass --chrome. Tried: %s"
               % "; ".join(tried), 3)


def chrome_version(chrome):
    try:
        proc = subprocess.run([chrome, "--version"], capture_output=True, text=True, shell=False, timeout=30)
        text = clean(proc.stdout.strip().splitlines()[0]) if proc.returncode == 0 and proc.stdout.strip() else ""
        return text or "not reported"
    except (OSError, subprocess.TimeoutExpired):
        return "not reported"


# ---------------------------------------------------------------- taking the shot

def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != PNG_SIG or head[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return (w, h) if w > 0 and h > 0 else None


def run_chrome(cmd, timeout_s):
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.PIPE, "shell": False}
    if os.name == "posix":
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kwargs)
    try:
        _, err = proc.communicate(timeout=timeout_s)
        return proc.returncode, err.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        try:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except OSError:
            pass
        try:
            proc.communicate(timeout=10)
        except (subprocess.TimeoutExpired, OSError):
            pass
        raise Stop("Chrome took longer than %d s and was stopped" % timeout_s, 1)


def capture_one(chrome, page, work, outdir, args):
    """Capture one page. Returns the captures.json row and the seconds taken."""
    profile = Path(tempfile.mkdtemp(dir=work, prefix=".b-page-capture-"))
    started = time.monotonic()
    try:
        shot = profile / "shot.png"
        cmd = [chrome] + CHROME_FLAGS + [
            "--user-data-dir=%s" % (profile / "profile"),
            "--force-device-scale-factor=%s" % args.scale,
            "--window-size=%d,%d" % (args.width, args.height),
            "--virtual-time-budget=%d" % args.wait_ms,
            "--screenshot=%s" % shot]
        if page["pin"]:  # keep Chrome on the address that passed the check
            cmd.append("--host-resolver-rules=MAP %s %s" % (page["host"], page["pin"]))
        cmd.append(page["url"])
        code, err = run_chrome(cmd, args.timeout)
        size = png_size(shot) if shot.is_file() else None
        if size is None:
            tail = (err.strip().splitlines() or ["no message"])[-1]
            raise Stop("Chrome exited %s and made no screenshot: %s" % (code, clean(tail, 200)), 1)
        target = outdir / (page["id"] + ".png")
        place(shot, target, work)
        elapsed = time.monotonic() - started
        return {"id": page["id"], "url": page["url"], "file": str(target.relative_to(work)),
                "width": size[0], "height": size[1], "sha256": sha256_file(target),
                "bytes": target.stat().st_size, "chrome": args.chrome_version,
                "captured_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, elapsed
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def contact_sheet(rows, work, target):
    """Tile the top of every capture, labelled by id when ffmpeg can draw text. Returns a note."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return "contact sheet skipped: ffmpeg is not installed"
    labels = False
    try:
        out = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-filters"], capture_output=True, text=True,
                             shell=False, timeout=30).stdout
        labels = " drawtext " in out
    except (OSError, subprocess.TimeoutExpired):
        pass
    cols = min(5, len(rows))
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file"]
    chains = []
    for i, row in enumerate(rows):
        cmd += ["-i", str(work / row["file"])]
        chain = "[%d:v]crop=iw:min(ih\\,iw*3/2):0:0,scale=320:480" % i
        if labels:
            chain += (",drawtext=text='%s':x=8:y=8:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=6"
                      % row["id"])
        chains.append(chain + "[t%d]" % i)
    if len(rows) == 1:
        graph = chains[0].replace("[t0]", "[out]")
    else:
        layout = "|".join("%s_%s" % ("+".join(["w0"] * (i % cols)) or "0", "+".join(["h0"] * (i // cols)) or "0")
                          for i in range(len(rows)))
        graph = ";".join(chains) + ";" + "".join("[t%d]" % i for i in range(len(rows))) + \
            "xstack=inputs=%d:layout=%s:fill=white[out]" % (len(rows), layout)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".b-page-capture-", suffix=".jpg")
    os.close(fd)
    try:
        cmd += ["-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-q:v", "3", tmp]
        proc = subprocess.run(cmd, capture_output=True, text=True, shell=False, timeout=120)
        if proc.returncode != 0 or os.path.getsize(tmp) == 0:
            tail = (proc.stderr.strip().splitlines() or ["no message"])[-1]
            raise Stop("ffmpeg could not make the contact sheet: " + clean(tail, 200), 1)
        place(Path(tmp), target, work)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return "" if labels else "contact sheet has no labels (this ffmpeg has no drawtext); tiles follow captures.json order"


# ---------------------------------------------------------------- the run

def number(text, low, high, name):
    try:
        value = float(text)
    except ValueError:
        raise Stop("%s must be a number" % name, 2)
    if not low <= value <= high:
        raise Stop("%s must be between %g and %g" % (name, low, high), 2)
    return value


def run(args):
    work = Path.cwd().resolve()
    allow = []
    for host in args.allow_host:
        if host not in ALLOW_HOSTS:
            raise Stop("--allow-host accepts only %s" % " or ".join(ALLOW_HOSTS), 2)
        allow.append(host)
    args.width = int(number(args.width, 200, 3000, "--width"))
    args.height = int(number(args.height, 400, 16000, "--height"))
    scale = number(args.scale, 1, 3, "--scale")
    args.scale = int(scale) if scale == int(scale) else scale
    if args.height * scale > 16384:
        raise Stop("--height times --scale may not pass 16384 (Chrome's limit)", 2)
    args.wait_ms = int(number(args.wait_ms, 0, 30000, "--wait-ms"))
    args.timeout = int(number(args.timeout, 10, 300, "--timeout"))
    pages = read_pages(Path(args.pages), work, allow)
    outdir = Path(args.outdir)
    outdir = (outdir if outdir.is_absolute() else work / outdir)
    if not inside(outdir, work) or outdir.resolve() == work:
        raise Stop("--outdir must be a folder inside the work folder", 2)
    index = Path(args.index) if args.index else outdir.parent / "captures.json"
    index = index if index.is_absolute() else work / index
    if not inside(index.parent, work) or not inside(index, work):
        raise Stop("the index file must be inside the work folder (pass --index)", 2)
    sheet = None
    if args.contact_sheet:
        sheet = Path(args.contact_sheet)
        sheet = sheet if sheet.is_absolute() else work / sheet
        if not inside(sheet, work) or sheet.suffix.lower() not in (".jpg", ".jpeg"):
            raise Stop("--contact-sheet must be a .jpg inside the work folder", 2)
    chrome = find_chrome(args.chrome)
    outdir.mkdir(parents=True, exist_ok=True)
    if not inside(outdir, work):
        raise Stop("--outdir must be a folder inside the work folder", 2)
    outdir = outdir.resolve()
    args.chrome_version = chrome_version(chrome)
    rows, failed = [], []
    for page in pages:
        try:
            row, secs = capture_one(chrome, page, work, outdir, args)
        except Stop as stop:
            if stop.code != 1:
                raise
            failed.append({"id": page["id"], "reason": clean(stop, 300)})
            print("failed %s: %s" % (page["id"], clean(stop, 300)))
            continue
        rows.append(row)
        print("ok %s %dx%d %d bytes %.1f s" % (row["id"], row["width"], row["height"], row["bytes"], secs))
    doc = {"capture_version": 1, "pages": rows}
    if failed:
        doc["failed"] = failed
    fd, tmp = tempfile.mkstemp(dir=index.parent, prefix=".b-page-capture-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    try:
        place(Path(tmp), index, work)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(str(index.relative_to(work)))
    if sheet and rows:
        note = contact_sheet(rows, work, sheet)
        if note:
            print("note: " + note)
        if not note.startswith("contact sheet skipped"):
            print(str(sheet.relative_to(work)))
    if failed:
        raise Stop("%d of %d pages failed" % (len(failed), len(pages)), 1)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print("b-page-capture: %s" % clean(message), file=sys.stderr)
        sys.exit(2)


def main(argv=None):
    p = Parser(description="Full-page screenshots of public https pages, taken with headless Chrome.")
    p.add_argument("--pages", required=True, help="pages.json inside the work folder: [{\"id\", \"url\"}], at most 20")
    p.add_argument("--outdir", required=True, help="folder for <id>.png, inside the work folder")
    p.add_argument("--index", help="captures.json to write (default: captures.json beside --outdir)")
    p.add_argument("--width", default="1280", help="window width in CSS pixels (default 1280)")
    p.add_argument("--height", default="5000", help="window height in CSS pixels (default 5000)")
    p.add_argument("--scale", default="2", help="device scale factor, 1 to 3 (default 2)")
    p.add_argument("--wait-ms", default="4000", help="virtual time Chrome gives the page to load (default 4000)")
    p.add_argument("--timeout", default="60", help="seconds before one Chrome run is stopped (default 60)")
    p.add_argument("--chrome", help="path to Chrome or Chromium (default: CHROME_BIN, then the usual places)")
    p.add_argument("--allow-host", action="append", default=[],
                   help="127.0.0.1 or localhost: allow plain http for that host (tests, or your own page)")
    p.add_argument("--contact-sheet", help="write a .jpg tile of every capture's top, labelled by id (needs ffmpeg)")
    args = p.parse_args(argv)
    try:
        run(args)
    except Stop as stop:
        print("b-page-capture: %s" % clean(stop), file=sys.stderr)
        return stop.code
    except Exception as err:  # last resort: one fixed line, no traceback
        print("b-page-capture: unexpected failure (%s)" % type(err).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
