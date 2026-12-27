#!/usr/bin/env python3
"""End-to-end test of r-reel-remake-plan through the step files' own bash blocks.

  python3 -I -m unittest discover -s recipes/r-reel-remake-plan/test -v     (from the repository root)

No account, no key, no network. It runs:

  * the bash blocks of the four step files, read from the step files themselves;
  * the REAL blocks/b-audio/scripts/transcribe.py with a small fake speech tool (no model, no speech);
  * the REAL blocks/b-broll-sync validate-scene-plan.js when node is installed (skipped by name otherwise);
  * the REAL blocks/b-qa-gate/check.py on the pages, whose pictures come from a stand-in for b-page-capture.

The bot's eyes are stood in for by answer files written by the test: the frames are real, but nobody looks
at them. NOT run here: a real whisper.cpp model, a real reference reel, a real bot, a real Chrome (test_draw_plan.py
has one test with it).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import helpers as H
from helpers import BLOCKS, FFMPEG, NODE, RECIPE, REF_TEXT, STEPS, make_cut_video, read, shot_row, timed, write

import breakdown_schema

BASH = shutil.which("bash")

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

S1, S2, S3, S4 = "01-breakdown-and-script.md", "02-plan-our-version.md", "03-draw-the-plan.md", "04-final-checks.md"
PRIOR_FOR = {2: ("breakdown.json", "script.md"),
             3: ("breakdown.json", "script.md", "remake_plan.json", "plan.md"),
             4: ("breakdown.json", "breakdown_report.md", "script.md", "overlap.json", "shape.json", "cleanup.json",
                 "remake_plan.json", "plan.md", "scene_plan.json", "captures.json", "pages.json")}


def bash_block(name, heading, nth=0):
    """The nth ```bash block after `heading` in a step file."""
    text = read(os.path.join(STEPS, name))
    at = text.index(heading)
    return re.findall(r"```bash\n(.*?)\n```", text[at:], re.S)[nth]


@unittest.skipUnless(FFMPEG and BASH, "ffmpeg, ffprobe and bash are needed")
class Chain(unittest.TestCase):
    """Four step folders, as under CFW Social: each starts fresh and gets only the earlier saves as prior/."""

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="remake-e2e-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.tools = os.path.join(self.root, "tools")           # the speech tool and its model live outside any step folder
        whisper = os.path.join(self.tools, "fake-whisper")
        write(whisper, FAKE_WHISPER.format(py=sys.executable))
        os.chmod(whisper, 0o755)
        write(os.path.join(self.tools, "model.bin"), "fake model bytes")
        self.dirs = {}
        self.new_step(1)
        make_cut_video(self.p(1, "inputs", "reference_reel", "ref.mp4"), shots=(5, 5, 5, 5))

    def new_step(self, n):
        wd = os.path.join(self.root, "step%d" % n)
        self.dirs[n] = wd
        for name, text in (("topic", "Why tomatoes split after rain.\n"), ("cta", "Follow for more.\n"), ("presenter", "yes\n")):
            write(os.path.join(wd, "inputs", name, name + ".md"), text)
        write(os.path.join(wd, "brief.json"), json.dumps({"intent": "x", "brand": {"name": "Test brand"}}))
        return wd

    def p(self, n, *parts):
        return os.path.join(self.dirs[n], *parts)

    def start(self, n):
        """A fresh folder for step n, with the earlier saves moved in as prior/ files (only the ones the step lists)."""
        self.new_step(n)
        names = list(PRIOR_FOR.get(n, ()))
        if n == 4:
            names += [x for x in os.listdir(self.p(3, "saves")) if x.endswith(".png")]
        for name in names:
            src = next(self.p(k, "saves", name) for k in (1, 2, 3) if k in self.dirs and os.path.exists(self.p(k, "saves", name)))
            os.makedirs(self.p(n, "prior"), exist_ok=True)
            shutil.copy(src, self.p(n, "prior", name))

    def bash(self, n, code, recipe_dir=RECIPE, blocks=BLOCKS, extra=None, path=None):
        env = dict(os.environ)
        env.update(RECIPE_DIR=recipe_dir, BLOCKS_DIR=blocks, WHISPER_VERSION="9.9.9-fake",
                   WHISPER_MODEL=os.path.join(self.tools, "model.bin"), WHISPER_MODEL_DIR=self.tools,
                   WHISPER_BIN=os.path.join(self.tools, "fake-whisper"))
        if path is not None:
            env["PATH"] = path
        env.update(extra or {})
        return subprocess.run([BASH, "-c", "set -eu\n" + code], cwd=self.dirs[n], env=env, capture_output=True, text=True, timeout=900)

    def ok(self, n, code, **kw):
        r = self.bash(n, code, **kw)
        self.assertEqual(r.returncode, 0, "STDOUT:\n%s\nSTDERR:\n%s" % (r.stdout, r.stderr))
        return r

    # ---- step 1 -----------------------------------------------------------------------------------
    def step1_to_answers(self):
        setup = bash_block(S1, "## How")
        self.ok(1, setup + "\n" + bash_block(S1, "### 1. Take in the reference"))
        words = json.loads(read(self.p(1, "ref", "words.json")))
        self.assertEqual([w["text"] for w in words], ["Hello", "world.", "again"])      # the real b-audio ran the fake tool
        # the fake tool hears three words; put a made-up transcript in its place for the rest of the chain
        write(self.p(1, "ref", "words.json"), json.dumps(timed(REF_TEXT, gap=0.2, pause=0.2)))
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 2. Measure the shots"))
        self.assertIn("SHOTS: 4 shots in 20.0 s", r.stdout)
        self.ok(1, setup + "\n" + bash_block(S1, "### 3. Look at the frames"))
        looks = json.loads(read(self.p(1, "work", "looks.json")))
        self.assertEqual([s["id"] for s in looks["shots"]], ["S01", "S02", "S03", "S04"])
        # the bot's eyes: answers written by the test (the frames exist, nobody looks at them)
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
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 4. Finalize the breakdown"))
        self.assertIn("BREAKDOWN: 4 shots, 4 beats", r.stdout)
        return setup

    def good_script(self, extra_first=""):
        counts = (12, 18, 18, 13)                                           # 61 words, like the made-up transcript
        paras = [" ".join("tomato%dx%d" % (i, k) for k in range(n)) + "." for i, n in enumerate(counts)]
        paras[0] = extra_first + paras[0]
        write(self.p(1, "work", "script.txt"), "\n\n".join(paras))

    def step1(self):
        setup = self.step1_to_answers()
        self.good_script()
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        self.assertIn("SHAPE: PASS (61 words, 4 beats)", r.stdout)
        self.assertIn("OVERLAP: PASS", r.stdout)
        r = self.ok(1, setup + "\n" + bash_block(S1, "### 6. Delete the reference"))
        self.assertIn("CLEANUP: PASS", r.stdout)
        self.assertIn("CLEANUP CHECK: PASS", r.stdout)
        return setup

    def good_plan(self):
        bd = json.loads(read(self.p(2, "prior", "breakdown.json")))
        vis = [
            {"id": "V01", "start_s": 0.0, "end_s": 5.0, "mirrors_beat": "hook", "shot_type": "split_presenter_media",
             "media_source": "own_footage", "effect": None, "label": None,
             "caption_cues": [{"t": 1.0, "words": ["tomato0x0", "tomato0x1"], "pill": "tomato0x0"}]},
            {"id": "V02", "start_s": 5.0, "end_s": 10.0, "mirrors_beat": "item_1", "shot_type": "media_only",
             "media_source": "graphic_card", "effect": None, "label": {"ordinal": "One", "name_words": 2},
             "caption_cues": [{"t": 6.0, "words": ["tomato1x0"], "pill": None}]},
            {"id": "V03", "start_s": 10.0, "end_s": 15.0, "mirrors_beat": "item_2", "shot_type": "media_only",
             "media_source": "effect_sample", "effect": "e-stamp", "label": {"ordinal": "Two", "name_words": 1},
             "caption_cues": []},
            {"id": "V04", "start_s": 15.0, "end_s": 20.0, "mirrors_beat": "close", "shot_type": "fullframe_presenter",
             "media_source": "own_footage", "effect": None, "label": None,
             "caption_cues": [{"t": 16.0, "words": ["tomato3x0", "tomato3x1", "tomato3x2"], "pill": "tomato3x1"}]}]
        write(self.p(2, "work", "remake_plan.json"), json.dumps({
            "plan_version": 1, "mirrors": {"breakdown_shot_count": bd["video"]["shot_count"],
                                           "breakdown_duration_s": bd["video"]["duration_s"]},
            "duration_s": 20.0, "presenter": "yes", "visuals": vis}))

    def test_step1_makes_the_breakdown_the_script_and_deletes_the_reference(self):
        self.step1()
        bd = json.loads(read(self.p(1, "saves", "breakdown.json")))
        breakdown_schema.validate_breakdown(bd)
        self.assertEqual(bd["video"]["shot_count"], 4)
        self.assertEqual(bd["video"]["word_count"], 61)
        self.assertEqual(sorted(os.listdir(self.p(1, "saves"))),
                         ["breakdown.json", "breakdown_report.md", "cleanup.json", "overlap.json", "script.md", "shape.json"])
        for gone in ("ref", os.path.join("work", "frames"), os.path.join("work", "storyboard.jpg"), os.path.join("work", "looks.json")):
            self.assertFalse(os.path.exists(self.p(1, gone)), gone)
        self.assertTrue(os.path.exists(self.p(1, "inputs", "reference_reel", "ref.mp4")))   # the person's file stays
        for name in os.listdir(self.p(1, "saves")):                            # nothing of the made-up reference was saved
            text = read(self.p(1, "saves", name)).lower()
            for w in ("garden", "kink", "nozzle", "washer", "blame"):
                self.assertNotIn(w, text, name)
        self.assertIn("## 6. Word budget", read(self.p(1, "saves", "breakdown_report.md")))

    def blocks_with_a_stand_in_browser(self):
        blocks = os.path.join(self.root, "blocks")
        H.fake_capture_block(blocks)
        shutil.copytree(os.path.join(BLOCKS, "b-qa-gate"), os.path.join(blocks, "b-qa-gate"))
        return blocks

    def test_the_four_steps_end_to_end_in_four_folders(self):
        self.step1()
        self.start(2)
        self.assertEqual(sorted(os.listdir(self.p(2, "prior"))), ["breakdown.json", "script.md"])
        self.assertFalse(os.path.exists(self.p(2, "ref")))
        self.good_plan()
        setup2 = bash_block(S2, "## How")
        r = self.ok(2, setup2 + "\n" + bash_block(S2, "### 2. Check the plan"))
        self.assertIn("CHECK PLAN: PASS (4 visuals, 4 scenes", r.stdout)
        if NODE:
            self.assertIn("[scene_plan] OK: 4 scenes", r.stdout)
        else:
            self.assertIn("node is not installed", r.stdout)
        self.assertEqual(sorted(os.listdir(self.p(2, "saves"))), ["plan.md", "remake_plan.json", "scene_plan.json"])
        # step 2, sub-step 3: the plan names no page, so nothing is captured and the receipt says so
        r = self.ok(2, setup2 + "\n" + bash_block(S2, "### 3. Capture the pages"))
        self.assertIn("CAPTURE: none", r.stdout)
        self.assertEqual(sorted(os.listdir(self.p(2, "saves"))), ["captures.json", "plan.md", "remake_plan.json", "scene_plan.json"])
        self.assertEqual(json.loads(read(self.p(2, "saves", "captures.json")))["status"], "none")
        # step 3: draw the pages, measure them with the real gate, answer the looks
        self.start(3)
        self.assertEqual(sorted(os.listdir(self.p(3, "prior"))), sorted(PRIOR_FOR[3]))
        blocks = self.blocks_with_a_stand_in_browser()
        setup3 = bash_block(S3, "## How")
        r = self.ok(3, setup3 + "\n" + bash_block(S3, "### 1. Draw the pages"), blocks=blocks)
        count = json.loads(read(self.p(3, "saves", "pages.json")))["count"]
        self.assertIn("PAGES: %d drawn, 1080x1920" % count, r.stdout)
        self.ok(3, setup3 + "\n" + bash_block(S3, "### 2. Measure every page"), blocks=blocks)
        looks = setup3 + "\n" + bash_block(S3, "### 3. Look at every page")
        r = self.bash(3, looks, blocks=blocks)
        self.assertIn("page 1 did not pass the looks", r.stdout)                 # nobody has looked yet
        text = read(os.path.join(STEPS, S3))
        answers = json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1))
        for n in range(1, count + 1):
            write(self.p(3, "work", "qa", "answers_%d.json" % n), json.dumps(answers))
        self.ok(3, looks, blocks=blocks)
        for n in range(1, count + 1):
            self.assertEqual(json.loads(read(self.p(3, "work", "qa", "final_%d.json" % n)))["verdict"], "PASS")
        write(self.p(3, "work", "qa", "answers_%d.json" % count), json.dumps(dict(answers, nothing_cut_off={"answer": "no", "note": "x"})))
        r = self.bash(3, looks, blocks=blocks)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("page %d did not pass the looks" % count, r.stdout)
        # step 4: check everything the earlier steps saved
        self.start(4)
        setup4 = bash_block(S4, "## How")
        r = self.ok(4, setup4 + "\n" + bash_block(S4, "### Verify every save"))
        self.assertIn("VERIFY: PASS", r.stdout)
        verify = json.loads(read(self.p(4, "saves", "verify.json")))
        self.assertIn(["pages_drawn", "PASS"], [[c["id"], c["status"]] for c in verify["checks"]])
        self.assertEqual(verify["verdict"], "PASS")
        self.assertEqual(verify["scene_plan_validator"], "ok" if NODE else "skipped")
        if NODE:
            self.assertIn("scene_plan_validator", [c["id"] for c in verify["checks"]])
        scene = json.loads(read(self.p(2, "saves", "scene_plan.json")))
        self.assertEqual([s["kind"] for s in scene["scenes"]], ["avatar", "graphic", "graphic", "avatar"])
        self.assertEqual(scene["scenes"][2]["effect"], "e-stamp")
        for path in [self.p(n, "saves", x) for n in (2, 3, 4) for x in os.listdir(self.p(n, "saves"))]:
            if not path.endswith(".png"):
                name, text = os.path.basename(path), read(path).lower()
                for w in ("garden", "kink", "nozzle", "washer", "blame"):
                    self.assertNotIn(w, text, name)

    def test_step1_refuses_a_script_that_shares_six_words_and_saves_nothing_more(self):
        setup = self.step1_to_answers()
        self.good_script(extra_first="check the washer before you blame ")        # six words from the reference
        r = self.bash(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("OVERLAP: FAIL", r.stdout)
        self.assertNotIn("washer", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.p(1, "saves", "script.md")))
        self.assertTrue(os.path.exists(self.p(1, "ref", "words.json")))            # nothing is deleted until the script passes

    def test_step1_cleanup_fails_when_a_run_of_reference_words_got_into_a_save_and_stays_failed(self):
        setup = self.step1_to_answers()
        self.good_script()
        self.ok(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        with open(self.p(1, "saves", "breakdown_report.md"), "a", encoding="utf-8") as fh:
            fh.write("\nremember every kink in the line steals half the flow\n")
        step6 = bash_block(S1, "### 6. Delete the reference")
        r = self.bash(1, setup + "\n" + step6)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("a run of reference words is in saves/breakdown_report.md", r.stdout)
        self.assertNotIn("kink", r.stdout)
        self.assertEqual(json.loads(read(self.p(1, "saves", "cleanup.json")))["verdict"], "FAIL")
        # fixing the file does not give a pass: the reference is gone, so the scan cannot run again
        write(self.p(1, "saves", "breakdown_report.md"), "fixed\n")
        r = self.bash(1, setup + "\n" + step6)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("an earlier clean-up in this folder failed", r.stdout)
        self.assertEqual(json.loads(read(self.p(1, "saves", "cleanup.json")))["verdict"], "FAIL")

    def test_step1_cleanup_deletes_a_contact_sheet_the_bot_made(self):
        setup = self.step1_to_answers()
        self.good_script()
        self.ok(1, setup + "\n" + bash_block(S1, "### 5. Write our script"))
        shutil.copy(self.p(1, "work", "frames", "S01_mid.jpg"), self.p(1, "work", "contact_sheet.jpg"))
        self.ok(1, setup + "\n" + bash_block(S1, "### 6. Delete the reference"))
        self.assertFalse(os.path.exists(self.p(1, "work", "contact_sheet.jpg")))

    def test_steps_stop_with_one_line_when_the_folders_are_not_set(self):
        for n, name in ((1, S1), (2, S2), (3, S3), (4, S4)):
            r = self.bash(1, bash_block(name, "## How"), recipe_dir="relative/path")
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn("RECIPE_DIR and BLOCKS_DIR must be set to absolute paths", r.stdout)

    def test_steps_2_to_4_stop_when_the_prior_saves_are_missing(self):
        self.new_step(2)
        r = self.bash(2, bash_block(S2, "## How"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("prior/breakdown.json is missing", r.stdout)
        for n, name, first in ((3, S3, "remake_plan.json"), (4, S4, "breakdown.json")):
            self.new_step(n)
            r = self.bash(n, bash_block(name, "## How"))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("prior/%s is missing or empty" % first, r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
