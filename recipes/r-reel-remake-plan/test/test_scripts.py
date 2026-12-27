#!/usr/bin/env python3
"""Tests for the r-reel-remake-plan scripts. No account, no private file, no network.

  python3 -I -m unittest discover -s recipes/r-reel-remake-plan/test -v     (from the repository root)

Media is made with ffmpeg in temporary folders. A test that needs ffmpeg (or node) is skipped, by name, when
it is missing. The transcripts here are made up.
"""
import json
import os
import re
import shutil
import sys
import unittest

import helpers as H
from helpers import (REF_TEXT, SCRIPT, WorkDir, deep, make_cut_video, read, timed, valid_breakdown, valid_plan, visual, write)

import capture_pages  # noqa: E402  (path set by helpers)
import check_plan  # noqa: E402
import draw_plan  # noqa: E402
import plan_schema  # noqa: E402
from rp_common import Stop  # noqa: E402


class Overlap(WorkDir):
    REF = "the quick brown fox jumps over the lazy dog near the river bank today"

    def check(self, script, *extra):
        write(self.p("script.txt"), script)
        write(self.p("ref.txt"), self.REF)
        return self.run_script("check_overlap.py", "--script", "script.txt", "--reference", "ref.txt", *extra)

    def test_six_in_a_row_is_refused(self):
        r = self.check("I once saw that the quick brown fox jumps over a gate")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("OVERLAP: FAIL", r.stdout)
        self.assertIn("longest shared run 6", r.stdout)

    def test_five_in_a_row_is_accepted(self):
        r = self.check("I once saw that the quick brown fox jumps and ran off")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("longest shared run 5", r.stdout)


