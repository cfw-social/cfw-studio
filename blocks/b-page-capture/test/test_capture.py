"""Tests for scripts/capture.py. No network: names are resolved by a stand-in, Chrome is a
small fake program, and one real test uses a local http.server with the real Chrome if one
is installed (it is skipped by name when none is found).
Run: python3 -I -m unittest discover -s blocks/b-page-capture/test -v"""
import http.server
import importlib.util
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "capture.py"
spec = importlib.util.spec_from_file_location("capture", SCRIPT)
cap = importlib.util.module_from_spec(spec)
sys.modules["capture"] = cap
spec.loader.exec_module(cap)


def png_bytes(w=8, h=6):
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    raw = b"".join(b"\x00" + b"\xff\x80\x00" * w for _ in range(h))
    return (cap.PNG_SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


FAKE_CHROME = '''#!{py}
import sys, os
a = sys.argv[1:]
if "--version" in a:
    print("Fake Chrome 9.9.9"); sys.exit(0)
if os.environ.get("FAKE_ARGS"):
    open(os.environ["FAKE_ARGS"], "w").write("\\n".join(a))
if {mode!r} == "fail":
    sys.stderr.write("boom\\n"); sys.exit(4)
if {mode!r} == "hang":
    import time; time.sleep(60)
shot = [x for x in a if x.startswith("--screenshot=")][0].split("=", 1)[1]
open(shot, "wb").write(open({png!r}, "rb").read())
'''


def public(host, port):
    return ["140.82.112.3"]


def fake_chrome(directory, mode="ok", name="fakechrome"):
    png = Path(directory) / "tiny.png"
    png.write_bytes(png_bytes())
    path = Path(directory) / name
    path.write_text(FAKE_CHROME.format(py=sys.executable, mode=mode, png=str(png)))
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


class Stopped(unittest.TestCase):
    def refuses(self, url, code=2, allow=(), resolver=public):
        with self.assertRaises(cap.Stop) as ctx:
            cap.check_url(url, allow, resolver)
        self.assertEqual(ctx.exception.code, code)
        return str(ctx.exception)


class TestUrlRules(Stopped):
    def test_public_https_is_allowed_and_pinned(self):
        url, host, pin = cap.check_url("https://github.com/topics/x?a=1#b", (), public)
        self.assertEqual((host, pin), ("github.com", "140.82.112.3"))

    def test_http_refused_for_a_public_host(self):
        self.refuses("http://github.com/")

    def test_other_schemes_refused(self):
        for url in ("file:///etc/passwd", "data:text/html,hi", "javascript:alert(1)", "ftp://github.com/x",
                    "github.com/x", "//github.com/x"):
            with self.subTest(url=url):
                self.refuses(url)

    def test_localhost_names_refused(self):
        for url in ("https://localhost/", "https://app.localhost/", "https://printer.local/", "https://x.internal/"):
            with self.subTest(url=url):
                self.refuses(url)

    def test_numeric_and_ip_hosts_refused(self):
        for url in ("https://127.0.0.1/", "https://10.0.0.5/", "https://172.16.0.1/", "https://192.168.1.1/",
                    "https://169.254.169.254/latest", "https://8.8.8.8/", "https://[::1]/", "https://[fe80::1]/",
                    "https://2130706433/", "https://0x7f.1/", "https://127.1/", "https://0xc0.0xa8.1.1/",
                    "https://0x7f000001/", "https://0177.0.0.1/"):
            with self.subTest(url=url):
                self.refuses(url)

    def test_a_real_name_made_only_of_hex_letters_is_allowed(self):
        """bad.cafe uses only the letters a to f, but it is a name: it ends in a word, not in a number."""
        for host in ("bad.cafe", "dead.beef.cafe", "deaf.bed"):
            with self.subTest(host=host):
                url, got, pin = cap.check_url("https://%s/x" % host, (), public)
                self.assertEqual((got, pin), (host, "140.82.112.3"))
        self.refuses("https://bad.cafe/", resolver=lambda h, p: ["10.0.0.1"])   # still resolved and checked
        self.refuses("https://foo.123/")        # a last label that is a number is read as an address
        self.refuses("https://0xc0.0xa8.1.1/")  # the dotted hex form of 192.168.1.1

    def test_host_that_resolves_private_is_refused(self):
        for addr in ("127.0.0.1", "10.1.2.3", "172.31.0.9", "192.168.0.2", "169.254.169.254", "::1", "fe80::1",
                     "::ffff:10.0.0.1", "fd00::1", "0.0.0.0"):
            with self.subTest(addr=addr):
                msg = self.refuses("https://rebind.example.com/", resolver=lambda h, p, a=addr: [a])
                self.assertIn("private or reserved", msg)

    def test_one_private_address_among_public_ones_is_refused(self):
        self.refuses("https://mixed.example.com/", resolver=lambda h, p: ["140.82.112.3", "10.0.0.1"])

    def test_resolution_failure_is_refused(self):
        def boom(host, port):
            raise OSError("no such host")
        self.assertIn("did not resolve", self.refuses("https://nope.example.com/", resolver=boom))
        self.assertIn("did not resolve", self.refuses("https://nope.example.com/", resolver=lambda h, p: []))

    def test_user_name_and_odd_port_refused(self):
        self.refuses("https://user:pw@github.com/")
        self.refuses("https://github.com:8443/")

    def test_spaces_controls_and_long_urls_refused(self):
        self.refuses("https://github.com/a b")
        self.refuses("https://github.com/a\nb")
        self.refuses("https://github.com/" + "a" * 2100)
        self.refuses("")

    def test_non_ascii_host_refused(self):
        self.refuses("https://b\u00fccher.example.com/")

    def test_allow_host_permits_http_loopback_only(self):
        url, host, pin = cap.check_url("http://127.0.0.1:8000/x.html", ("127.0.0.1",), public)
        self.assertEqual((host, pin), ("127.0.0.1", None))
        self.refuses("http://127.0.0.1:8000/", allow=())
        self.refuses("http://10.0.0.1:8000/", allow=("127.0.0.1",))

    def test_dns_names_are_never_resolved_for_an_allowed_host(self):
        called = []
        cap.check_url("http://localhost:1/", ("localhost",), lambda h, p: called.append(h) or ["1.1.1.1"])
        self.assertEqual(called, [])


class TestIdsAndPagesFile(Stopped):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name).resolve()
        self.addCleanup(self.tmp.cleanup)

    def pages(self, data, name="pages.json"):
        p = self.work / name
        p.write_text(data if isinstance(data, str) else json.dumps(data))
        return p

    def read(self, data):
        return cap.read_pages(self.pages(data), self.work, (), public)

    def bad(self, data):
        with self.assertRaises(cap.Stop) as ctx:
            self.read(data)
        self.assertEqual(ctx.exception.code, 2)
        return str(ctx.exception)

    def test_good_list(self):
        pages = self.read([{"id": "a-1", "url": "https://github.com/x"}, {"id": "b", "url": "https://example.com/"}])
        self.assertEqual([p["id"] for p in pages], ["a-1", "b"])

    def test_bad_ids_refused(self):
        for pid in ("Ponytail", "-a", "a b", "a/b", "../x", "a" * 42, "", "a_b", 5, None, "a.png"):
            with self.subTest(pid=pid):
                self.bad([{"id": pid, "url": "https://github.com/x"}])

    def test_forty_one_character_id_is_allowed(self):
        self.read([{"id": "a" * 41, "url": "https://github.com/x"}])

    def test_duplicate_ids_refused(self):
        self.assertIn("twice", self.bad([{"id": "a", "url": "https://github.com/x"},
                                         {"id": "a", "url": "https://github.com/y"}]))

    def test_more_than_twenty_pages_refused(self):
        self.bad([{"id": "p%d" % i, "url": "https://github.com/x"} for i in range(21)])

    def test_shape_errors_refused(self):
        self.bad("{not json")
        self.bad({"id": "a", "url": "https://github.com/x"})
        self.bad([])
        self.bad(["https://github.com/x"])
        self.bad([{"id": "a", "url": "https://github.com/x", "extra": 1}])
        self.bad([{"id": "a"}])

    def test_a_bad_url_names_its_page(self):
        self.assertIn("page a", self.bad([{"id": "a", "url": "https://127.0.0.1/"}]))

    def test_pages_file_outside_work_refused(self):
        with tempfile.TemporaryDirectory() as other:
            p = Path(other) / "pages.json"
            p.write_text("[]")
            with self.assertRaises(cap.Stop) as ctx:
                cap.read_pages(p, self.work, (), public)
            self.assertEqual(ctx.exception.code, 2)


