#!/usr/bin/env python3
"""Draw the finished plan as storyboard pages: PNG pictures a person can read on a phone.

  python3 draw_plan.py [--plan prior/remake_plan.json] [--script prior/script.md] [--breakdown prior/breakdown.json]
          [--brief brief.json] [--saves saves] [--work work] [--blocks-dir DIR] [--effects-dir DIR] [--chrome PATH]

It reads only our own words: the plan (checked again first), our script and, for the colours and the name, the brand
in brief.json. Page 1 is the overview (length, parts, what you film, what your bot makes). The next pages show each
part in order: the words we say and one row for each visual (plan_pages.py lays them out). 2 to 12 pages, each
1080x1920. Nothing is left out: a plan that needs more than 12 pages is refused.
The block b-page-capture takes the pictures. It is run by path (this script imports nothing from it). The pages are
served on 127.0.0.1 only, from memory, and the server stops when the pictures are taken.
Nothing goes to saves/ before every page was drawn and checked. pages.json is written last, with a hash of the plan and
the script, so step 4 refuses pages that were drawn from older ones.
Exit 0 done, 1 the plan or a page failed, 2 bad input, 3 the block or the browser is missing.
"""
import argparse
import contextlib
import errno
import hashlib
import http.server
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import validate_breakdown  # noqa: E402
from check_plan import DEFAULT_BLOCKS, DEFAULT_EFFECTS  # noqa: E402
from check_script_shape import MAX_TOLERANCE, shape_problems  # noqa: E402
from plan_look import colours  # noqa: E402
from plan_pages import H, W, lay_out, page_html  # noqa: E402
from plan_schema import validate_plan  # noqa: E402
from rp_common import Stop, main, read_bytes, read_json, read_text, rel, resolve, work_root, write_atomic, write_json  # noqa: E402

MIN_PAGES, MAX_PAGES = 2, 12