class ShapeWindow(WorkDir):
    """This recipe never widens the 15 percent word window, and it writes the window it used to a receipt."""

    def setUp(self):
        super().setUp()
        self.put_json("prior/breakdown.json", valid_breakdown())
        write(self.p("prior", "script.md"), SCRIPT)

    def shape(self, *extra):
        return self.run_script("check_script_shape.py", "--breakdown", "prior/breakdown.json", "--script", "prior/script.md", *extra)

    def test_a_window_above_fifteen_percent_is_refused_even_with_a_clip(self):
        write(self.p("inputs", "presenter_clip", "me.mp4"), "a clip")
        for tol in ("0.16", "0.2", "0.5", "0.6", "nan"):
            with self.subTest(tol=tol):
                self.assertEqual(self.shape("--tolerance", tol).returncode, 2)
        self.assertEqual(self.shape("--tolerance", "0.15").returncode, 0)
        self.assertEqual(self.shape("--tolerance", "0.1").returncode, 0)

    def test_the_receipt_is_numbers_only_and_says_pass_or_fail(self):
        r = self.shape("--receipt", "saves/shape.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        got = json.loads(read(self.p("saves", "shape.json")))
        self.assertEqual(sorted(got), ["allowed_max", "allowed_min", "check", "tolerance", "verdict", "words"])
        self.assertEqual((got["check"], got["tolerance"], got["verdict"]), ("shape", 0.15, "PASS"))
        self.assertLessEqual(got["allowed_min"], got["words"])
        self.assertLessEqual(got["words"], got["allowed_max"])
        self.put_json("prior/breakdown.json", dict(valid_breakdown(), video=dict(valid_breakdown()["video"], word_count=200)))
        r = self.shape("--receipt", "saves/shape.json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(read(self.p("saves", "shape.json")))["verdict"], "FAIL")


class PlanSchema(unittest.TestCase):
    def problems(self, plan, **kw):
        return plan_schema.plan_problems(plan, valid_breakdown(), H.EFFECTS, SCRIPT if kw.get("script", True) else None)

    def assert_one(self, plan, text):
        bad = self.problems(plan)
        self.assertTrue(any(text in b for b in bad), (text, bad))

    def test_a_good_plan_passes(self):
        self.assertEqual(self.problems(valid_plan()), [])
        plan_schema.validate_plan(valid_plan(), valid_breakdown(), H.EFFECTS, SCRIPT)

    def test_a_notes_key_and_other_stray_keys_are_refused(self):
        plan = valid_plan()
        plan["visuals"][1]["notes"] = "show the page"
        self.assert_one(plan, "unexpected key (notes)")
        plan = valid_plan()
        plan["summary"] = "x"
        self.assert_one(plan, "unexpected key (summary)")

    def test_the_beat_set_must_match_the_reference(self):
        plan = valid_plan()
        for v in plan["visuals"]:
            if v["mirrors_beat"] == "item_2":
                v["mirrors_beat"] = "item_1"
        self.assert_one(plan, "beats do not match")

    def test_duration_drift_of_thirty_percent_is_refused(self):
        plan = valid_plan()
        plan["duration_s"] = 39.0
        plan["visuals"][-1]["end_s"] = 39.0
        self.assert_one(plan, "duration_s is 39.0")

    def test_a_caption_word_that_is_not_in_the_script_is_refused(self):
        plan = valid_plan()
        plan["visuals"][1]["caption_cues"][0]["words"] = ["tomato"]
        self.assert_one(plan, "a caption word is not in the script")

    def test_an_effect_that_does_not_exist_is_refused(self):
        plan = valid_plan()
        plan["visuals"][2]["effect"] = "e-no-such-effect"
        self.assert_one(plan, "does not exist")
        plan = valid_plan()
        plan["visuals"][2]["effect"] = "../effects/e-stamp"
        self.assert_one(plan, "bad effect")

    def test_overlapping_visuals_and_gaps_are_refused(self):
        plan = valid_plan()
        plan["visuals"][2]["start_s"] = 9.0
        self.assert_one(plan, "overlap")
        plan = valid_plan()
        plan["visuals"][2]["start_s"] = 11.0
        self.assert_one(plan, "leave a gap")

    def test_beat_lengths_and_item_visual_counts(self):
        plan = valid_plan()
        plan["visuals"][0]["end_s"] = 9.0                       # the hook is now 9 s against 5 s
        plan["visuals"][1]["start_s"] = 9.0
        plan["visuals"][1]["caption_cues"][0]["t"] = 9.5
        self.assert_one(plan, "beat hook is 9.0 s")
        bd = valid_breakdown()
        bd["pattern"]["beat_table"][1]["shots"] = ["S02", "S03", "S04"]       # the reference item had 3 shots
        plan = valid_plan()
        plan["visuals"][2]["mirrors_beat"] = "item_2"          # item_1 now has one visual
        plan["visuals"][1]["end_s"] = 15.0
        plan["visuals"][2]["start_s"] = 15.0
        plan["visuals"][2]["end_s"] = 15.5
        bad = plan_schema.plan_problems(plan, bd, H.EFFECTS, None)
        self.assertTrue(bad)

    def test_without_a_presenter_no_visual_shows_or_films_one(self):
        plan = valid_plan()
        plan["presenter"] = "no"
        self.assertEqual(self.problems(plan), ["visual %d: presenter is no, so show a card, a drawing or a screen here, not the presenter" % n for n in (1, 2, 4, 6)])
        for v in plan["visuals"]:
            v["shot_type"] = "media_only"
        self.assertEqual(self.problems(plan), ["visual %d: presenter is no, so own_footage cannot be used: choose another media_source" % n for n in (1, 6)])
        for v in plan["visuals"]:
            v["media_source"] = "graphic_card"
        self.assertEqual(self.problems(plan), [])

    def test_labels_cues_and_ids(self):
        for mutate, text in ((lambda p: p["visuals"][1].update(label={"ordinal": "Eleven", "name_words": 2}), "bad label"),
                             (lambda p: p["visuals"][1].update(label={"ordinal": "One", "name_words": 9}), "bad label"),
                             (lambda p: p["visuals"][0]["caption_cues"][0].update(pill="effects now"), "bad caption cue"),
                             (lambda p: p["visuals"][0]["caption_cues"][0].update(t=7.0), "outside the visual"),
                             (lambda p: p["visuals"][0].update(media_source="a movie"), "bad media_source"),
                             (lambda p: p["visuals"][3].update(id="V01"), "bad id"),
                             (lambda p: p["visuals"][3].update(id="V001"), "bad id")):           # the pages call both of them Visual 1
            plan = valid_plan()
            mutate(plan)
            self.assert_one(plan, text)

    def test_pages_are_optional_and_must_be_plain_https_pages(self):
        plan = valid_plan()
        self.assertEqual(self.problems(plan), [])
        plan["pages"] = []
        self.assertEqual(self.problems(plan), [])
        plan["pages"] = [{"id": "V02", "url": "https://github.com/example/tool"}, {"id": "docs-home", "url": "https://example.org/a/b?x=1#top"}]
        self.assertEqual(self.problems(plan), [])
        for bad in ({"id": "V02", "url": "http://example.org/"},                 # not https
                    {"id": "V02", "url": "file:///etc/hosts"},
                    {"id": "V02", "url": "javascript:alert(1)"},
                    {"id": "V02", "url": "https://user:pw@example.org/"},       # a login part
                    {"id": "V02", "url": "https://example.org/a b"},            # a space
                    {"id": "V02", "url": "https://example.org/" + "a" * 300},   # too long
                    {"id": "Docs", "url": "https://example.org/"},              # upper case slug
                    {"id": "V77", "url": "https://example.org/"},               # names no visual of this plan
                    {"id": "V02", "url": "https://example.org/", "note": "x"},  # a stray key
                    {"id": "V02"}):
            plan = valid_plan()
            plan["pages"] = [bad]
            self.assertTrue(any("page 1" in p for p in self.problems(plan)), bad)
        plan = valid_plan()
        plan["pages"] = [{"id": "a", "url": "https://example.org/"}, {"id": "a", "url": "https://example.org/b"}]
        self.assertTrue(any("page 2" in p for p in self.problems(plan)))
        plan["pages"] = [{"id": "p%d" % i, "url": "https://example.org/%d" % i} for i in range(12)]
        self.assertEqual(self.problems(plan), [])
        plan["pages"].append({"id": "p12", "url": "https://example.org/12"})
        self.assertTrue(any("at most 12" in p for p in self.problems(plan)))
        plan["pages"] = "https://example.org/"
        self.assertTrue(any("pages must be a list" in p for p in self.problems(plan)))

    def test_a_loopback_page_with_a_port_is_a_plan_page_but_other_http_pages_are_not(self):
        visuals = valid_plan()["visuals"]
        for url in ("http://127.0.0.1:8000/", "http://127.0.0.1:8123/docs/index.html?x=1"):
            self.assertEqual(plan_schema.page_problems([{"id": "V02", "url": url}], visuals), [], url)
        for url in ("http://127.0.0.1/", "http://127.0.0.1:8/", "http://127.0.0.2:8000/", "http://localhost:8000/", "http://example.com/",
                    "http://127.0.0.1:8000@evil.example/", "http://127.0.0.1:8000.evil.example/", "http://127.0.0.1:80000x/"):
            self.assertTrue(plan_schema.page_problems([{"id": "V02", "url": url}], visuals), url)


FAKE_VALIDATOR = "process.stderr.write('[scene_plan] refused\\n'); process.exit(1);\n"


class CheckPlan(WorkDir):
    def setUp(self):
        super().setUp()
        self.put_json("prior/breakdown.json", valid_breakdown())
        self.put_json("work/remake_plan.json", valid_plan())
        write(self.p("prior", "script.md"), SCRIPT)

    def check(self, *extra):
        return self.run_script("check_plan.py", *extra)

    def saved(self):
        return [n for n in ("remake_plan.json", "plan.md", "scene_plan.json") if os.path.exists(self.p("saves", n))]

    def test_a_good_plan_writes_the_three_saves_and_nothing_else(self):
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(os.listdir(self.p("saves"))), ["plan.md", "remake_plan.json", "scene_plan.json"])
        md = read(self.p("saves", "plan.md"))
        self.assertIn("## Shoot list\n\n- Presenter on camera: V01 (5.0 s), V02 (5.0 s), V04 (5.0 s), V06 (5.0 s)\n- Other clips you film: V01 (5.0 s)\n"
                      "- Screen recordings or page pictures: V02 (5.0 s), V04 (5.0 s)\n- Stock clips with a licence: none\n", md)
        self.assertIn("## Build list", md)
        self.assertIn("e-giant-captions", md)
        self.assertIn("FREE effects", md)                          # the pill word is marked in capitals
        scene = json.loads(read(self.p("saves", "scene_plan.json")))
        self.assertEqual(scene["version"], 1)
        self.assertEqual(scene["bed_duration"], 30.0)
        self.assertEqual([s["kind"] for s in scene["scenes"]], ["avatar", "graphic", "graphic", "graphic", "graphic", "avatar"])
        self.assertEqual(scene["scenes"][1]["headline"], "STAMP")
        self.assertEqual(scene["scenes"][3]["headline"], 'GIANT <span class="accent">CAPTIONS</span>')
        self.assertEqual(scene["scenes"][2]["headline"], "ITEM 1")
        self.assertEqual(scene["scenes"][1]["media_source"], "screen_capture")
        self.assertEqual(scene["scenes"][0]["start"], 0.0)
        self.assertEqual(scene["scenes"][-1]["end"], 30.0)
        self.assertEqual(scene, json.loads(read(self.p("work", "stage_scene_plan.json"))))       # built in work/, then promoted
        self.assertTrue(os.path.getsize(self.p("work", "stage_script_words.json")) > 0)

    def test_the_pages_of_a_plan_are_listed_in_the_readable_plan(self):
        plan = valid_plan()
        plan["pages"] = [{"id": "V02", "url": "https://example.org/one"}]
        self.put_json("work/remake_plan.json", plan)
        r = self.run_script("check_plan.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("## Pages to capture\n\n- V02: https://example.org/one", read(self.p("saves", "plan.md")))
        self.assertEqual(json.loads(read(self.p("saves", "remake_plan.json")))["pages"], plan["pages"])

    def test_the_plan_must_say_what_the_person_answered_about_the_presenter(self):
        answer = self.p("inputs", "presenter", "presenter.md")
        write(answer, "no\n")
        self.fails(valid_plan(), text="the person answered presenter no and the plan says yes: change the plan, not the answer")
        write(answer, "\ufeffYes\r\n")
        self.assertEqual(self.check().returncode, 0)
        plan = valid_plan()
        plan["presenter"] = "no"
        for v in plan["visuals"]:
            v.update(shot_type="text_card", media_source="none")
        shutil.rmtree(self.p("saves"))
        self.fails(plan, text="the person answered presenter yes and the plan says no")
        write(answer, "no")
        self.assertEqual(self.check().returncode, 0)
        write(answer, "Yes.")
        shutil.rmtree(self.p("saves"))
        self.fails(plan, text="the person answered presenter yes and the plan says no")

    def test_an_answer_that_is_not_yes_or_no_is_a_note_never_a_guess(self):
        write(self.p("inputs", "presenter", "presenter.md"), "no idea yet")
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("note: inputs/presenter/presenter.md is not a plain yes or no, so the plan was not compared with it", r.stdout)

    def test_it_needs_no_reference_files(self):
        self.assertFalse(os.path.exists(self.p("ref")))
        self.assertEqual(self.check().returncode, 0)

    def test_the_scene_plan_passes_the_b_broll_sync_validator(self):
        self.need_node()
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("scene plan checked", r.stdout)
        self.assertIn("[scene_plan] OK: 6 scenes", r.stdout)

    def test_without_node_a_note_is_printed_and_the_check_still_passes(self):
        env_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.path.dirname(sys.executable)      # a folder with python and no node
        try:
            import shutil
            if shutil.which("node"):
                self.skipTest("node lives next to python here")
            r = self.check()
        finally:
            os.environ["PATH"] = env_path
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("node is not installed", r.stdout)
        self.assertIn("not checked", r.stdout)

    def fails(self, plan=None, script=None, text=None):
        if plan is not None:
            self.put_json("work/remake_plan.json", plan)
        if script is not None:
            write(self.p("prior", "script.md"), script)
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        if text:
            self.assertIn(text, r.stdout)
        self.assertEqual(self.saved(), [])                         # nothing is saved on a failure
        return r

    def test_each_kind_of_failure_is_listed_and_saves_nothing(self):
        plan = valid_plan()
        plan["visuals"][1]["caption_cues"][0]["words"] = ["tomato"]
        self.fails(plan, text="a caption word is not in the script")
        plan = valid_plan()
        plan["visuals"][2]["effect"] = "e-no-such-effect"
        self.fails(plan, text="does not exist")
        plan = valid_plan()
        plan["visuals"][2]["start_s"] = 9.0
        self.fails(plan, text="overlap")

    def test_caption_words_come_from_prior_script_md(self):
        self.fails(valid_plan(), script="Nothing here matches any caption word at all.", text="a caption word is not in the script")

    def test_several_failures_are_listed_in_one_round(self):
        plan = valid_plan()
        plan["visuals"][2]["effect"] = "e-no-such-effect"
        plan["visuals"][0]["caption_cues"][0]["words"] = ["tomato"]
        r = self.fails(plan)
        self.assertIn("PLAN: FAIL", r.stdout)
        self.assertGreaterEqual(r.stdout.count("\n  "), 2)

    def fake_blocks(self, body):
        blocks = os.path.join(self.outside, "blocks")
        write(os.path.join(blocks, "b-broll-sync", "scripts", "validate-scene-plan.js"), body)
        return blocks

    def test_a_scene_plan_the_validator_refuses_saves_nothing(self):
        self.need_node()
        r = self.check("--blocks-dir", self.fake_blocks(FAKE_VALIDATOR))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("SCENE PLAN: FAIL", r.stdout)
        self.assertEqual(self.saved(), [])                         # the staged files stay in work/, the saves are not touched
        self.assertTrue(os.path.exists(self.p("work", "stage_scene_plan.json")))

    def test_a_validator_that_times_out_gives_one_plain_line(self):
        import subprocess
        from unittest import mock
        blocks = self.fake_blocks("setTimeout(() => {}, 1000000);\n")
        with mock.patch("check_plan.shutil.which", return_value="/usr/bin/node"), \
                mock.patch("check_plan.subprocess.run", side_effect=subprocess.TimeoutExpired("node", 120)):
            with self.assertRaises(Stop) as cm:
                check_plan.validate_scene_plan(self.work, blocks, "x.json", 30.0, "y.json")
        self.assertIn("timed out", cm.exception.msg)
        self.assertEqual(cm.exception.code, 1)
        self.assertNotIn("\n", cm.exception.msg)

    def test_a_short_graphic_scene_is_merged_into_the_one_before(self):
        plan = valid_plan()
        plan["visuals"][2].update(end_s=10.5)
        plan["visuals"].insert(3, visual(9, "item_1", 10.5, 15.0, shot_type="media_only"))
        plan["visuals"][2]["id"], plan["visuals"][3]["id"] = "V03", "V04"
        for i, v in enumerate(plan["visuals"], 1):
            v["id"] = "V%02d" % i
        plan["visuals"][2].update(start_s=10.0, end_s=10.5)
        scenes = check_plan.scenes_of(plan)
        self.assertEqual(len(scenes), len(plan["visuals"]) - 1)
        starts = [s["start"] for s in scenes]
        ends = [s["end"] for s in scenes]
        self.assertEqual(starts[1:], ends[:-1])                       # still gapless
        self.assertTrue(all(s["kind"] != "graphic" or s["end"] - s["start"] >= 1.0 for s in scenes))

    def test_headline_falls_back_to_the_label_then_the_beat(self):
        v = visual(1, "item_2", 0, 5, label={"ordinal": "Two", "name_words": 2})
        self.assertEqual(check_plan.headline(v), "ITEM TWO")
        self.assertEqual(check_plan.headline(visual(1, "close", 0, 5)), "CLOSE")
        self.assertEqual(check_plan.headline(visual(1, "hook", 0, 5)), "HOOK")
        long_cues = [{"t": 0.5 + i * 0.1, "words": ["abcdefghijkl"] * 3, "pill": None} for i in range(4)]
        text = re.sub(r"<[^>]+>", "", check_plan.headline(visual(1, "hook", 0, 5, caption_cues=long_cues)))
        self.assertLessEqual(len(text), 90)


class Cleanup(WorkDir):
    def setUp(self):
        super().setUp()
        self.put_json("ref/words.json", timed(REF_TEXT))
        write(self.p("ref", "words.meta.json"), json.dumps({"text": REF_TEXT, "input": "ref/audio.wav"}))
        write(self.p("ref", "audio.wav"), "RIFFfake-audio")
        write(self.p("work", "frames", "S01_mid.jpg"), b"\xff\xd8\xff\xe0frame".decode("latin-1"))
        write(self.p("work", "storyboard.jpg"), b"\xff\xd8\xff\xe0board".decode("latin-1"))
        self.put_json("work/looks.json", {"looks_version": 1})
        self.put_json("saves/breakdown.json", valid_breakdown())
        self.put_json("saves/remake_plan.json", valid_plan())
        write(self.p("saves", "script.md"), SCRIPT)

    def test_everything_made_from_the_reference_is_removed_and_the_check_passes(self):
        r = self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CLEANUP: PASS (6 items removed)", r.stdout)
        for gone in ("ref", "work/frames", "work/storyboard.jpg", "work/looks.json"):
            self.assertFalse(os.path.exists(self.p(gone)), gone)
        self.assertEqual(json.loads(read(self.p("saves", "cleanup.json"))), {"check": "cleanup", "verdict": "PASS", "items_removed": 6})
        r = self.run_script("cleanup_reference.py", "--check-only")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("nothing left of the reference", r.stdout)
        self.assertTrue(os.path.exists(self.p("saves", "script.md")))          # our own files stay
        self.assertTrue(os.path.exists(self.p("saves", "breakdown.json")))

    def test_check_only_fails_while_frames_or_ref_are_still_there(self):
        r = self.run_script("cleanup_reference.py", "--check-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("still there: ref/words.json", r.stdout)
        self.assertIn("still there: work/frames/S01_mid.jpg", r.stdout)
        self.assertIn("still there: work/storyboard.jpg", r.stdout)
        self.assertIn("still there: work/looks.json", r.stdout)
        self.assertTrue(os.path.exists(self.p("ref", "words.json")))           # check-only deletes nothing

    def test_a_leaked_six_word_run_in_saves_fails_but_the_reference_is_still_deleted(self):
        write(self.p("saves", "plan.md"), "Say: every kink in the line steals half the flow, then more.")
        r = self.run_script("cleanup_reference.py")
        self.assertEqual(r.returncode, 1)
        self.assertIn("a run of reference words is in saves/plan.md", r.stdout)
        self.assertNotIn("kink", r.stdout)
        self.assertFalse(os.path.exists(self.p("ref")))
        self.assertFalse(os.path.exists(self.p("work", "frames")))

    def test_five_words_are_not_a_leak(self):
        write(self.p("work", "notes.txt"), "every kink in the line then stops")
        self.assertEqual(self.run_script("cleanup_reference.py").returncode, 0)

    def test_a_dirty_breakdown_or_plan_fails(self):
        bd = valid_breakdown()
        bd["shots"][0]["caption"] = "Did you know your garden hose is lying"
        self.put_json("saves/breakdown.json", bd)
        r = self.run_script("cleanup_reference.py")
        self.assertEqual(r.returncode, 1)
        self.assertIn("unexpected key", r.stdout)
        self.assertIn("a run of reference words is in saves/breakdown.json", r.stdout)
        self.put_json("saves/breakdown.json", valid_breakdown())
        plan = valid_plan()
        plan["visuals"][0]["notes"] = "x"
        self.put_json("saves/remake_plan.json", plan)
        r = self.run_script("cleanup_reference.py", "--check-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("notes", r.stdout)

    def test_every_image_under_work_is_deleted_not_only_the_known_names(self):
        write(self.p("work", "contact_sheet.jpg"), b"\xff\xd8\xff\xe0sheet".decode("latin-1"))
        write(self.p("work", "crops", "crop1.PNG"), b"\x89PNGcrop".decode("latin-1"))
        write(self.p("work", "crops", "deep", "x.webp"), "RIFF1234WEBPdata")
        write(self.p("work", "a.jpeg"), b"\xff\xd8\xff\xe0".decode("latin-1"))
        write(self.p("work", "notes.txt"), "kept: a plain text note")
        r = self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for gone in ("contact_sheet.jpg", "crops/crop1.PNG", "crops/deep/x.webp", "a.jpeg"):
            self.assertFalse(os.path.exists(self.p("work", gone)), gone)
        self.assertTrue(os.path.exists(self.p("work", "notes.txt")))
        self.assertEqual(json.loads(read(self.p("saves", "cleanup.json")))["items_removed"], 10)
        # and the check-only run refuses an image that appears later
        write(self.p("work", "late.png"), b"\x89PNGlate".decode("latin-1"))
        r = self.run_script("cleanup_reference.py", "--check-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("still there: work/late.png", r.stdout)

    def leak(self):
        write(self.p("saves", "plan.md"), "Say: every kink in the line steals half the flow, then more.")

    def test_a_failed_scan_writes_a_fail_receipt_and_a_mark(self):
        self.leak()
        r = self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json")
        self.assertEqual(r.returncode, 1)
        receipt = json.loads(read(self.p("saves", "cleanup.json")))
        self.assertEqual((receipt["check"], receipt["verdict"]), ("cleanup", "FAIL"))
        self.assertEqual(json.loads(read(self.p("work", "cleanup_failed.json")))["verdict"], "FAIL")
        self.assertNotIn("kink", read(self.p("saves", "cleanup.json")) + read(self.p("work", "cleanup_failed.json")))

    def test_a_later_run_cannot_turn_a_fail_into_a_pass_once_the_reference_is_gone(self):
        self.leak()
        self.assertEqual(self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json").returncode, 1)
        os.remove(self.p("saves", "plan.md"))                        # the leak is fixed, but the scan can no longer run
        os.makedirs(self.p("ref"))                                   # an empty ref folder (a step's own mkdir) does not bring the scan back
        for args in (("--receipt", "saves/cleanup.json"), (), ("--check-only",)):
            r = self.run_script("cleanup_reference.py", *args)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("an earlier clean-up in this folder failed", r.stdout)
            self.assertNotIn("PASS", r.stdout)
        self.assertEqual(json.loads(read(self.p("saves", "cleanup.json")))["verdict"], "FAIL")
        # taking the receipt away does not help: the mark in work/ is still there
        os.remove(self.p("saves", "cleanup.json"))
        r = self.run_script("cleanup_reference.py", "--check-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("an earlier clean-up", r.stdout)

    def test_a_fail_can_be_followed_by_a_pass_only_when_the_reference_is_there_and_the_scan_finds_nothing(self):
        self.leak()
        self.assertEqual(self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json").returncode, 1)
        # the reference comes back (the person starts again with it) and the leak is fixed: the scan runs again
        self.put_json("ref/words.json", timed(REF_TEXT))
        os.remove(self.p("saves", "plan.md"))
        r = self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(read(self.p("saves", "cleanup.json")))["verdict"], "PASS")
        self.assertFalse(os.path.exists(self.p("work", "cleanup_failed.json")))
        self.assertEqual(self.run_script("cleanup_reference.py", "--check-only").returncode, 0)
        # and with the leak still there, the reference being back does not give a pass
        self.leak()
        self.put_json("ref/words.json", timed(REF_TEXT))
        self.assertEqual(self.run_script("cleanup_reference.py", "--receipt", "saves/cleanup.json").returncode, 1)

    def test_the_persons_inputs_folder_is_never_touched(self):
        write(self.p("inputs", "reference_reel", "notes.txt"), REF_TEXT)
        r = self.run_script("cleanup_reference.py")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.exists(self.p("inputs", "reference_reel", "notes.txt")))

    def test_dot_the_work_folder_and_other_names_are_refused(self):
        for bad in (".", "work", "saves", "../outside"):
            r = self.run_script("cleanup_reference.py", "--ref-dir", bad)
            self.assertEqual(r.returncode, 2, bad)
        self.assertTrue(os.path.exists(self.p("saves", "script.md")))
        self.assertTrue(os.path.exists(self.p("ref", "words.json")))

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_links_are_not_followed(self):
        secret = os.path.join(self.outside, "keep.txt")
        write(secret, "keep me")
        os.symlink(secret, self.p("ref", "link.txt"))
        r = self.run_script("cleanup_reference.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(read(secret), "keep me")
        # the frames folder is a link: refused before anything is deleted
        os.makedirs(self.p("ref"))
        write(self.p("ref", "x.txt"), "x")
        import shutil
        shutil.rmtree(self.p("work", "frames")) if os.path.exists(self.p("work", "frames")) else None
        os.symlink(self.outside, self.p("work", "frames"))
        r = self.run_script("cleanup_reference.py")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(os.path.exists(self.p("ref", "x.txt")))
        self.assertEqual(read(secret), "keep me")


class CapturePages(WorkDir):
    """capture_pages.py runs the block by path. These tests use a stand-in block: no browser, no network."""

    FAKE = (
        "import json, os, sys\n"
        "a = sys.argv[1:]\n"
        "pages = json.load(open(a[a.index('--pages') + 1]))\n"
        "out = a[a.index('--outdir') + 1]\n"
        "import re\n"
        "bad = [p['id'] for p in pages if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,40}', p['id'])]\n"
        "if bad:\n"
        "    print('error: a page id must match [a-z0-9][a-z0-9-]{0,40}', file=sys.stderr); sys.exit(2)\n"
        "mode = os.environ.get('FAKE_MODE', 'ok')\n"
        "if mode == 'fail':\n"
        "    print('error: chrome was not found', file=sys.stderr); sys.exit(3)\n"
        "os.makedirs(out, exist_ok=True)\n"
        "keep = pages if mode == 'ok' else pages[:1]\n"
        "rows = []\n"
        "for p in keep:\n"
        "    open(os.path.join(out, p['id'] + '.png'), 'wb').write(b'PNG')\n"
        "    rows.append({'id': p['id'], 'url': p['url'], 'file': out + '/' + p['id'] + '.png', 'width': 2560, 'height': 10000,\n"
        "                 'sha256': 'ab' * 32, 'bytes': 3, 'chrome': 'Fake 1.0', 'captured_at': '2026-11-28T00:00:00Z', 'extra': 'x'})\n"
        "json.dump({'capture_version': 1, 'pages': rows}, open(os.path.join(os.path.dirname(out), 'captures.json'), 'w'))\n"
        "sys.exit(0 if mode == 'ok' else 1)\n"
    )

    def setUp(self):
        super().setUp()
        self.blocks = os.path.join(os.path.dirname(self.work), "blocks")
        write(os.path.join(self.blocks, "b-page-capture", "scripts", "capture.py"), self.FAKE)
        self.plan = valid_plan()
        self.plan["pages"] = [{"id": "V02", "url": "https://example.org/one"}, {"id": "docs", "url": "https://example.org/two"}]
        self.put_json("saves/remake_plan.json", self.plan)

    def capture(self, *extra, mode="ok", blocks=None):
        os.environ["FAKE_MODE"] = mode
        try:
            return self.run_script("capture_pages.py", "--blocks-dir", blocks or self.blocks, *extra)
        finally:
            del os.environ["FAKE_MODE"]

    def receipt(self):
        return json.loads(read(self.p("saves", "captures.json")))

    def test_no_pages_means_no_capture_and_a_none_receipt_even_without_the_block(self):
        del self.plan["pages"]
        self.put_json("saves/remake_plan.json", self.plan)
        r = self.capture(blocks=os.path.join(self.outside, "no-blocks-here"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CAPTURE: none", r.stdout)
        self.assertEqual(self.receipt()["status"], "none")
        self.assertFalse(os.path.exists(self.p("saves", "captures")))
        self.assertFalse(os.path.exists(self.p("work", "pages.json")))
        self.plan["pages"] = []
        self.put_json("saves/remake_plan.json", self.plan)
        self.assertEqual(self.capture(blocks=os.path.join(self.outside, "no-blocks-here")).returncode, 0)

    def test_every_page_captured_gives_a_done_receipt_with_numbers_and_labels_only(self):
        r = self.capture()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CAPTURE: done (2 of 2 pages)", r.stdout)
        rec = self.receipt()
        self.assertEqual((rec["status"], rec["requested"], rec["captured"], rec["warnings"]), ("done", 2, 2, []))
        self.assertEqual([e["id"] for e in rec["pages"]], ["V02", "docs"])
        self.assertTrue(all("extra" not in e and e["chrome"] == "Fake 1.0" for e in rec["pages"]))
        # the real block takes lower case ids only: it gets v02, the receipt keeps V02
        self.assertTrue(os.path.isfile(self.p("saves", "captures", "v02.png")))
        self.assertEqual(json.loads(read(self.p("work", "pages.json"))),
                         [{"id": "v02", "url": "https://example.org/one"}, {"id": "docs", "url": "https://example.org/two"}])

    def test_allow_host_is_passed_to_the_block_only_when_asked_and_only_for_loopback(self):
        fake = os.path.join(self.blocks, "b-page-capture", "scripts", "capture.py")
        write(fake, read(fake).replace("mode = os.environ", "open('args.txt', 'w').write(' '.join(a))\nmode = os.environ", 1))
        self.assertEqual(self.capture().returncode, 0)
        self.assertNotIn("--allow-host", read(self.p("args.txt")))
        self.assertEqual(self.capture("--allow-host", "127.0.0.1").returncode, 0)
        self.assertIn("--allow-host 127.0.0.1", read(self.p("args.txt")))
        for host in ("localhost", "10.0.0.1", "example.com"):
            self.assertEqual(self.capture("--allow-host", host).returncode, 2, host)

    def test_a_visual_id_is_sent_to_the_block_in_lower_case_and_two_ids_that_differ_by_case_are_refused(self):
        r = self.capture()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([e["id"] for e in self.receipt()["pages"]], ["V02", "docs"])
        self.assertTrue(self.receipt()["pages"][0]["file"].endswith("v02.png"))
        self.plan["pages"] = [{"id": "V02", "url": "https://example.org/one"}, {"id": "v02", "url": "https://example.org/two"}]
        self.put_json("saves/remake_plan.json", self.plan)
        r = self.capture()
        self.assertEqual(r.returncode, 1)
        self.assertIn("differ only in capital letters", r.stderr)

    def test_a_failed_capture_is_a_warning_and_the_step_goes_on(self):
        r = self.capture(mode="fail")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CAPTURE: failed (0 of 2 pages)", r.stdout)
        self.assertIn("warning: the capture block exited 3: error: chrome was not found", r.stdout)
        rec = self.receipt()
        self.assertEqual((rec["status"], rec["captured"], rec["capture_exit"]), ("failed", 0, 3))
        self.assertTrue(rec["warnings"])

    def test_one_page_of_two_gives_a_partial_receipt(self):
        r = self.capture(mode="partial")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.receipt()
        self.assertEqual((rec["status"], rec["captured"], rec["requested"]), ("partial", 1, 2))

    def test_a_missing_block_is_exit_3_and_a_bad_pages_list_is_exit_1(self):
        r = self.capture(blocks=os.path.join(self.outside, "no-blocks-here"))
        self.assertEqual(r.returncode, 3)
        self.assertIn("b-page-capture is missing", r.stderr)
        self.plan["pages"] = [{"id": "V02", "url": "http://example.org/"}]
        self.put_json("saves/remake_plan.json", self.plan)
        r = self.capture()
        self.assertEqual(r.returncode, 1)
        self.assertIn("https", r.stderr)

    def test_the_real_block_refuses_a_private_address_before_any_network_call(self):
        real = os.path.join(H.BLOCKS, "b-page-capture", "scripts", "capture.py")
        if not os.path.isfile(real):
            self.skipTest("b-page-capture is not in this checkout yet")
        self.plan["pages"] = [{"id": "local", "url": "https://127.0.0.1/secret"}]
        self.put_json("saves/remake_plan.json", self.plan)
        r = self.run_script("capture_pages.py", "--blocks-dir", H.BLOCKS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.receipt()
        self.assertEqual((rec["status"], rec["captured"]), ("failed", 0))
        self.assertTrue(rec["warnings"])


class Verify(WorkDir):
    """Step 4 starts in a fresh folder holding only prior/: it must need nothing left over from the steps before it."""

    def setUp(self):
        super().setUp()
        self.put_json("prior/breakdown.json", valid_breakdown())
        self.put_json("work/remake_plan.json", valid_plan())
        write(self.p("prior", "script.md"), SCRIPT)
        r = self.run_script("check_plan.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for name in ("remake_plan.json", "plan.md", "scene_plan.json"):
            os.replace(self.p("saves", name), self.p("prior", name))
        shutil.rmtree(self.p("work"))
        shutil.rmtree(self.p("saves"))
        write(self.p("prior", "breakdown_report.md"), "# Reel breakdown\n\n## 1. Card\n\nNumbers and labels only.\n")
        self.put_json("prior/captures.json", {"receipt_version": 1, "status": "none", "requested": 0, "captured": 0, "warnings": [], "pages": []})
        self.put_json("prior/overlap.json", {"check": "overlap", "limit": 6, "verdict": "PASS"})
        self.put_json("prior/cleanup.json", {"check": "cleanup", "verdict": "PASS", "items_removed": 6})
        self.pages = H.drawn_pages(self.p("prior"), valid_plan())
        r = self.run_script("check_script_shape.py", "--breakdown", "prior/breakdown.json", "--script", "prior/script.md",
                            "--receipt", "prior/shape.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def verify(self, *extra):
        return self.run_script("verify_outputs.py", *extra)

    def rows(self):
        return {c["id"]: c["status"] for c in json.loads(read(self.p("saves", "verify.json")))["checks"]}

    def test_the_window_and_the_limit_are_recorded_in_verify_json(self):
        self.assertEqual(self.verify("--out", "saves/verify.json").returncode, 0)
        v = json.loads(read(self.p("saves", "verify.json")))
        self.assertEqual((v["shape_tolerance"], v["overlap_limit"]), (0.15, 6))
        self.assertEqual((self.rows()["script_shape"], self.rows()["shape_receipt"], self.rows()["overlap_limit"]), ("PASS", "PASS", "PASS"))

    def test_an_overlap_limit_other_than_six_fails(self):
        for limit in (7, 12, 50, 5, "6", None, True):
            with self.subTest(limit=limit):
                self.put_json("prior/overlap.json", {"check": "overlap", "limit": limit, "verdict": "PASS"})
                r = self.verify("--out", "saves/verify.json")
                self.assertEqual(r.returncode, 1)
                self.assertEqual(self.rows()["overlap_limit"], "FAIL")
                self.assertIn("overlap_limit", r.stdout)

    def test_this_recipe_never_accepts_a_wider_word_window(self):
        got = json.loads(read(self.p("prior", "shape.json")))
        for tol in (0.2, 0.5, 0.9, 0.0, "0.15", None, True):
            with self.subTest(tol=tol):
                self.put_json("prior/shape.json", dict(got, tolerance=tol, presenter_clip=True))
                r = self.verify("--out", "saves/verify.json")
                self.assertEqual(r.returncode, 1)
                self.assertEqual(self.rows()["script_shape"], "FAIL")

    def test_a_shape_receipt_that_does_not_match_the_script_fails(self):
        got = json.loads(read(self.p("prior", "shape.json")))
        self.put_json("prior/shape.json", dict(got, words=got["words"] + 3))
        self.assertEqual(self.verify("--out", "saves/verify.json").returncode, 1)
        self.assertEqual(self.rows()["shape_receipt"], "FAIL")
        os.remove(self.p("prior", "shape.json"))
        self.assertEqual(self.verify("--out", "saves/verify.json").returncode, 1)

    def test_a_complete_run_passes_and_writes_verify_json(self):
        r = self.verify("--out", "saves/verify.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        v = json.loads(read(self.p("saves", "verify.json")))
        self.assertEqual(v["verdict"], "PASS")
        self.assertIn("breakdown_schema", [c["id"] for c in v["checks"]])
        self.assertTrue(all(c["status"] == "PASS" for c in v["checks"]))
        self.assertEqual(v["scene_plan_validator"], "ok" if H.NODE else "skipped")
        if H.NODE:
            self.assertIn("scene_plan_validator", [c["id"] for c in v["checks"]])        # a check, not a note

    def test_the_pages_must_be_the_pictures_step_three_drew(self):
        self.assertEqual(self.verify().returncode, 0)
        self.assertEqual(self.rows()["pages_drawn"], "PASS")
        cases = {
            "another picture": lambda: write(self.p("prior", "page_2.png"), H.png(shade=99), "wb"),
            "a picture of another size": lambda: write(self.p("prior", "page_2.png"), H.png(540, 960), "wb"),
            "not a picture": lambda: write(self.p("prior", "page_2.png"), "x"),
            "a page is gone": lambda: os.remove(self.p("prior", "page_2.png")),
        }
        for what, change in cases.items():
            with self.subTest(what=what):
                H.drawn_pages(self.p("prior"), valid_plan())
                change()
                self.assertEqual(self.verify().returncode, 1)
                self.assertEqual(self.rows()["pages_drawn"], "FAIL")

    def test_pages_of_an_older_plan_or_script_are_refused(self):
        newer = valid_plan()
        newer["visuals"][2]["effect"] = "e-countdown-behind"
        for name, text in (("remake_plan.json", json.dumps(newer)), ("script.md", SCRIPT.replace("look pro", "look good"))):
            with self.subTest(name=name):
                older = read(self.p("prior", name))
                write(self.p("prior", name), text)
                r = self.verify()
                self.assertEqual(r.returncode, 1)
                self.assertEqual([k for k, v in self.rows().items() if v == "FAIL"], ["pages_drawn"])
                self.assertIn("the pages show an older plan or script: run step 3 again", r.stdout)
                write(self.p("prior", name), older)
        write(self.p("prior", "remake_plan.json"), json.dumps(json.loads(read(self.p("prior", "remake_plan.json"))), indent=7))
        write(self.p("prior", "script.md"), SCRIPT.replace("\n", "\r\n").encode(), "wb")        # the same plan and words, written another way
        self.assertEqual(self.verify().returncode, 0)

        def other_way(value):
            """Keys in another order, and 5 for 5.0, as a JavaScript tool writes them."""
            if isinstance(value, dict):
                return {k: other_way(value[k]) for k in reversed(list(value))}
            if isinstance(value, list):
                return [other_way(v) for v in value]
            return int(value) if isinstance(value, float) and value.is_integer() else value
        self.put_json("prior/remake_plan.json", other_way(valid_plan()))
        write(self.p("prior", "script.md"), "\ufeff" + SCRIPT + "\n")
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_readable_plan_from_another_run_is_refused(self):
        md = read(self.p("prior", "plan.md"))
        write(self.p("prior", "plan.md"), md.replace("## Shoot list", "- V99: old\n\n## Shoot list"))
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("plan.md is not the readable copy of remake_plan.json", r.stdout)
        write(self.p("prior", "plan.md"), md.replace("\n", "\r\n").encode(), "wb")
        self.assertEqual(self.verify().returncode, 0)

    def test_the_hash_covers_everything_the_pages_show(self):
        plan = dict(valid_plan(), pages=[])
        before = draw_plan.drawn_from(plan, SCRIPT)
        for change in ({"pages": [{"id": "V02", "url": "https://example.org/one"}]}, {"presenter": "no"}, {"duration_s": 30.01}, {"visuals": plan["visuals"][:-1]}):
            self.assertNotEqual(draw_plan.drawn_from(dict(plan, **change), SCRIPT), before, change)

    def test_a_page_that_the_list_does_not_name_is_an_older_one(self):
        for name in ("page_3.png", "page_12.png"):
            with self.subTest(name=name):
                write(self.p("prior", name), H.png(shade=77), "wb")
                r = self.verify()
                self.assertEqual(r.returncode, 1)
                self.assertEqual([k for k, v in self.rows().items() if v == "FAIL"], ["pages_drawn"])
                self.assertIn("prior/%s is not in pages.json (it lists 2 pages): it is from an older plan, so take it out of prior/" % name, r.stdout)
                os.remove(self.p("prior", name))
        self.assertEqual(self.verify().returncode, 0)

    def test_the_pages_must_show_every_beat_and_every_visual_once_and_in_order(self):
        def change(what):
            doc = deep(self.pages)
            last = doc["pages"][1]
            if what == "a visual is missing":
                last["visuals"].pop()
            elif what == "a visual is shown twice":
                last["visuals"].append(last["visuals"][-1])
            elif what == "another order":
                last["visuals"].reverse()
            elif what == "a beat is missing":
                last["beats"].remove("close")
            elif what == "one page only":
                doc.update(count=1, pages=[last])
            elif what == "a wrong count":
                doc["count"] = 5
            elif what == "a path in the file name":
                last["file"] = "../prior/page_2.png"
            elif what == "rows that are not rows":
                doc["pages"] = [1, None]
            elif what == "visuals that are not a list":
                last["visuals"] = 7
            return doc
        for what in ("a visual is missing", "a visual is shown twice", "another order", "a beat is missing", "one page only", "a wrong count",
                     "a path in the file name", "rows that are not rows", "visuals that are not a list"):
            with self.subTest(what=what):
                self.put_json("prior/pages.json", change(what))
                self.assertEqual(self.verify().returncode, 1)
                self.assertEqual(self.rows()["pages_drawn"], "FAIL")

    def test_a_failed_capture_is_a_warning_and_a_broken_receipt_is_a_fail(self):
        self.put_json("prior/captures.json", {"receipt_version": 1, "status": "failed", "requested": 2, "captured": 0,
                                              "warnings": ["the capture block exited 3"], "pages": []})
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning: 2 of 2 pages were not captured", r.stdout)
        self.put_json("prior/captures.json", {"status": "great"})
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("captures_receipt", r.stdout)

    def test_a_missing_save_fails(self):
        os.remove(self.p("prior", "plan.md"))
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("save_plan.md: missing or empty", r.stdout)
        self.assertEqual(json.loads(read(self.p("saves", "verify.json")))["verdict"], "FAIL")

    def test_reference_files_left_behind_fail(self):
        write(self.p("ref", "words.json"), "[]")
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("reference_gone", r.stdout)
        os.remove(self.p("ref", "words.json"))
        write(self.p("work", "sheet.jpg"), "x")
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("reference_gone", r.stdout)

    def test_a_failed_receipt_and_a_changed_plan_fail(self):
        self.put_json("prior/overlap.json", {"verdict": "FAIL"})
        self.put_json("prior/cleanup.json", {"verdict": "FAIL"})
        plan = valid_plan()
        plan["visuals"][2]["effect"] = "e-no-such-effect"
        self.put_json("prior/remake_plan.json", plan)
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("overlap_receipt", r.stdout)
        self.assertIn("cleanup_receipt", r.stdout)
        self.assertIn("plan_schema", r.stdout)

    def test_a_scene_plan_the_validator_refuses_fails(self):
        self.need_node()
        scene = json.loads(read(self.p("prior", "scene_plan.json")))
        scene["scenes"][1]["headline"] = "<b>x</b>"
        self.put_json("prior/scene_plan.json", scene)
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("scene_plan_validator", r.stdout)
        v = json.loads(read(self.p("saves", "verify.json")))
        self.assertEqual(v["verdict"], "FAIL")
        self.assertIn(["scene_plan_validator", "FAIL"], [[c["id"], c["status"]] for c in v["checks"]])

    def test_a_validator_fail_is_a_fail_even_when_everything_else_passes(self):
        self.need_node()
        blocks = os.path.join(self.outside, "blocks")
        write(os.path.join(blocks, "b-broll-sync", "scripts", "validate-scene-plan.js"), FAKE_VALIDATOR)
        r = self.verify("--blocks-dir", blocks)
        self.assertEqual(r.returncode, 1)
        self.assertIn("VERIFY: FAIL", r.stdout)
        self.assertIn("scene plan validator: invalid", r.stdout)

    def test_without_node_the_skip_is_printed_and_recorded_never_silent(self):
        env_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.path.dirname(sys.executable)
        try:
            if shutil.which("node"):
                self.skipTest("node lives next to python here")
            r = self.verify()
        finally:
            os.environ["PATH"] = env_path
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("node is not installed", r.stdout)
        self.assertIn("scene plan validator: skipped", r.stdout)
        self.assertEqual(json.loads(read(self.p("saves", "verify.json")))["scene_plan_validator"], "skipped")


class PathSafety(WorkDir):
    """Every script writes only inside the work folder: outside paths and planted links are refused."""

    def setUp(self):
        super().setUp()
        self.need_ffmpeg()
        make_cut_video(self.p("inputs", "reference_reel", "ref.mp4"), shots=(6, 6))
        write(self.p("ref", "words.json"), json.dumps(timed(REF_TEXT, gap=0.3, pause=0.4)))
        self.put_json("prior/breakdown.json", valid_breakdown())
        self.put_json("work/remake_plan.json", valid_plan())
        self.put_json("prior/remake_plan.json", valid_plan())
        write(self.p("work", "script.txt"), SCRIPT)
        write(self.p("prior", "script.md"), SCRIPT)

    def cases(self, out):
        return {
            "check_overlap.py": ["--script", "work/script.txt", "--reference", "ref/words.json", "--out", out],
            "check_plan.py plan": ["--plan-out", out],
            "check_plan.py md": ["--md-out", out],
            "check_plan.py scene": ["--scene-out", out],
            "check_plan.py stage": ["--stage-dir", out],
            "capture_pages.py receipt": ["--receipt", out],
            "capture_pages.py outdir": ["--outdir", out],
            "capture_pages.py stage": ["--stage", out],
            "draw_plan.py saves": ["--saves", out],
            "draw_plan.py work": ["--work", out],
            "verify_outputs.py": ["--out", out],
            "prepare_reference.py": ["--input-dir", "inputs/reference_reel", "--outdir", out],
            "cleanup_reference.py": ["--ref-dir", out],
        }

    def assert_refused(self, name, args, what):
        before = sorted(os.listdir(self.outside))
        r = self.run_script(name.split()[0], *args)
        self.assertEqual(r.returncode, 2, "%s (%s): %s" % (name, what, r.stdout + r.stderr))
        self.assertEqual(sorted(os.listdir(self.outside)), before, "%s wrote outside (%s)" % (name, what))

    def test_a_path_outside_the_work_folder_is_refused(self):
        for name, args in self.cases("../outside/out.dat").items():
            self.assert_refused(name, args, "relative outside")
        for name, args in self.cases(os.path.join(self.outside, "out.dat")).items():
            self.assert_refused(name, args, "absolute outside")
        self.assertFalse(os.path.exists(os.path.join(self.outside, "out.dat")))

    def test_dot_dot_inside_a_path_is_refused(self):
        for name, args in self.cases("saves/../saves/out.dat").items():
            self.assert_refused(name, args, "dot dot")

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_a_planted_link_is_refused(self):
        target = os.path.join(self.outside, "victim.txt")
        write(target, "original")
        os.symlink(target, self.p("planted.out"))
        os.symlink(self.outside, self.p("linkdir"))
        for name, args in self.cases("planted.out").items():
            self.assert_refused(name, args, "link as target")
            self.assertEqual(read(target), "original", name)
        for name, args in self.cases("linkdir/out.dat").items():
            self.assert_refused(name, args, "link as folder")
        self.assertEqual(sorted(os.listdir(self.outside)), ["victim.txt"])

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_a_linked_input_is_refused(self):
        secret = os.path.join(self.outside, "words.json")
        write(secret, json.dumps(timed(REF_TEXT)))
        os.symlink(secret, self.p("linked-words.json"))
        r = self.run_script("check_overlap.py", "--script", "work/script.txt", "--reference", "linked-words.json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("link is refused", r.stderr)
        os.symlink(self.outside, self.p("linked-saves"))
        r = self.run_script("check_plan.py", "--breakdown", "linked-saves/breakdown.json")
        self.assertEqual(r.returncode, 2)

    def test_a_bad_reference_folder_never_gives_a_traceback(self):
        r = self.run_script("prepare_reference.py", "--input-dir", "nowhere", "--outdir", "ref")
        self.assertEqual(r.returncode, 2)


class Prepare(WorkDir):
    def setUp(self):
        super().setUp()
        self.need_ffmpeg()

    def test_extracts_audio_and_enforces_ten_to_one_twenty_seconds(self):
        make_cut_video(self.p("inputs", "reference_reel", "ref.mp4"), shots=(5, 5))
        r = self.run_script("prepare_reference.py", "--input-dir", "inputs/reference_reel", "--outdir", "ref")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.getsize(self.p("ref", "audio.wav")) > 1000)
        os.remove(self.p("inputs", "reference_reel", "ref.mp4"))
        make_cut_video(self.p("inputs", "reference_reel", "short.mp4"), shots=(3, 3))
        r = self.run_script("prepare_reference.py", "--input-dir", "inputs/reference_reel", "--outdir", "ref2")
        self.assertEqual(r.returncode, 1)
        self.assertIn("from 10 to 120 s", r.stderr)
        os.remove(self.p("inputs", "reference_reel", "short.mp4"))
        make_cut_video(self.p("inputs", "reference_reel", "silent.mp4"), shots=(6, 6), audio=False)
        r = self.run_script("prepare_reference.py", "--input-dir", "inputs/reference_reel", "--outdir", "ref3")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no sound track", r.stderr)


class Hygiene(unittest.TestCase):
    def scripts(self):
        return [n for n in sorted(os.listdir(H.SCRIPTS)) if n.endswith(".py")]

    def test_every_ffmpeg_call_uses_an_argument_list_and_the_file_protocol_only(self):
        for name in self.scripts():
            text = read(os.path.join(H.SCRIPTS, name))
            self.assertNotIn("shell=True", text, name)
            self.assertNotIn("os.system", text, name)
            self.assertNotIn("eval(", text, name)
            if '"ffmpeg"' in text or '"ffprobe"' in text:
                self.assertIn('"-protocol_whitelist", "file"', text, name)
                self.assertEqual(text.count('"-i"'), text.count('"-protocol_whitelist", "file"'), name)

    def test_scripts_import_no_network_module_and_read_no_environment(self):
        for name in self.scripts():
            text = read(os.path.join(H.SCRIPTS, name))
            for mod in ("socket", "urllib", "http.client", "requests", "ftplib", "smtplib", "ssl"):
                self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+%s\b" % re.escape(mod), "%s imports %s" % (name, mod))
            self.assertNotIn("os.environ", text, name)
            self.assertNotIn("getenv", text, name)
            if "http.server" in text:                                  # draw_plan.py shows its own pages to the browser, on this computer only
                self.assertEqual((name, re.findall(r"HTTPServer\(\((.*?),", text)), ("draw_plan.py", ['"127.0.0.1"']))

    def test_scripts_are_short_and_self_contained(self):
        for name in self.scripts():
            text = read(os.path.join(H.SCRIPTS, name))
            self.assertLess(len(text.splitlines()), 350, name)
            self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+(rs_common|format_schema|measure_format|r_inspired)", name)   # no import from another recipe
            self.assertNotIn("../../blocks", text, name)

    def test_the_common_file_is_a_copy_of_the_other_recipes(self):
        mine = read(os.path.join(H.SCRIPTS, "rp_common.py"))
        theirs_path = os.path.join(H.REPO, "recipes", "r-inspired-reel", "scripts", "rs_common.py")
        if not os.path.exists(theirs_path):
            self.skipTest("r-inspired-reel is not in this checkout")
        theirs = read(theirs_path)
        self.assertEqual(mine.split('"""', 2)[2], theirs.split('"""', 2)[2], "rp_common.py drifted from rs_common.py")

    def test_no_private_path_or_key_in_the_recipe_folder(self):
        for d, _dirs, files in os.walk(H.RECIPE):
            if "__pycache__" in d:
                continue
            for f in files:
                path = os.path.join(d, f)
                if f.endswith((".jpg", ".png", ".pyc")):
                    continue
                text = read(path)
                self.assertNotRegex(text, "/Us" + "ers/|/priv" + "ate/tmp|/ho" + "me/[a-z]", path)
                self.assertNotRegex(text, r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9]{16,}", path)

    def test_manifest_matches_the_step_files_and_saves(self):
        m = json.loads(read(os.path.join(H.RECIPE, "manifest.json")))
        self.assertEqual((m["recipe"], m["recipeVersion"], m["manifestFormat"]), ("r-reel-remake-plan", "2026.12.3", 1))
        self.assertEqual(m["deliverable"], {"kind": "image", "aspect": "9:16", "width": 1080, "height": 1920})      # the pages of the plan
        self.assertEqual([s["id"] for s in m["steps"]], ["breakdown_and_script", "plan_our_version", "draw_plan", "final_checks"])
        self.assertEqual(sum(s["weight"] for s in m["steps"]), 100)
        pages = {"page_%d" % n for n in range(1, draw_plan.MAX_PAGES + 1)}
        for s in m["steps"]:
            self.assertTrue(os.path.isfile(os.path.join(H.RECIPE, s["instructions"])), s["instructions"])
        by_step = {s["id"]: {sv["id"] for sv in s["saves"]} for s in m["steps"]}
        self.assertEqual(by_step, {"breakdown_and_script": {"breakdown", "breakdown_report", "script", "overlap", "shape", "cleanup"},
                                   "plan_our_version": {"remake_plan", "plan", "scene_plan", "captures"},
                                   "draw_plan": pages | {"pages"}, "final_checks": {"verify"}})
        for i in m["inputs"]:
            self.assertEqual(i["neededAt"], "start", i["id"])
        self.assertEqual(m["steps"][0]["canAsk"], ["reference_reel", "topic"])
        self.assertEqual([sv["id"] for s in m["steps"] for sv in s["saves"] if sv["kind"] == "image"], ["page_%d" % n for n in range(1, 13)])
        self.assertEqual(m["providers"] if "providers" in m else m["needs"]["providers"], [])
        self.assertEqual(m["needs"]["os"], ["macos"])

    def test_both_pages_say_near_the_top_that_a_plan_is_not_a_post(self):
        for name in ("README.md", "SKILL.md"):
            page = read(os.path.join(H.RECIPE, name))
            top = page.split("\n## ", 1)[0]
            with self.subTest(page=name):
                self.assertIn("This recipe makes a plan you can look at, as pictures. CFW saves it like any other picture recipe, with `postKind` "
                              "`carousel`, because there are always two or more pages.", top)
                self.assertIn("**A plan is never a post:** always order it as a test order (`place_render_order` with `testMode: true`), because CFW "
                              "never publishes the result of a test order.", top)
                self.assertIn("Never put this recipe in an automation: an automation places ordinary orders", top)
                self.assertIn("`r-reel-remake`", top)
                self.assertNotIn("cannot save", page)
        self.assertIn("a plan and not a post", read(os.path.join(H.STEPS, "04-final-checks.md")))
        self.assertTrue(os.path.isfile(os.path.join(H.REPO, "recipes", "r-reel-remake", "SKILL.md")))   # where both pages send a bot

    def test_the_steps_follow_the_per_step_folder_contract(self):
        names = ("01-breakdown-and-script.md", "02-plan-our-version.md", "03-draw-the-plan.md", "04-final-checks.md")
        texts = [read(os.path.join(H.STEPS, n)) for n in names]
        bash = ["\n".join(re.findall(r"```bash\n(.*?)\n```", x, re.S)) for x in texts]
        for b in bash[1:]:
            self.assertNotIn("ref/", b)                               # steps 2 to 4 never touch the reference
            self.assertNotIn("measure_shots", b)
            self.assertIn("prior/", b)
            self.assertNotIn("cleanup_reference.py", b)
            self.assertNotIn("check_overlap.py", b)
        self.assertIn("prior/breakdown.json", bash[1])
        self.assertIn("prior/script.md", bash[1])
        self.assertNotIn("prior/", bash[0])                           # step 1 has nothing before it
        self.assertIn("cleanup_reference.py", bash[0])
        self.assertIn("check_overlap.py", bash[0])
        shared = read(os.path.join(H.STEPS, "_shared.md"))
        self.assertIn("fresh **step work folder**", shared)
        self.assertNotIn("one work folder", shared.replace("in one work folder from start", ""))
        readme = read(os.path.join(H.RECIPE, "README.md"))
        self.assertNotRegex(readme, r"All (three|four) steps run in one work folder")
        self.assertIn("prior/", readme)

    def test_the_step_text_gets_the_proof_run_details_right(self):
        one = read(os.path.join(H.STEPS, "01-breakdown-and-script.md"))
        two = read(os.path.join(H.STEPS, "02-plan-our-version.md"))
        self.assertIn('"$WHISPER_MODEL_DIR/ggml-base.en.bin"', one)
        self.assertIn("**path**", one)
        self.assertIn("SKILL.md", two)
        self.assertIn("PREVIEW.md", two)
        self.assertIn("effect.yaml", two)
        self.assertNotIn("effect's own README", two)
        self.assertIn("With `presenter` `no`, use neither `split_presenter_media` nor `fullframe_presenter`: put a card, a drawing or a screen in their place.", two)
        self.assertIn("N is `count` in `prior/pages.json`", read(os.path.join(H.STEPS, "04-final-checks.md")))
        for word in ("missed_cut", "split_at_s", "Word budget", "clipped at 1.0", "browser_page", "keyword_caption",
                     "screen_recording", "title_card_over_media", "every image file anywhere under `work/`"):
            self.assertIn(word, one, word)

    def test_the_skill_names_the_blocks_it_uses_and_they_exist(self):
        skill = read(os.path.join(H.RECIPE, "SKILL.md"))
        self.assertRegex(skill, r"(?m)^name: r-reel-remake-plan$")
        self.assertRegex(skill, r"(?m)^dependsOn: \[b-audio, b-reel-breakdown, b-page-capture, b-broll-sync, b-qa-gate\]$")
        for name in ("b-audio", "b-broll-sync", "b-reel-breakdown", "b-page-capture", "b-qa-gate"):
            self.assertTrue(os.path.isdir(os.path.join(H.BLOCKS, name)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
