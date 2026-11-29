#!/usr/bin/env python3
"""End-to-end tests of r-reel-remake through the step files' own bash blocks.

  python3 -I -m unittest discover -s recipes/r-reel-remake/test -v     (from the repository root)

No account, no real key, no network beyond 127.0.0.1. They run:

  * the bash blocks of the five step files, read from the step files themselves;
  * the REAL blocks/b-audio/scripts/transcribe.py with a small fake speech tool (no model, no speech);
  * the REAL blocks/b-reel-breakdown scripts on a synthetic reference (solid colour shots);
  * the REAL blocks/b-heygen/scripts/render.py against a small fake HeyGen server on 127.0.0.1 (a thin wrapper
    adds the local-only --base-url and a short --poll-seconds; nothing else changes);
  * the REAL blocks/b-page-capture/scripts/capture.py on a page served by http.server on 127.0.0.1 (with
    --allow-host), skipped by name when there is no Chrome;
  * build_comp.mjs on the plans above (skipped by name without node), and b-hyperframes's own local-only check;
  * the REAL blocks/b-qa-gate/check.py on a stand-in reel.

NOT run here: HyperFrames install and render (they download a pinned package and browser), a real HeyGen
account, a real whisper.cpp model, a real reference reel, a real bot. The bot's eyes are stood in for by
answer files written by the test.
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import helpers as H
from helpers import BLOCKS, EFFECTS, FFMPEG, NODE, RECIPE, REF_TEXT, STEPS, make_cut_video, read, shot_row, timed, write

import breakdown_schema

BASH = shutil.which("bash")
KEY = "test-key-not-real"
REAL_RENDER = os.path.join(BLOCKS, "b-heygen", "scripts", "render.py")
CAPTURE = os.path.join(BLOCKS, "b-page-capture", "scripts", "capture.py")

FAKE_WHISPER = '''#!{py}
import json, sys
a = sys.argv[1:]
if "-m" not in a or "-f" not in a or "-ojf" not in a:
    sys.exit(9)
prefix = a[a.index("-of") + 1]
def tok(t, f, to):
    return {{"text": t, "offsets": {{"from": f, "to": to}}}}
seg = {{"tokens": [tok("[_BEG_]", 0, 0), tok(" Hello", 200, 600), tok(" wor", 700, 800),
        tok("ld", 800, 1000), tok(".", 1000, 1100), tok(" again", 1500, 1900)]}}
json.dump({{"transcription": [seg]}}, open(prefix + ".json", "w"))
'''

S1, S2, S3, S4, S5 = ("01-breakdown-and-script.md", "02-plan-and-capture.md", "03-narrate.md", "04-assemble.md", "05-final-checks.md")


def bash_block(name, heading, nth=0):
    """The nth ```bash block after `heading` in a step file."""
    text = read(os.path.join(STEPS, name))
    at = text.index(heading)
    return re.findall(r"```bash\n(.*?)\n```", text[at:], re.S)[nth]


class FakeHeyGen(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, video_path, scenario="ok"):
        super().__init__(("127.0.0.1", 0), Handler)
        self.video = H.read_bytes(video_path)
        self.scenario = scenario
        self.seen = []
        self.bodies = []
        self.url = "http://127.0.0.1:%d" % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def stop(self):
        self.shutdown()
        self.server_close()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        self.server.seen.append(("POST", self.path, self.headers.get("x-api-key")))
        self.server.bodies.append(json.loads(body or b"{}"))
        if self.server.scenario == "echo_key":
            return self._send(401, {"error": {"message": "bad key " + str(self.headers.get("x-api-key"))}})
        self._send(200, {"data": {"video_id": "vid_1", "status": "pending"}})

    def do_GET(self):
        self.server.seen.append(("GET", self.path, self.headers.get("x-api-key")))
        if self.path == "/v3/videos/vid_1":
            if self.server.scenario == "failed":
                return self._send(200, {"data": {"id": "vid_1", "status": "failed", "failure_code": "x",
                                                 "failure_message": "avatar problem, key " + str(self.headers.get("x-api-key"))}})
            url = "http://127.0.0.1:%d/files/out.mp4" % self.server.server_port
            return self._send(200, {"data": {"id": "vid_1", "status": "completed", "video_url": url}})
        if self.path == "/files/out.mp4":
            return self._send(200, self.server.video, "video/mp4")
        self._send(404, {})


class PageServer(http.server.ThreadingHTTPServer):
    """A tiny local web server with one tall page: the only 'public page' these tests ever load."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), PageHandler)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def stop(self):
        self.shutdown()
        self.server_close()


class PageHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = (b"<html><body style='margin:0;background:#fff'><div style='height:900px;background:#cde'>top</div>"
                b"<div style='height:900px;background:#edc'>middle</div></body></html>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(FFMPEG and BASH, "ffmpeg, ffprobe and bash are needed")
class Chain(unittest.TestCase):
    """Step folders as under CFW Social: each starts fresh and gets only the earlier saves as prior/."""

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="rremake-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.tools = os.path.join(self.root, "tools")           # the speech tool and its model live outside any step folder
        whisper = os.path.join(self.tools, "fake-whisper")
        write(whisper, FAKE_WHISPER.format(py=sys.executable))
        os.chmod(whisper, 0o755)
        write(os.path.join(self.tools, "model.bin"), "fake model bytes")
        self.shim = os.path.join(self.root, "shim")             # real blocks, except b-heygen: a wrapper that points it at 127.0.0.1
        write(os.path.join(self.shim, "b-heygen", "scripts", "render.py"),
              "import os, sys\n"
              "u = os.environ['TEST_FAKE_URL']\n"
              "os.execv(sys.executable, [sys.executable, os.environ['TEST_REAL_RENDER']] + sys.argv[1:]"
              " + ['--base-url', u, '--poll-seconds', '0.05'])\n")
        for name in os.listdir(BLOCKS):
            if name != "b-heygen" and os.path.isdir(os.path.join(BLOCKS, name)):
                os.symlink(os.path.join(BLOCKS, name), os.path.join(self.shim, name))
        self.dirs = {}
        self.outputs = []
        self.fakes = []

    def new_step(self, n, presenter="yes"):
        wd = os.path.join(self.root, "step%d" % n)
        self.dirs[n] = wd
        for name, text in (("topic", "Why tomatoes split after rain.\n"), ("cta", "Follow for more.\n"), ("presenter", presenter + "\n")):
            write(os.path.join(wd, "inputs", name, name + ".md"), text)
        write(os.path.join(wd, "brief.json"), json.dumps({"intent": "x", "brand": {"name": "Test brand"}}))
        return wd

    def p(self, n, *parts):
        return os.path.join(self.dirs[n], *parts)

    def bash(self, n, code, blocks=BLOCKS, extra=None, key=None, fake=None):
        env = {k: v for k, v in os.environ.items() if k not in ("HEYGEN_API_KEY", "ORDER_KEY", "BG")}
        env.update(RECIPE_DIR=RECIPE, BLOCKS_DIR=blocks, WHISPER_VERSION="9.9.9-fake",
                   WHISPER_MODEL=os.path.join(self.tools, "model.bin"), WHISPER_MODEL_DIR=self.tools,
                   WHISPER_BIN=os.path.join(self.tools, "fake-whisper"), TEST_REAL_RENDER=REAL_RENDER)
        if fake:
            env["TEST_FAKE_URL"] = fake.url
        if key:
            env["ORDER_KEY"] = key
        env.update(extra or {})
        r = subprocess.run([BASH, "-c", "set -eu\n" + code], cwd=self.dirs[n], env=env, capture_output=True, text=True, timeout=900)
        self.outputs += [r.stdout, r.stderr]
        return r

    def ok(self, n, code, **kw):
        r = self.bash(n, code, **kw)
        self.assertEqual(r.returncode, 0, "STDOUT:\n%s\nSTDERR:\n%s" % (r.stdout, r.stderr))
        return r

    def assert_no_key_anywhere(self):
        text = "\n".join(self.outputs)
        for d, _dirs, files in os.walk(self.root):
            for f in files:
                path = os.path.join(d, f)
                if f.endswith((".mp4", ".wav", ".png", ".m4a")) or os.path.islink(path) or "/shim/" in path:
                    continue
                text += H.read_bytes(path).decode("latin-1")
        self.assertNotIn(KEY, text)

    # ---- step 1 (the same as the plan recipe's) ---------------------------------------------------
    def step1_to_answers(self):
        self.new_step(1)
        make_cut_video(self.p(1, "inputs", "reference_reel", "ref.mp4"), shots=(5, 5, 5, 5))
        setup = bash_block(S1, "## How")
        self.ok(1, setup + "\n" + bash_block(S1, "### 1. Take in the reference"))
        words = json.loads(read(self.p(1, "ref", "words.json")))
        self.assertEqual([w["text"] for w in words], ["Hello", "world.", "again"])      # the real b-audio ran the fake tool
        write(self.p(1, "ref", "words.json"), json.dumps(timed(REF_TEXT, gap=0.2, pause=0.2)))
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 2. Measure the shots"))
        self.assertIn("SHOTS: 4 shots in 20.0 s", r.stdout)
        self.ok(1, setup + "\n" + bash_block(S1, "### 3. Look at the frames"))
        looks = json.loads(read(self.p(1, "work", "looks.json")))
        types = ["split_presenter_media", "media_only", "media_only", "fullframe_presenter"]
        jobs = ["grab_attention", "add_information", "show_evidence", "call_to_action"]
        answers = {}
        for i, s in enumerate(looks["shots"]):
            row = shot_row(i + 1, types[i], jobs[i])
            answers[s["id"]] = {k: row[k] for k in breakdown_schema.ANSWER_KEYS}
        write(self.p(1, "work", "shot_answers.json"), json.dumps(answers))
        write(self.p(1, "work", "pattern_answers.json"), json.dumps({
            "beat_table": [{"beat": "hook", "shots": ["S01"], "job": "grab_attention"},
                           {"beat": "item_1", "shots": ["S02"], "job": "add_information"},
                           {"beat": "item_2", "shots": ["S03"], "job": "show_evidence"},
                           {"beat": "close", "shots": ["S04"], "job": "call_to_action"}],
            "item_pattern": ["media_only"], "fullframe_moments": ["S04"], "works_because": ["numbered_items"]}))
        write(self.p(1, "work", "layout_answers.json"), json.dumps({
            "presenter_card": {"x": 0.1, "y": 0.7, "w": 0.8, "h": 0.29}, "media_card_split": {"x": 0.09, "y": 0.13, "w": 0.83, "h": 0.38},
            "media_card_full": {"x": 0.05, "y": 0.2, "w": 0.9, "h": 0.5}, "caption_center_y": {"split": 0.55, "media_only": 0.8, "fullframe": 0.7}}))
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 4. Finalize the breakdown"))
        self.assertIn("BREAKDOWN: 4 shots, 4 beats", r.stdout)
        return setup

    def good_script(self, extra_first=""):
        counts = (12, 18, 18, 13)
        paras = [" ".join("tomato%dx%d" % (i, k) for k in range(n)) + "." for i, n in enumerate(counts)]
        paras[0] = extra_first + paras[0]
        write(self.p(1, "work", "script.txt"), "\n\n".join(paras))

    def step1(self):
        setup = self.step1_to_answers()
        self.good_script()
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        self.assertIn("OVERLAP: PASS", r.stdout)
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 6. Delete the reference"))
        self.assertIn("CLEANUP CHECK: PASS", r.stdout)

    def start(self, n, names, presenter="yes"):
        """A fresh folder for step n with the named saves of earlier steps moved in as prior/ files."""
        self.new_step(n, presenter)
        os.makedirs(self.p(n, "prior"), exist_ok=True)
        for name in names:
            src = next(self.p(k, "saves", name) for k in sorted(self.dirs) if k < n and os.path.exists(self.p(k, "saves", name)))
            shutil.copy(src, self.p(n, "prior", name))

    def plan_for_step1(self, pages=True):
        vis = [
            {"id": "V01", "start_s": 0.0, "end_s": 5.0, "mirrors_beat": "hook", "shot_type": "split_presenter_media",
             "media_source": "screen_capture", "effect": "e-page-scroll", "label": None,
             "caption_cues": [{"t": 1.0, "words": ["tomato0x0", "tomato0x1"], "pill": "tomato0x0"}]},
            {"id": "V02", "start_s": 5.0, "end_s": 10.0, "mirrors_beat": "item_1", "shot_type": "media_only",
             "media_source": "screen_capture", "effect": None, "label": {"ordinal": "One", "name_words": 2},
             "caption_cues": [{"t": 6.0, "words": ["tomato1x0"], "pill": None}]},
            {"id": "V03", "start_s": 10.0, "end_s": 15.0, "mirrors_beat": "item_2", "shot_type": "media_only",
             "media_source": "screen_capture", "effect": None, "label": {"ordinal": "Two", "name_words": 1}, "caption_cues": []},
            {"id": "V04", "start_s": 15.0, "end_s": 20.0, "mirrors_beat": "close", "shot_type": "fullframe_presenter",
             "media_source": "own_footage", "effect": None, "label": None,
             "caption_cues": [{"t": 16.0, "words": ["tomato3x0", "tomato3x1", "tomato3x2"], "pill": "tomato3x1"}]}]
        plan = {"plan_version": 1, "mirrors": {"breakdown_shot_count": 4, "breakdown_duration_s": 20.0}, "duration_s": 20.0,
                "presenter": "yes", "visuals": vis}
        if pages:
            plan["pages"] = [{"id": i, "url": "https://127.0.0.1/%s" % i.lower()} for i in ("V01", "V02", "V03")]
        return plan

    # ---- step 1 -----------------------------------------------------------------------------------
    def test_step1_makes_the_breakdown_the_script_and_deletes_the_reference(self):
        self.step1()
        bd = json.loads(read(self.p(1, "saves", "breakdown.json")))
        breakdown_schema.validate_breakdown(bd)
        self.assertEqual(bd["layout"]["media_card_full"]["y"], 0.2)
        self.assertEqual(sorted(os.listdir(self.p(1, "saves"))),
                         ["breakdown.json", "breakdown_report.md", "cleanup.json", "overlap.json", "script.md", "shape.json"])
        self.assertFalse(os.path.exists(self.p(1, "ref")))
        self.assertTrue(os.path.exists(self.p(1, "inputs", "reference_reel", "ref.mp4")))
        for name in os.listdir(self.p(1, "saves")):
            text = read(self.p(1, "saves", name)).lower()
            for w in ("garden", "kink", "nozzle", "washer", "blame"):
                self.assertNotIn(w, text, name)

    def test_step1_refuses_a_script_that_shares_six_words(self):
        setup = self.step1_to_answers()
        self.good_script(extra_first="check the washer before you blame ")
        r = self.bash(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("OVERLAP: FAIL", r.stdout)
        self.assertNotIn("washer", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.p(1, "saves", "script.md")))

    # ---- step 2 -----------------------------------------------------------------------------------
    def test_step2_checks_the_plan_and_a_refused_page_is_a_warning(self):
        self.step1()
        self.start(2, ("breakdown.json", "script.md"))
        write(self.p(2, "work", "remake_plan.json"), json.dumps(self.plan_for_step1()))
        setup = bash_block(S2, "## How")
        r = self.ok(2, setup + "\n" + bash_block(S2, "### 3. Check the plan"))
        self.assertIn("CHECK PLAN: PASS (4 visuals, 3 pages)", r.stdout)
        self.assertEqual(sorted(os.listdir(self.p(2, "saves"))), ["plan.md", "remake_plan.json"])
        # a numeric address is refused by the real block: the receipt says so and the step is still done
        r = self.ok(2, setup + "\n" + bash_block(S2, "### 4. Capture the pages"))
        self.assertIn("CAPTURE: failed (0 of 3 pages)", r.stdout)
        rec = json.loads(read(self.p(2, "saves", "captures.json")))
        self.assertEqual((rec["status"], rec["requested"], rec["captured"]), ("failed", 3, 0))
        self.assertTrue(rec["warnings"])

    def test_step2_a_plan_with_no_pages_and_no_page_cards_captures_nothing(self):
        self.step1()
        self.start(2, ("breakdown.json", "script.md"))
        plan = self.plan_for_step1(pages=False)
        for v in plan["visuals"]:
            v["shot_type"], v["media_source"], v["effect"], v["label"] = "fullframe_presenter", "own_footage", None, None
        write(self.p(2, "work", "remake_plan.json"), json.dumps(plan))
        setup = bash_block(S2, "## How")
        self.ok(2, setup + "\n" + bash_block(S2, "### 3. Check the plan"))
        r = self.ok(2, setup + "\n" + bash_block(S2, "### 4. Capture the pages"))
        self.assertIn("CAPTURE: none", r.stdout)

    def test_step2_refuses_a_page_card_with_no_page_and_saves_nothing(self):
        self.step1()
        self.start(2, ("breakdown.json", "script.md"))
        plan = self.plan_for_step1()
        plan["pages"] = plan["pages"][:2]
        write(self.p(2, "work", "remake_plan.json"), json.dumps(plan))
        r = self.bash(2, bash_block(S2, "## How") + "\n" + bash_block(S2, "### 3. Check the plan"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("visual V03: a page card needs a page", r.stdout)
        self.assertFalse(os.path.exists(self.p(2, "saves", "remake_plan.json")))

    # ---- step 3 -----------------------------------------------------------------------------------
    def stage3(self, presenter="yes", clip=False, seconds=12):
        self.step1()
        self.start(3, ("breakdown.json", "script.md", "shape.json"), presenter)
        write(self.p(3, "inputs", "avatar_id", "avatar_id.md"), "avatar_TEST\n")
        write(self.p(3, "inputs", "voice_id", "voice_id.md"), "voice_TEST\n")
        H.make_avatar_video(self.p(3, "fake-heygen.mp4"), seconds=seconds)
        if clip:
            H.make_avatar_video(self.p(3, "inputs", "presenter_clip", "me.mp4"), seconds=seconds, size="540x960")
        fake = FakeHeyGen(self.p(3, "fake-heygen.mp4"))
        self.fakes.append(fake)
        self.addCleanup(fake.stop)
        return fake

    def narrate(self, fake, key=KEY):
        setup = bash_block(S3, "## How")
        r = self.bash(3, setup + "\n" + bash_block(S3, "### 1. The person's own clip") + "\n" + bash_block(S3, "### 2. Fill the key variable", 1),
                      blocks=self.shim, key=key, fake=fake)
        return r, setup

    def test_step3_heygen_narration_words_and_one_paid_create(self):
        fake = self.stage3()
        r, setup = self.narrate(fake)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        creates = [s for s in fake.seen if s[0] == "POST"]
        self.assertEqual(len(creates), 1)
        sent = fake.bodies[0]
        self.assertEqual((sent["avatar_id"], sent["voice_id"], sent["aspect_ratio"], sent["resolution"]),
                         ("avatar_TEST", "voice_TEST", "9:16", "1080p"))
        spoken = read(self.p(3, "work", "narration.txt")).strip()
        self.assertEqual(sent["script"], spoken)
        self.assertEqual(len(spoken.splitlines()), 1)
        self.assertEqual(creates[0][2], KEY)
        dims = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                               "-of", "csv=p=0", self.p(3, "saves", "narration.mp4")], capture_output=True, text=True).stdout.strip()
        self.assertEqual(dims, "1080,1920")
        self.ok(3, setup + "\n" + bash_block(S3, "### 3. The narration's words"), blocks=self.shim)
        words = json.loads(read(self.p(3, "saves", "narration_words.json")))
        self.assertEqual([w["text"] for w in words], ["Hello", "world.", "again"])
        self.assertEqual(json.loads(read(self.p(3, "saves", "render_record.json")))["video_id"], "vid_1")
        self.assertTrue(read(self.p(3, "work", "hint.txt")).strip().endswith("."))
        self.assert_no_key_anywhere()

    def test_step3_a_clip_of_the_person_means_no_heygen_call_and_no_key_needed(self):
        fake = self.stage3(clip=True)
        r, _ = self.narrate(fake, key=None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fake.seen, [])
        self.assertTrue(os.path.exists(self.p(3, "saves", "narration.mp4")))
        self.assertFalse(os.path.exists(self.p(3, "saves", "render_record.json")))

    def test_step3_no_key_and_no_clip_sends_nothing(self):
        fake = self.stage3()
        r, _ = self.narrate(fake, key=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(fake.seen, [])
        self.assertIn("key", (r.stdout + r.stderr).lower())
        self.assertFalse(os.path.exists(self.p(3, "saves", "narration.mp4")))

    def test_step3_without_ids_and_without_a_clip_stops_before_any_call(self):
        fake = self.stage3()
        os.remove(self.p(3, "inputs", "avatar_id", "avatar_id.md"))
        r, _ = self.narrate(fake)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("avatar_id.md is missing", r.stdout)
        self.assertEqual(fake.seen, [])

    def test_step3_a_failed_render_keeps_its_record_and_a_server_that_echoes_the_key_never_leaks_it(self):
        fake = self.stage3()
        fake.scenario = "failed"
        r, _ = self.narrate(fake)
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(self.p(3, "saves", "render_record.json")))
        self.assertFalse(os.path.exists(self.p(3, "saves", "narration.mp4")))
        fake.scenario = "echo_key"
        os.remove(self.p(3, "saves", "render_record.json"))
        shutil.rmtree(self.p(3, "work"), ignore_errors=True)
        r, _ = self.narrate(fake)
        self.assertNotEqual(r.returncode, 0)
        self.assert_no_key_anywhere()

    def test_step3_a_script_with_the_wrong_shape_is_stopped_before_any_call(self):
        fake = self.stage3()
        write(self.p(3, "prior", "script.md"), "Only one short paragraph here.")
        r, _ = self.narrate(fake)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(fake.seen, [])

    def test_step3_the_key_variable_is_read_silently_and_not_exported(self):
        block = bash_block(S3, "### 2. Fill the key variable")
        for shell in [BASH] + ([shutil.which("zsh")] if shutil.which("zsh") else []):
            code = block + "\nprintf 'len=%s\\n' \"${#ORDER_KEY}\"\nenv | grep -c '^ORDER_KEY=' || true\nsh -c 'echo child=${ORDER_KEY:-unset}'"
            env = {k: v for k, v in os.environ.items() if k != "ORDER_KEY"}
            r = subprocess.run([shell, "-c", code], input=KEY + "\n", capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, shell + r.stderr)
            self.assertEqual(r.stdout.split(), ["len=%d" % len(KEY), "0", "child=unset"], shell)
            self.assertNotIn(KEY, r.stdout + r.stderr)

    # ---- step 4 -----------------------------------------------------------------------------------
    def stage4(self, with_pictures=True, presenter="yes"):
        """Step 4's inputs, made by hand from the real step 1 output and the stand-in narration."""
        self.step1()
        self.start(4, ("breakdown.json", "script.md", "shape.json"), presenter)
        plan = self.plan_for_step1()
        if presenter == "no":
            plan["presenter"] = "no"
            plan["visuals"][0].update(shot_type="media_only", effect=None)
            plan["visuals"][3].update(shot_type="media_only", media_source="screen_capture")
            plan["pages"].append({"id": "V04", "url": "https://127.0.0.1/v04"})
        self.assertEqual(self.run_check_plan(plan), 0)
        write(self.p(4, "prior", "remake_plan.json"), json.dumps(plan))
        H.make_avatar_video(self.p(4, "prior", "narration.mp4"), seconds=12)
        words = [{"text": t, "start": 0.5 + i * 0.5, "end": 0.7 + i * 0.5}
                 for i, t in enumerate(" ".join("tomato%dx%d" % (i, k) for i, n in enumerate((12, 18, 18, 13)) for k in range(n)).split())]
        words = [dict(w, start=round(w["start"] * 11 / 31, 3), end=round(w["end"] * 11 / 31, 3)) for w in words]
        write(self.p(4, "prior", "narration_words.json"), json.dumps(words))
        pages = []
        for p in plan["pages"]:
            H.make_png(self.p(4, "prior", "captures", p["id"] + ".png"), 320, 1250)
            pages.append({"id": p["id"], "url": p["url"], "file": "saves/captures/%s.png" % p["id"]})
        write(self.p(4, "prior", "captures.json"), json.dumps({"receipt_version": 1, "status": "done", "requested": len(pages),
                                                              "captured": len(pages), "warnings": [], "pages": pages}))
        if not with_pictures:
            shutil.rmtree(self.p(4, "prior", "captures"))
        write(self.p(4, "vendor", "gsap.min.js"), "/* stand-in for the pinned library */\n")
        return plan

    def run_check_plan(self, plan):
        wd = self.p(4)
        write(os.path.join(wd, "work", "remake_plan.json"), json.dumps(plan))
        r = subprocess.run([sys.executable, "-I", os.path.join(H.SCRIPTS, "check_plan.py"), "--effects-dir", EFFECTS,
                            "--plan-out", "work/checked_plan.json", "--md-out", "work/checked_plan.md"],
                           cwd=wd, capture_output=True, text=True)
        return r.returncode

    @unittest.skipUnless(NODE, "node is not installed")
    def test_step4_builds_the_project_and_it_passes_the_local_only_check(self):
        self.stage4()
        setup = bash_block(S4, "## How")
        self.ok(4, setup + "\n" + bash_block(S4, "### 2. Get the page pictures") + "\n" + bash_block(S4, "### 4. Build the project"))
        root = read(self.p(4, "comp", "index.html"))
        self.assertEqual(re.findall(r'data-composition-src="compositions/(V\d\d)\.html"', root), ["V01", "V02", "V03", "V04"])
        self.assertIn('<audio id="vo" src="narration.wav"', root)
        self.assertTrue(os.path.isfile(self.p(4, "comp-src", "narration.wav")))
        self.assertTrue(os.path.isfile(self.p(4, "comp", "assets", "v01.png")))
        rc = json.loads(read(self.p(4, "saves", "comp_receipt.json")))
        self.assertEqual([v["id"] for v in rc["visuals"]], ["V01", "V02", "V03", "V04"])
        self.assertAlmostEqual(rc["duration_s"], 12.0, places=1)
        self.assertEqual(rc["label_cards"], 2)
        # the first visual's presenter video starts at 0; the last full-frame one at its own start in the reel
        self.assertIn('data-media-start="9"', read(self.p(4, "comp", "compositions", "V04.html")) .replace('data-media-start="9.0"', 'data-media-start="9"'))
        r = subprocess.run([sys.executable, "-I", os.path.join(BLOCKS, "b-hyperframes", "scripts", "check_local.py"), "--comp", "comp"],
                           cwd=self.dirs[4], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    @unittest.skipUnless(NODE, "node is not installed")
    def test_step4_a_reel_with_no_presenter_has_no_video_element(self):
        self.stage4(presenter="no")
        setup = bash_block(S4, "## How")
        self.ok(4, setup + "\n" + bash_block(S4, "### 2. Get the page pictures") + "\n" + bash_block(S4, "### 4. Build the project"))
        for n in os.listdir(self.p(4, "comp", "compositions")):
            if n.endswith(".html"):
                self.assertNotIn("<video", read(self.p(4, "comp", "compositions", n)), n)
        self.assertFalse(os.path.exists(self.p(4, "comp", "assets", "presenter.mp4")))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_step4_without_the_pictures_it_captures_again_and_a_refused_page_stops_the_build_by_name(self):
        self.stage4(with_pictures=False)
        setup = bash_block(S4, "## How")
        r = self.bash(4, setup + "\n" + bash_block(S4, "### 2. Get the page pictures") + "\n" + bash_block(S4, "### 4. Build the project"))
        self.assertNotEqual(r.returncode, 0)                                  # https://127.0.0.1 is refused by the block
        self.assertIn("CAPTURE: failed", r.stdout)
        self.assertIn("is a page card but the capture receipt has no page", r.stderr)
        self.assertFalse(os.path.exists(self.p(4, "saves", "comp_receipt.json")))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_step4_without_the_renderer_installed_it_stops_with_nothing_saved(self):
        self.stage4()
        setup = bash_block(S4, "## How")
        self.ok(4, setup + "\n" + bash_block(S4, "### 2. Get the page pictures") + "\n" + bash_block(S4, "### 4. Build the project"))
        r = self.bash(4, setup + "\n" + bash_block(S4, "### 5. Render it"))
        self.assertNotEqual(r.returncode, 0)                                  # the pinned install is not in this folder
        self.assertFalse(os.path.exists(self.p(4, "saves", "reel.mp4")))
        self.assertIn("hyperframes", (r.stdout + r.stderr).lower())

    @unittest.skip("needs the pinned HyperFrames install and browser, which b-hyperframes downloads; not run in this repository's tests")
    def test_step4_render_with_the_pinned_install(self):
        pass

    @unittest.skipUnless(NODE, "node is not installed")
    def test_step4_page_captured_by_the_real_block_goes_into_the_project(self):
        self.stage4()
        shutil.rmtree(self.p(4, "prior", "captures"))
        server = PageServer()
        self.addCleanup(server.stop)
        pages = [{"id": i, "url": "http://127.0.0.1:%d/" % server.port} for i in ("v01", "v02", "v03")]
        write(self.p(4, "work", "pages.json"), json.dumps(pages))
        r = subprocess.run([sys.executable, "-I", CAPTURE, "--pages", "work/pages.json", "--outdir", "work/captures", "--allow-host", "127.0.0.1",
                            "--width", "640", "--height", "1800", "--scale", "1", "--wait-ms", "500"],
                           cwd=self.dirs[4], capture_output=True, text=True, timeout=300)
        if r.returncode == 3:
            self.skipTest("no Chrome or Chromium is installed (b-page-capture exit 3)")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        got = json.loads(read(self.p(4, "work", "captures.json")))
        self.assertEqual([p["id"] for p in got["pages"]], ["v01", "v02", "v03"])        # the block takes lower case ids only
        self.assertEqual((got["pages"][0]["width"], got["pages"][0]["height"]), (640, 1800))
        os.makedirs(self.p(4, "prior", "captures"))
        for p in got["pages"]:                       # what capture_pages.py does: the plan's own ids, the real file names
            p["id"] = p["id"].upper()
            shutil.copy(self.p(4, p["file"]), self.p(4, "prior", "captures", os.path.basename(p["file"])))
        write(self.p(4, "prior", "captures.json"), json.dumps(got))
        self.ok(4, bash_block(S4, "## How") + "\n" + bash_block(S4, "### 2. Get the page pictures") + "\n" + bash_block(S4, "### 4. Build the project"))
        html = read(self.p(4, "comp", "compositions", "V02.html"))
        self.assertIn('src="assets/v02.png"', html)
        self.assertIn('class="urlpill">127.0.0.1:%d/<' % server.port, html)

    # ---- step 5, with the real gate ---------------------------------------------------------------
    def script_words(self):
        return H.SCRIPT_WORDS

    def allowed(self, tol=0.15):
        import math
        target = H.valid_breakdown()["video"]["word_count"]
        return math.ceil(target * (1 - tol) - 1e-9), math.floor(target * (1 + tol) + 1e-9)

    def stage5(self, seconds=12):
        self.new_step(5)
        wd = self.p(5)
        write(os.path.join(wd, "prior", "breakdown.json"), json.dumps(H.valid_breakdown()))
        write(os.path.join(wd, "prior", "breakdown_report.md"), "# Report\n")
        write(os.path.join(wd, "prior", "script.md"), H.SCRIPT)
        write(os.path.join(wd, "prior", "overlap.json"), json.dumps({"check": "overlap", "limit": 6, "verdict": "PASS"}))
        write(os.path.join(wd, "prior", "shape.json"), json.dumps({"check": "shape", "tolerance": 0.15, "words": self.script_words(),
                                                                  "allowed_min": self.allowed()[0], "allowed_max": self.allowed()[1],
                                                                  "presenter_clip": False, "verdict": "PASS"}))
        write(os.path.join(wd, "prior", "cleanup.json"), json.dumps({"check": "cleanup", "verdict": "PASS"}))
        plan = H.valid_plan()
        write(os.path.join(wd, "prior", "remake_plan.json"), json.dumps(plan))
        write(os.path.join(wd, "prior", "plan.md"), "# Plan\n")
        write(os.path.join(wd, "prior", "captures.json"), json.dumps({"receipt_version": 1, "status": "partial", "requested": 4, "captured": 3,
                                                                     "warnings": ["not captured: V05"], "pages": []}))
        H.make_avatar_video(os.path.join(wd, "work", "avatar.mp4"), seconds=seconds)
        self.ok(5, 'python3 "$RECIPE_DIR/scripts/make_base_reel.py" --avatar work/avatar.mp4 --out prior/narration.mp4')
        shutil.copy(self.p(5, "prior", "narration.mp4"), self.p(5, "prior", "reel.mp4"))
        write(os.path.join(wd, "prior", "narration_words.json"), json.dumps([{"text": "a", "start": 0.1, "end": 0.3}, {"text": "b", "start": 0.4, "end": 0.6},
                                                                              {"text": "c", "start": 0.7, "end": 0.9}]))
        write(os.path.join(wd, "prior", "comp_receipt.json"), json.dumps({"visuals": [{"id": v["id"]} for v in plan["visuals"]]}))
        shutil.rmtree(self.p(5, "work"))
        os.makedirs(self.p(5, "work"))
        return bash_block(S5, "## How")

    def gate(self, setup):
        self.ok(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.ok(5, setup + "\n" + bash_block(S5, "### 2. Run the quality gate"))
        return json.loads(read(self.p(5, "work", "scorecard.json")))

    def test_step5_full_gate_looks_and_delivery(self):
        setup = self.stage5()
        r = self.ok(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.assertIn("VERIFY: PASS", r.stdout)
        self.assertIn("warning: 4 of 4 pages were not captured", r.stdout)       # a partial capture is a warning
        self.assertEqual(json.loads(read(self.p(5, "saves", "verify.json")))["verdict"], "PASS")
        self.ok(5, setup + "\n" + bash_block(S5, "### 2. Run the quality gate"))
        card = json.loads(read(self.p(5, "work", "scorecard.json")))
        self.assertEqual(card["verdict"], "PASS_WITH_LOOKS", [c for c in card["checks"] if c["status"] == "FAIL"])
        self.assertEqual(card["recipe"], "r-reel-remake")
        looks = sorted(c["id"] for c in card["checks"] if c["status"] == "LOOK")
        self.assertEqual(looks, sorted(["presenter_in_split_visuals", "page_cards_readable", "captions_clear_of_face",
                                        "nothing_of_the_reference", "cover_frame_clean"]))
        win = [c for c in json.loads(read(self.p(5, "work", "acceptance.order.json")))["checks"] if c["type"] == "duration_window"][0]
        self.assertAlmostEqual(win["max_s"] - win["min_s"], 2.0, places=1)       # the narration's length, give or take a second
        write(self.p(5, "work", "answers.json"), json.dumps({k: {"answer": "yes", "note": "looked"} for k in looks}))
        self.ok(5, setup + "\n" + bash_block(S5, "### 3. Answer the looks"))
        self.assertFalse(os.path.exists(self.p(5, "saves", "final.mp4")))        # nothing is saved before delivery
        self.ok(5, setup + "\n" + bash_block(S5, "### 4. Deliver"))
        self.assertEqual(json.loads(read(self.p(5, "saves", "qa_report.json")))["verdict"], "PASS")
        self.assertEqual(H.read_bytes(self.p(5, "saves", "final.mp4")), H.read_bytes(self.p(5, "prior", "reel.mp4")))
        # a swapped reel is refused and nothing is delivered
        os.remove(self.p(5, "saves", "final.mp4"))
        os.remove(self.p(5, "saves", "qa_report.json"))
        H.make_avatar_video(self.p(5, "prior", "reel.mp4"), seconds=12, size="1080x1920")
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 4. Deliver"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("changed after the scorecard", r.stdout)
        self.assertFalse(os.path.exists(self.p(5, "saves", "final.mp4")))

    def test_step5_a_look_answered_no_fails_and_nothing_is_delivered(self):
        setup = self.stage5()
        card = self.gate(setup)
        looks = [c["id"] for c in card["checks"] if c["status"] == "LOOK"]
        write(self.p(5, "work", "answers.json"),
              json.dumps({k: {"answer": "no" if k == "page_cards_readable" else "yes", "note": "x"} for k in looks}))
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 3. Answer the looks"))
        self.assertNotEqual(r.returncode, 0)
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 4. Deliver"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("DELIVERY: REFUSED", r.stdout)
        self.assertFalse(os.path.exists(self.p(5, "saves", "final.mp4")))
        self.assertFalse(os.path.exists(self.p(5, "saves", "qa_report.json")))

    def test_step5_a_missing_answer_stops_the_step(self):
        setup = self.stage5()
        card = self.gate(setup)
        looks = [c["id"] for c in card["checks"] if c["status"] == "LOOK"]
        write(self.p(5, "work", "answers.json"), json.dumps({k: {"answer": "yes", "note": "x"} for k in looks[1:]}))
        self.assertNotEqual(self.bash(5, setup + "\n" + bash_block(S5, "### 3. Answer the looks")).returncode, 0)
        self.assertNotEqual(self.bash(5, setup + "\n" + bash_block(S5, "### 4. Deliver")).returncode, 0)
        self.assertFalse(os.path.exists(self.p(5, "saves", "final.mp4")))

    def test_step5_a_reel_longer_than_the_narration_fails_verify_and_the_gate(self):
        setup = self.stage5()
        H.make_avatar_video(self.p(5, "work", "long.mp4"), seconds=20, size="270x480")
        self.ok(5, 'python3 "$RECIPE_DIR/scripts/make_base_reel.py" --avatar work/long.mp4 --out prior/reel.mp4')
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("reel_length", r.stdout)
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 2. Run the quality gate"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("duration_window", read(self.p(5, "work", "scorecard.json")))

    def test_step5_verify_names_a_save_that_is_missing_or_wrong(self):
        setup = self.stage5()
        os.remove(self.p(5, "prior", "comp_receipt.json"))
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.assertNotEqual(r.returncode, 0)
        r = self.bash(5, 'python3 "$RECIPE_DIR/scripts/verify_outputs.py" --out saves/verify.json')
        self.assertEqual(r.returncode, 1)
        self.assertIn("save_comp_receipt.json: missing or empty", r.stdout)

    def test_step5_a_plan_this_recipe_cannot_build_fails_verify(self):
        setup = self.stage5()
        plan = H.valid_plan()
        plan["visuals"][2]["shot_type"] = "text_card"
        write(self.p(5, "prior", "remake_plan.json"), json.dumps(plan))
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("plan_schema", r.stdout)

    def test_step5_verify_fails_when_reference_files_are_left(self):
        setup = self.stage5()
        write(self.p(5, "ref", "words.json"), json.dumps(timed(REF_TEXT)))
        r = self.bash(5, setup + "\n" + bash_block(S5, "### 1. Verify every save"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("still there: ref/words.json", r.stdout)


class StaticChecks(unittest.TestCase):
    NAMES = (S1, S2, S3, S4, S5)

    def test_step_files_have_the_blocks_the_tests_use(self):
        heads = {S1: ["## How", "### 1.", "### 2.", "### 3.", "### 4.", "### 5.", "### 6."],
                 S2: ["## How", "### 3.", "### 4."],
                 S3: ["## How", "### 1.", "### 2.", "### 3."],
                 S4: ["## How", "### 1.", "### 2.", "### 4.", "### 5."],
                 S5: ["## How", "### 1.", "### 2.", "### 3.", "### 4."]}
        for name, hs in heads.items():
            for h in hs:
                self.assertTrue(bash_block(name, h), (name, h))
            self.assertTrue(bash_block(name, "## How").startswith("set -eu"), name)
            self.assertIn("absolute paths", bash_block(name, "## How"), name)

    def test_every_ffmpeg_and_ffprobe_call_in_the_steps_reads_local_files_only(self):
        for name in self.NAMES:
            for block in re.findall(r"```bash\n(.*?)\n```", read(os.path.join(STEPS, name)), re.S):
                for line in block.splitlines():
                    if re.match(r"\s*(ffmpeg|ffprobe)\b", line):
                        self.assertIn("-protocol_whitelist file", line, line)

    def test_a_relative_recipe_or_blocks_folder_is_refused(self):
        for name in self.NAMES:
            r = subprocess.run([BASH, "-c", bash_block(name, "## How")], capture_output=True, text=True,
                               env={"PATH": os.environ["PATH"], "RECIPE_DIR": "recipes/r-reel-remake", "BLOCKS_DIR": "blocks"})
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn("absolute paths", r.stdout)

    def test_options_are_arrays_never_one_unquoted_text_string(self):
        for name in self.NAMES:
            for block in re.findall(r"```bash\n(.*?)\n```", read(os.path.join(STEPS, name)), re.S):
                self.assertNotRegex(block, r"\$\{?[A-Z_]*(ARGS|OPTS|FLAGS)\}?[ \n]", name)
                self.assertNotRegex(block, r"\$\{[A-Za-z_]+:\+[^}]*\}", name)
                for m in re.finditer(r"\$\{(\w+)\[@\]\}", block):
                    self.assertIn('"${%s[@]}"' % m.group(1), block)

    def test_no_step_puts_order_text_or_a_key_on_a_command_line(self):
        for name in self.NAMES:
            text = read(os.path.join(STEPS, name))
            self.assertNotRegex(text, r"--api-key|--key[ =]|HEYGEN_API_KEY=[A-Za-z0-9]")
            self.assertNotIn("eval ", text)
            self.assertNotIn("bash -c", text)
            self.assertNotIn("set -x", text)

    def test_the_download_blocks_are_the_only_ones_that_install_anything(self):
        for name in self.NAMES:
            for block in re.findall(r"```bash\n(.*?)\n```", read(os.path.join(STEPS, name)), re.S):
                if "hf_install.py" in block or "fetch_gsap.py" in block:
                    self.assertEqual(name, S4)
                self.assertNotRegex(block, r"\b(curl|wget|npm install|pip install|brew install)\b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