def serve(pages):
    """Serve these pages and nothing else, from memory, on this computer only."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - the name http.server calls
            data = pages.get(self.path)
            self.send_response(200 if data else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data or b"")))
            self.end_headers()
            self.wfile.write(data or b"")

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def drawn_from(plan, words):
    """One hash of the plan and the script that the pages show. The same plan and words, written another way, give the same hash."""
    plan = json.loads(json.dumps(plan), parse_int=float)
    return hashlib.sha256(json.dumps([plan, words.replace("\r\n", "\n").strip("\ufeff\n")], sort_keys=True).encode("utf-8")).hexdigest()


@contextlib.contextmanager
def writing(root, name):
    """Turn a write that the system refused into one plain line that names the real reason."""
    try:
        yield
    except OSError as e:
        path = folder = resolve(root, name)
        while not os.path.isdir(folder):
            folder = os.path.dirname(folder)
        if errno.errorcode.get(e.errno) in ("ENOSPC", "EDQUOT"):
            raise Stop("cannot write %s: the disk is full. Free some space, then draw the pages again" % name, 1)
        if e.errno == errno.EROFS or not os.access(folder, os.W_OK):
            raise Stop("cannot write %s: the folder is read-only. Allow writing to it, then draw the pages again" % name, 1)
        if isinstance(e, PermissionError) and os.path.exists(path):
            raise Stop("cannot replace %s: close the program that has it open, then draw the pages again" % name, 1)
        raise Stop("cannot write %s: %s" % (name, e.strerror or "the system refused it"), 1)


def png_size(data):
    return struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 24 else None


def take_pictures(root, folder, documents, blocks_dir, chrome):
    """One PNG for each document, through b-page-capture. Returns their bytes, checked."""
    script = os.path.join(blocks_dir, "b-page-capture", "scripts", "capture.py")
    if not os.path.isfile(script):
        raise Stop("b-page-capture is missing under the blocks folder", 3)
    ids = ["page-%d" % n for n in range(1, len(documents) + 1)]
    server = serve({"/%s.html" % i: d for i, d in zip(ids, documents)})
    try:
        base = "http://127.0.0.1:%d" % server.server_address[1]
        with writing(root, folder):
            write_json(root, folder + "/pages.json", [{"id": i, "url": "%s/%s.html" % (base, i)} for i in ids])
        cmd = [sys.executable, "-I", script, "--pages", folder + "/pages.json", "--outdir", folder + "/shots", "--allow-host", "127.0.0.1",
               "--width", str(W), "--height", str(H), "--scale", "1", "--wait-ms", "500"] + (["--chrome", chrome] if chrome else [])
        try:
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, errors="replace", timeout=90 * len(ids) + 60,
                               stdin=subprocess.DEVNULL)
        except (subprocess.TimeoutExpired, OSError):
            raise Stop("the pages could not be drawn: the capture block did not finish", 1)
    finally:
        server.shutdown()
        server.server_close()
    if p.returncode:
        lines = [l for l in (p.stdout + "\n" + p.stderr).splitlines() if l.strip()]
        why = re.sub(r"[\x00-\x1f\x7f]+", " ", lines[-1])[:200] if lines else "no message"
        raise Stop("the pages could not be drawn: %s" % why, 3 if p.returncode == 3 else 1)
    pictures = [read_bytes(resolve(root, "%s/shots/%s.png" % (folder, i), must_exist=True, kind="file"), 20_000_000) for i in ids]
    for i, data in zip(ids, pictures):
        if png_size(data) != (W, H):
            raise Stop("%s is not %dx%d" % (i, W, H), 1)
    if len({hashlib.sha256(d).digest() for d in pictures}) != len(pictures):
        raise Stop("two pages came out as the same picture", 1)
    return pictures


def run(argv):
    ap = argparse.ArgumentParser(prog="draw_plan.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", default="prior/remake_plan.json")
    ap.add_argument("--script", default="prior/script.md")
    ap.add_argument("--breakdown", default="prior/breakdown.json")
    ap.add_argument("--brief", default="brief.json")
    ap.add_argument("--saves", default="saves")
    ap.add_argument("--work", default="work")
    ap.add_argument("--blocks-dir", default=DEFAULT_BLOCKS)
    ap.add_argument("--effects-dir", default=DEFAULT_EFFECTS)
    ap.add_argument("--chrome")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    names = ["%s/page_%d.png" % (a.saves, n) for n in range(1, MAX_PAGES + 1)] + [a.saves + "/pages.json"]
    for name in names:
        resolve(root, name, kind="file")
    breakdown = validate_breakdown(read_json(root, a.breakdown))
    words = read_text(root, a.script, 200_000).replace("\r\n", "\n")
    plan = validate_plan(read_json(root, a.plan), breakdown, a.effects_dir, words)
    problems, paragraphs, _total = shape_problems(breakdown, words, MAX_TOLERANCE)
    if problems:
        raise Stop(problems[0], 1)
    brief = read_json(root, a.brief) if os.path.exists(resolve(root, a.brief)) else {}
    brand = brief.get("brand") if isinstance(brief, dict) and isinstance(brief.get("brand"), dict) else {}
    title = brand.get("name") if isinstance(brand.get("name"), str) else ""
    pages = lay_out(plan, paragraphs, "".join(c if c.isprintable() else " " for c in title))
    if not MIN_PAGES <= len(pages) <= MAX_PAGES:
        raise Stop("the plan has %d visuals and needs %d pages; this recipe draws at most %d. Join short visuals in the plan "
                   "and check it again" % (len(plan["visuals"]), len(pages), MAX_PAGES), 1)
    paint = colours(brand)
    documents = [page_html(pieces, n, len(pages), paint) for n, pieces in enumerate(pages, 1)]
    with writing(root, a.work):
        os.makedirs(resolve(root, a.work), exist_ok=True)
        folder = tempfile.mkdtemp(prefix="plan-pages-", dir=resolve(root, a.work, kind="dir"))
    try:
        pictures = take_pictures(root, rel(root, folder), documents, a.blocks_dir, a.chrome)
    finally:
        shutil.rmtree(folder, ignore_errors=True)            # no picture stays under work/: the clean-up check of step 1 forbids it
    rows = [{"n": n, "file": "page_%d.png" % n, "sha256": hashlib.sha256(d).hexdigest(), "bytes": len(d),
             "beats": list(dict.fromkeys(p.part for _, p in pieces if p.part)), "visuals": [p.visual for _, p in pieces if p.visual]}
            for n, (d, pieces) in enumerate(zip(pictures, pages), 1)]
    for name, data in zip(names, pictures):
        with writing(root, name):
            write_atomic(root, name, data)
    for name in names[len(pictures):MAX_PAGES]:
        if os.path.exists(resolve(root, name)):
            with writing(root, name):
                os.remove(resolve(root, name))               # a shorter plan must not leave an old page behind
    with writing(root, names[-1]):
        write_json(root, names[-1], {"pages_version": 1, "count": len(rows), "width": W, "height": H, "drawn_from": drawn_from(plan, words), "pages": rows})
    print("PAGES: %d drawn, %dx%d" % (len(rows), W, H))
    return 0


if __name__ == "__main__":
    main(run)