class TestChromeDiscovery(unittest.TestCase):
    def test_order_chrome_arg_then_env_then_platform(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = fake_chrome(d, name="a"), fake_chrome(d, name="b")
            self.assertEqual(cap.find_chrome(a, {"CHROME_BIN": b}, "linux"), a)
            self.assertEqual(cap.find_chrome(None, {"CHROME_BIN": b}, "linux"), b)

    def test_missing_explicit_path_is_exit_3_and_does_not_fall_through(self):
        with tempfile.TemporaryDirectory() as d:
            real = fake_chrome(d)
            for args in ((str(Path(d) / "nope"), {"CHROME_BIN": real}), (None, {"CHROME_BIN": str(Path(d) / "nope")})):
                with self.assertRaises(cap.Stop) as ctx:
                    cap.find_chrome(args[0], args[1], "linux", which=lambda n: real)
                self.assertEqual(ctx.exception.code, 3)

    def test_linux_names_on_path_in_order(self):
        seen = []

        def which(name):
            seen.append(name)
            return "/usr/bin/" + name if name == "chromium" else None
        self.assertEqual(cap.find_chrome(None, {}, "linux", which=which), "/usr/bin/chromium")
        self.assertEqual(seen, ["google-chrome", "chromium"])

    def test_macos_paths_come_first(self):
        mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        got = cap.find_chrome(None, {}, "darwin", which=lambda n: "/x/" + n, isfile=lambda p: p == mac)
        if os.access(mac, os.X_OK):
            self.assertEqual(got, mac)
        else:
            with self.assertRaises(cap.Stop):
                cap.find_chrome(None, {}, "darwin", which=lambda n: "/x/" + n, isfile=lambda p: p == mac)

    def test_windows_program_files_paths(self):
        env = {"ProgramFiles": "C:\\PF", "ProgramFiles(x86)": "C:\\PF86", "LOCALAPPDATA": "C:\\L"}
        paths = [v for k, v in cap.chrome_candidates("win32", env)]
        self.assertEqual(len(paths), 4)
        self.assertTrue(all(p.endswith("chrome.exe") for p in paths))
        self.assertTrue(paths[0].startswith("C:\\PF") or "PF" in paths[0])

    def test_nothing_found_is_exit_3_with_the_list_tried(self):
        with self.assertRaises(cap.Stop) as ctx:
            cap.find_chrome(None, {}, "linux", which=lambda n: None)
        self.assertEqual(ctx.exception.code, 3)
        for name in ("google-chrome", "chromium", "chromium-browser"):
            self.assertIn(name, str(ctx.exception))


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name).resolve()
        self.addCleanup(self.tmp.cleanup)
        self.bin = Path(self.tmp.name).parent  # not used for writing

    def run_cli(self, *args, env=None, cwd=None):
        e = dict(os.environ)
        e.pop("CHROME_BIN", None)
        e.update(env or {})
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], cwd=cwd or self.work, env=e,
                              capture_output=True, text=True)

    def pages(self, data):
        (self.work / "pages.json").write_text(json.dumps(data))

    def local_pages(self, n=1):
        self.pages([{"id": "p%d" % i, "url": "http://127.0.0.1:9/p%d.html" % i} for i in range(n)])


class TestRunWithFakeChrome(Cli):
    def setUp(self):
        super().setUp()
        self.fdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.fdir, True)

    def go(self, chrome, *extra, pages=2):
        self.local_pages(pages)
        return self.run_cli("--pages", "pages.json", "--outdir", "work/captures", "--allow-host", "127.0.0.1",
                            "--chrome", chrome, *extra)

    def test_writes_pngs_and_index(self):
        r = self.go(fake_chrome(self.fdir))
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads((self.work / "work" / "captures.json").read_text())
        self.assertEqual(doc["capture_version"], 1)
        self.assertEqual([p["id"] for p in doc["pages"]], ["p0", "p1"])
        row = doc["pages"][0]
        self.assertEqual((row["width"], row["height"]), (8, 6))
        self.assertEqual(row["chrome"], "Fake Chrome 9.9.9")
        self.assertEqual(row["file"], "work/captures/p0.png")
        self.assertEqual(len(row["sha256"]), 64)
        self.assertEqual(row["bytes"], (self.work / row["file"]).stat().st_size)
        self.assertRegex(row["captured_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_leaves_no_temporary_profile(self):
        self.go(fake_chrome(self.fdir))
        self.assertEqual([p.name for p in self.work.iterdir() if p.name.startswith(".b-page-capture-")], [])

    def test_chrome_gets_the_documented_flags(self):
        args_file = self.work / "args.txt"
        self.local_pages(1)
        r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1", "--chrome",
                         fake_chrome(self.fdir), "--width", "900", "--height", "3000", "--scale", "1",
                         "--wait-ms", "1500", env={"FAKE_ARGS": str(args_file)})
        self.assertEqual(r.returncode, 0, r.stderr)
        got = args_file.read_text().split("\n")
        for flag in ("--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                     "--no-default-browser-check", "--force-device-scale-factor=1", "--window-size=900,3000",
                     "--virtual-time-budget=1500"):
            self.assertIn(flag, got)
        self.assertTrue(any(a.startswith("--screenshot=") for a in got))
        self.assertTrue(any(a.startswith("--user-data-dir=" + str(self.work)) for a in got), "profile under work")
        self.assertEqual(got[-1], "http://127.0.0.1:9/p0.html")

    def test_chrome_bin_env_is_used(self):
        self.local_pages(1)
        r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                         env={"CHROME_BIN": fake_chrome(self.fdir)})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_public_page_gets_its_address_pinned(self):
        args_file = self.work / "args.txt"
        # a public name cannot be resolved offline, so run the page through the function directly
        class A:
            scale, width, height, wait_ms, timeout, chrome_version = 1, 800, 600, 0, 30, "Fake"
        page = {"id": "x", "url": "https://github.com/x", "host": "github.com", "pin": "140.82.112.3"}
        outdir = self.work / "caps"
        outdir.mkdir()
        old = os.environ.get("FAKE_ARGS")
        os.environ["FAKE_ARGS"] = str(args_file)
        try:
            cap.capture_one(fake_chrome(self.fdir), page, self.work, outdir, A)
        finally:
            os.environ.pop("FAKE_ARGS", None) if old is None else os.environ.__setitem__("FAKE_ARGS", old)
        self.assertIn("--host-resolver-rules=MAP github.com 140.82.112.3", args_file.read_text().split("\n"))

    def test_failure_is_exit_1_and_other_pages_still_captured(self):
        self.local_pages(2)
        bad = fake_chrome(self.fdir, mode="fail", name="badchrome")
        r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1", "--chrome", bad)
        self.assertEqual(r.returncode, 1)
        self.assertIn("2 of 2 pages failed", r.stderr)
        doc = json.loads((self.work / "captures.json").read_text())
        self.assertEqual([f["id"] for f in doc["failed"]], ["p0", "p1"])
        self.assertEqual(doc["pages"], [])

    def test_a_hung_chrome_is_stopped(self):
        self.local_pages(1)
        hang = fake_chrome(self.fdir, mode="hang", name="hangchrome")
        r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1", "--chrome", hang,
                         "--timeout", "10")
        self.assertEqual(r.returncode, 1)
        self.assertIn("took longer than 10 s", r.stdout + r.stderr)

    def test_no_chrome_is_exit_3(self):
        self.local_pages(1)
        r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                         "--chrome", str(self.work / "missing"))
        self.assertEqual(r.returncode, 3)
        self.assertIn("Tried:", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class TestRefusalsFromTheCli(Cli):
    def refused(self, *args, pages=None):
        if pages is not None:
            self.pages(pages)
        r = self.run_cli(*args, "--chrome", sys.executable)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)
        return r.stderr

    def test_private_url_refused_before_chrome_runs(self):
        self.refused("--pages", "pages.json", "--outdir", "caps", pages=[{"id": "a", "url": "https://192.168.1.1/"}])
        self.assertFalse((self.work / "caps").exists())

    def test_http_without_allow_host_refused(self):
        self.refused("--pages", "pages.json", "--outdir", "caps", pages=[{"id": "a", "url": "http://127.0.0.1:9/"}])

    def test_allow_host_must_be_loopback(self):
        self.pages([{"id": "a", "url": "http://10.0.0.1/"}])
        self.refused("--pages", "pages.json", "--outdir", "caps", "--allow-host", "10.0.0.1")

    def test_outdir_outside_work_refused(self):
        self.pages([{"id": "a", "url": "http://127.0.0.1:9/"}])
        for out in ("..", "../elsewhere", "/tmp/elsewhere", "."):
            with self.subTest(out=out):
                self.refused("--pages", "pages.json", "--outdir", out, "--allow-host", "127.0.0.1")

    def test_outdir_through_a_link_outside_work_refused(self):
        with tempfile.TemporaryDirectory() as other:
            os.symlink(other, self.work / "linkdir")
            self.pages([{"id": "a", "url": "http://127.0.0.1:9/"}])
            self.refused("--pages", "pages.json", "--outdir", "linkdir/x", "--allow-host", "127.0.0.1")

    def test_pages_file_outside_work_refused(self):
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "pages.json").write_text("[]")
            self.refused("--pages", str(Path(other) / "pages.json"), "--outdir", "caps")

    def test_index_and_sheet_outside_work_refused(self):
        self.pages([{"id": "a", "url": "http://127.0.0.1:9/"}])
        self.refused("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1", "--index", "/tmp/x.json")
        self.refused("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                     "--contact-sheet", "../s.jpg")

    def test_symlinked_target_not_written_through(self):
        with tempfile.TemporaryDirectory() as other, tempfile.TemporaryDirectory() as fdir:
            (self.work / "caps").mkdir()
            victim = Path(other) / "victim.png"
            victim.write_text("keep")
            os.symlink(victim, self.work / "caps" / "p0.png")
            self.pages([{"id": "p0", "url": "http://127.0.0.1:9/"}])
            r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                             "--chrome", fake_chrome(fdir))
            self.assertEqual(r.returncode, 2)
            self.assertEqual(victim.read_text(), "keep")

    def test_bad_numbers_refused(self):
        self.pages([{"id": "a", "url": "http://127.0.0.1:9/"}])
        for flag, value in (("--width", "10"), ("--height", "abc"), ("--scale", "9"), ("--wait-ms", "-1"),
                            ("--timeout", "1"), ("--height", "9000")):
            with self.subTest(flag=flag, value=value):
                extra = ["--scale", "2"] if flag == "--height" else []
                self.refused("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                             flag, value, *extra)

    def test_unknown_option_is_exit_2(self):
        r = self.run_cli("--nope")
        self.assertEqual(r.returncode, 2)


class TestContactSheet(Cli):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_sheet_is_made(self):
        with tempfile.TemporaryDirectory() as fdir:
            self.pages([{"id": "p%d" % i, "url": "http://127.0.0.1:9/%d" % i} for i in range(3)])
            r = self.run_cli("--pages", "pages.json", "--outdir", "caps", "--allow-host", "127.0.0.1",
                             "--chrome", fake_chrome(fdir), "--contact-sheet", "sheet.jpg")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertGreater((self.work / "sheet.jpg").stat().st_size, 500)


class TestRealChrome(unittest.TestCase):
    def test_captures_a_local_page_with_the_real_chrome(self):
        try:
            chrome = cap.find_chrome()
        except cap.Stop:
            self.skipTest("no Chrome or Chromium found on this machine")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            site = work / "site"
            site.mkdir()
            (site / "index.html").write_text(
                "<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff'>"
                "<div style='height:1500px;background:linear-gradient(#e33,#33e)'><h1>capture test</h1></div>")

            class Quiet(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *a, **k):
                    super().__init__(*a, directory=str(site), **k)

                def log_message(self, *a):
                    pass
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = server.server_address[1]
            (work / "pages.json").write_text(json.dumps([{"id": "local", "url": "http://127.0.0.1:%d/index.html" % port}]))
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--pages", "pages.json", "--outdir", "caps",
                                "--allow-host", "127.0.0.1", "--width", "800", "--height", "1200", "--scale", "1",
                                "--wait-ms", "1500", "--chrome", chrome], cwd=work, capture_output=True, text=True,
                               timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            doc = json.loads((work / "captures.json").read_text())
            row = doc["pages"][0]
            self.assertEqual((row["id"], row["width"], row["height"]), ("local", 800, 1200))
            png = work / row["file"]
            self.assertEqual(cap.png_size(png), (800, 1200))
            self.assertEqual(row["bytes"], png.stat().st_size)
            self.assertGreater(row["bytes"], 2000)
            self.assertEqual(row["sha256"], cap.sha256_file(png))
            self.assertTrue(row["chrome"] and row["chrome"] != "not reported")
            self.assertEqual([p.name for p in work.iterdir() if p.name.startswith(".b-page-capture-")], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
