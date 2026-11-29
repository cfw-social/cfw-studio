#!/usr/bin/env python3
"""Tests for the b-reel-breakdown scripts. No account, no private file, no network.

  python3 -I -m unittest discover -s blocks/b-reel-breakdown/test -v     (from the repository root)

Media is made with ffmpeg in temporary folders. A test that needs ffmpeg is skipped, by name, when it is
missing. The transcripts here are made up.
"""
import json
import os
import re
import shutil
import sys
import unittest

import brb_helpers as H
from brb_helpers import REF_TEXT, WorkDir, deep, make_cut_video, read, shot_row, timed, valid_breakdown, write

import breakdown_schema  # noqa: E402  (path set by the helpers)
import finalize_breakdown  # noqa: E402
import make_looks  # noqa: E402
import measure_shots  # noqa: E402
from brb_common import Stop  # noqa: E402


def words_file(wd, name="ref/words.json", text=REF_TEXT, **kw):
    write(wd.p(name), json.dumps(timed(text, **kw)))


def shots_doc(frames=True):
    """A hand-made shots.json: four shots of five seconds."""
    shots = []
    for i in range(1, 5):
        s = {"id": "S%02d" % i, "start_s": (i - 1) * 5.0, "end_s": i * 5.0, "len_s": 5.0, "motion_mean": 1.2,
             "motion_max": 9.0, "static": True, "speech_words": 8, "speech_share": 0.8}
        if frames:
            s["frames"] = {k: "work/frames/S%02d_%s.jpg" % (i, k) for k in ("first", "mid", "last")}
        shots.append(s)
    return {"shots_version": 1, "duration_s": 20.0, "width": 1080, "height": 1920, "fps": 30.0, "scene_threshold": 0.3,
            "soft_threshold": 0.18, "cut_count": 3, "cuts_per_10s": 1.5, "mean_shot_s": 5.0, "word_count": 43, "wpm": 90.0,
            "speech_span_share": 0.93, "shots": shots}


def answers_doc():
    types = ["split_presenter_media", "media_only", "media_only", "fullframe_presenter"]
    jobs = ["grab_attention", "add_information", "show_evidence", "call_to_action"]
    out = {}
    for i in range(4):
        row = shot_row(i + 1, types[i], jobs[i])
        out[row["id"]] = {k: row[k] for k in breakdown_schema.ANSWER_KEYS}
    return out


def pattern_doc():
    return {"beat_table": [
        {"beat": "hook", "shots": ["S01"], "job": "grab_attention"},
        {"beat": "item_1", "shots": ["S02", "S03"], "job": "add_information"},
        {"beat": "close", "shots": ["S04"], "job": "call_to_action"}],
        "item_pattern": ["media_only"], "fullframe_moments": ["S04"], "works_because": ["list_promise"]}


class BreakdownSchema(unittest.TestCase):
    def refused(self, obj, *named):
        with self.assertRaises(Stop) as cm:
            breakdown_schema.validate_breakdown(obj)
        self.assertEqual(cm.exception.code, 1)
        for n in named:
            self.assertIn(n, cm.exception.msg)

    def test_a_good_breakdown_passes(self):
        breakdown_schema.validate_breakdown(valid_breakdown())

    def test_layout_is_optional(self):
        bd = valid_breakdown()
        del bd["layout"]
        breakdown_schema.validate_breakdown(bd)

    def test_an_extra_key_is_refused_and_named(self):
        bd = valid_breakdown()
        bd["shots"][2]["transcript_line"] = "something"
        self.refused(bd, "unexpected key", "transcript_line")
        bd = valid_breakdown()
        bd["notes"] = "x"
        self.refused(bd, "notes")

    def test_free_text_in_a_label_is_refused_and_the_key_is_named(self):
        bd = valid_breakdown()
        bd["shots"][1]["shot_type"] = "a long sentence about a garden hose"
        self.refused(bd, "shot_type")
        bd = valid_breakdown()
        bd["shots"][0]["on_screen_text"][0]["role"] = "the words on the card"
        self.refused(bd, "on_screen_text")
        bd = valid_breakdown()
        bd["shots"][0]["flags"] = ["a free text flag"]
        self.refused(bd, "flags")

    def test_confidence_above_point_nine_is_refused(self):
        for bad in (1.0, 0.95, 0.91, -0.1, "0.5", True):
            bd = valid_breakdown()
            bd["shots"][0]["confidence"] = bad
            self.refused(bd, "confidence")
        bd = valid_breakdown()
        bd["shots"][0]["confidence"] = 0.9
        breakdown_schema.validate_breakdown(bd)

    def test_a_bad_box_is_refused(self):
        for box in ({"x": 0.5, "y": 0.1, "w": 0.8, "h": 0.4},       # runs off the right edge
                    {"x": 0.1, "y": 0.1, "w": 0.8},                   # missing h
                    {"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.4, "text": "x"},
                    {"x": 1.5, "y": 0.1, "w": 0.1, "h": 0.4},
                    {"x": 0.123, "y": 0.1, "w": 0.1, "h": 0.4}):      # three decimals
            bd = valid_breakdown()
            bd["layout"]["presenter_card"] = box
            self.refused(bd, "layout")

    def test_a_beat_naming_an_unknown_shot_is_refused(self):
        bd = valid_breakdown()
        bd["pattern"]["beat_table"][1]["shots"] = ["S02", "S77"]
        self.refused(bd, "shots")

    def test_beats_must_tile_the_shots_in_order_and_name_the_beat(self):
        def change(f):
            bd = valid_breakdown()
            f(bd["pattern"]["beat_table"])
            return bd
        # a shot in two beats
        self.refused(change(lambda t: t[2].update(shots=["S04", "S05", "S02"])), "beat item_2", "in order")
        # a gap: S03 in no beat
        self.refused(change(lambda t: t[1].update(shots=["S02"], end_s=10.0)), "beat item_2", "in order")
        # out of order
        self.refused(change(lambda t: t[1].update(shots=["S03", "S02"])), "beat item_1", "in order")
        # the first beat does not start at the first shot
        self.refused(change(lambda t: (t[0].update(shots=["S02"], start_s=5.0, end_s=10.0))), "beat hook", "expected S01")
        # the last beat stops before the last shot
        bd = valid_breakdown()
        bd["pattern"]["beat_table"][3].update(shots=["S06"])
        del bd["pattern"]["beat_table"][2]
        self.refused(bd, "beat close", "expected S04")      # S04 and S05 are in no beat
        bd = valid_breakdown()
        del bd["pattern"]["beat_table"][3]
        self.refused(bd, "stop before the last shot")

    def test_beat_times_must_be_those_of_the_first_and_last_shot(self):
        for key, bad in (("start_s", 4.0), ("end_s", 16.0)):
            bd = valid_breakdown()
            bd["pattern"]["beat_table"][1][key] = bad
            self.refused(bd, "beat item_1", key)
        bd = valid_breakdown()
        bd["pattern"]["beat_table"][1]["start_s"] = 5.01      # within the 0.011 rounding slack
        breakdown_schema.validate_breakdown(bd)

    def test_the_new_labels_are_allowed_and_the_old_video_key_is_gone(self):
        bd = valid_breakdown()
        bd["shots"][1]["shot_type"] = "title_card_over_media"
        bd["shots"][2]["made_with"] = "screen_recording"
        bd["pattern"]["item_pattern"] = ["title_card_over_media", "media_only"]
        breakdown_schema.validate_breakdown(bd)
        bd = valid_breakdown()
        bd["video"]["speech_share"] = 0.9
        self.refused(bd, "speech_share")
        bd = valid_breakdown()
        del bd["video"]["speech_span_share"]
        self.refused(bd, "speech_span_share")

    def test_numbers_need_the_right_type_and_rounding(self):
        for key, bad in (("motion_mean", 1.2345), ("start_s", 0.123), ("speech_words", 8.5), ("static", 1)):
            bd = valid_breakdown()
            bd["shots"][1][key] = bad
            self.refused(bd, key)
        bd = valid_breakdown()
        bd["video"]["wpm"] = 90.123
        self.refused(bd, "wpm")

    def test_shots_must_be_gapless_and_counted(self):
        bd = valid_breakdown()
        bd["shots"][2]["start_s"] = 11.0
        bd["shots"][2]["len_s"] = 4.0
        self.refused(bd, "shot 3")
        bd = valid_breakdown()
        bd["video"]["shot_count"] = 5
        self.refused(bd, "shot_count")

    def test_palette_and_label_lists(self):
        bd = valid_breakdown()
        bd["layout"]["palette"] = ["red"]
        self.refused(bd, "palette")
        bd = valid_breakdown()
        bd["pattern"]["works_because"] = ["because it is good"]
        self.refused(bd, "works_because")


class Measure(WorkDir):
    def setUp(self):
        super().setUp()
        self.need_ffmpeg()
        words_file(self, gap=0.2, pause=0.2)          # about 13 s of speech, inside the 20 s clip

    def measure(self, shots=(5, 5, 5, 5), *extra):
        make_cut_video(self.p("inputs", "reference_reel", "ref.mp4"), shots=shots)
        return self.run_script("measure_shots.py", "--input-dir", "inputs/reference_reel", "--words", "ref/words.json",
                               "--outdir", "work", *extra)

    def test_four_shots_cuts_frames_storyboard_and_no_words(self):
        r = self.measure()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(read(self.p("work", "shots.json")))
        self.assertEqual(len(doc["shots"]), 4)
        self.assertEqual(doc["cut_count"], 3)
        for got, want in zip((s["start_s"] for s in doc["shots"][1:]), (5.0, 10.0, 15.0)):
            self.assertAlmostEqual(got, want, delta=0.2)
        self.assertEqual([s["id"] for s in doc["shots"]], ["S01", "S02", "S03", "S04"])
        self.assertEqual(doc["shots"][0]["start_s"], 0.0)
        self.assertEqual(doc["shots"][-1]["end_s"], doc["duration_s"])
        for a, b in zip(doc["shots"], doc["shots"][1:]):
            self.assertEqual(a["end_s"], b["start_s"])                      # no gap
        for s in doc["shots"]:
            for k in ("first", "mid", "last"):
                self.assertTrue(os.path.getsize(self.p(s["frames"][k])) > 100, s["frames"][k])
            self.assertTrue(s["static"])                                    # a colour card does not move
        self.assertTrue(os.path.getsize(self.p("work", "storyboard.jpg")) > 100)
        text = read(self.p("work", "shots.json")).lower()
        for w in ("garden", "kink", "nozzle", "hose"):                      # no word of the transcript
            self.assertNotIn(w, text)
        self.assertNotIn('"text"', text)
        self.assertEqual(sum(s["speech_words"] for s in doc["shots"]), doc["word_count"])
        self.assertIn("speech_span_share", doc)                              # the whole-reel number has its own name
        self.assertNotIn("speech_share", doc)
        self.assertTrue(all("speech_share" in s for s in doc["shots"]))     # a true share of the shot, per shot

    def test_a_flash_does_not_make_a_tiny_shot(self):
        r = self.measure(shots=(5, 0.1, 5))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(read(self.p("work", "shots.json")))
        self.assertTrue(all(s["len_s"] >= 0.25 for s in doc["shots"]), [s["len_s"] for s in doc["shots"]])
        self.assertEqual(len(doc["shots"]), 2)

    def test_looks_list_has_a_row_per_shot_with_frames_and_labels(self):
        self.assertEqual(self.measure().returncode, 0)
        r = self.run_script("make_looks.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        looks = json.loads(read(self.p("work", "looks.json")))
        self.assertEqual(len(looks["shots"]), 4)
        for row in looks["shots"]:
            self.assertEqual(len(row["frames"]), 3)
            for f in row["frames"]:
                self.assertTrue(os.path.isfile(self.p(f)))
        self.assertIn("hard_cut", looks["allowed"]["transition_in"])
        self.assertIn("Never type a word", looks["how_to_answer"])
        self.assertEqual(set(looks["answer_fields"]), set(breakdown_schema.ANSWER_KEYS))

    def test_bad_thresholds_and_two_videos(self):
        make_cut_video(self.p("inputs", "reference_reel", "a.mp4"), shots=(3, 3))
        make_cut_video(self.p("inputs", "reference_reel", "b.mp4"), shots=(3, 3))
        r = self.run_script("measure_shots.py", "--input-dir", "inputs/reference_reel", "--words", "ref/words.json", "--outdir", "work")
        self.assertEqual(r.returncode, 2)
        r = self.run_script("measure_shots.py", "--input-dir", "inputs/reference_reel", "--words", "ref/words.json",
                            "--outdir", "work", "--scene-threshold", "0.2", "--soft-threshold", "0.3")
        self.assertEqual(r.returncode, 2)

    def test_too_few_words_is_refused(self):
        write(self.p("ref", "words.json"), json.dumps(timed("just a few words")))
        r = self.measure()
        self.assertEqual(r.returncode, 1)
        self.assertIn("fewer than", r.stderr)


class CutRules(unittest.TestCase):
    """The cut rules, with no media."""

    def test_edges_spacing_and_soft_cuts(self):
        got = measure_shots.choose_cuts([0.1, 5.0, 5.1, 9.9], [5.3, 7.0, 9.95], 10.0)
        self.assertEqual(got, [5.0, 7.0])         # 0.1 and 9.9 are in the edges, 5.1 is too close, 5.3 is a soft cut near a hard one
        self.assertEqual(measure_shots.choose_cuts([], [], 10.0), [])
        self.assertEqual(measure_shots.choose_cuts([9.8], [], 10.0), [])

    def test_the_first_shot_is_held_to_the_minimum_length_too(self):
        self.assertEqual(measure_shots.choose_cuts([0.22, 5.0], [], 10.0), [5.0])      # a first shot of 0.22 s is refused
        self.assertEqual(measure_shots.choose_cuts([0.25, 5.0], [], 10.0), [0.25, 5.0])
        self.assertEqual(measure_shots.choose_cuts([0.21, 0.4], [], 10.0), [0.4])

    def test_frames_are_taken_inside_the_picture_track_and_the_last_one_before_the_end(self):
        first, mid, last = measure_shots.frame_times(0.0, 5.0, 10.0)
        self.assertAlmostEqual(first, 0.05)
        self.assertAlmostEqual(mid, 2.5)
        self.assertAlmostEqual(last, 4.85)                                  # end minus 0.15 s, not 0.05 s
        # the picture track is shorter than the shot's end: all three stay inside it
        for t in measure_shots.frame_times(10.0, 12.0, 10.5):
            self.assertLessEqual(t, 10.45 + 1e-9)
        for t in measure_shots.frame_times(10.0, 12.0, 10.0):
            self.assertLessEqual(t, 9.95 + 1e-9)
            self.assertGreaterEqual(t, 0.0)
        a, b, c = measure_shots.frame_times(3.0, 3.25, 10.0)               # a very short shot
        self.assertLessEqual(a, c)
        self.assertLess(c, 3.25)

    def test_motion_is_bucketed_with_the_raw_cut_time(self):
        # the cut is at 4.996 s; the sample taken at the cut frame must not count for the shot before it
        samples = [(4.9, 1.0), (4.96, 1.5), (4.996, 80.0), (5.03, 2.0), (5.1, 2.5)]
        before = measure_shots.shot_motion(samples, 0.0, 4.996, 1 / 30.0)
        after = measure_shots.shot_motion(samples, 4.996, 9.0, 1 / 30.0)
        self.assertEqual(before[1], 1.5)                                   # the spike is not in the shot before the cut
        self.assertEqual(after[1], 2.5)                                    # nor in the shot after it (its first frame is skipped)
        # a sample within half a frame of the end is ignored too (the next cut can show there)
        self.assertEqual(measure_shots.shot_motion([(1.0, 1.0), (2.99, 50.0)], 0.0, 3.0, 1 / 30.0), (1.0, 1.0))

    def test_speech_counts(self):
        words = [{"text": "a", "start": 1.0, "end": 1.5}, {"text": "b", "start": 4.8, "end": 5.4}]
        count, share = measure_shots.speech_in(words, 0.0, 5.0)
        self.assertEqual(count, 2)
        self.assertAlmostEqual(share, (0.5 + 0.2) / 5.0, places=6)
        self.assertEqual(measure_shots.speech_in(words, 5.0, 10.0)[0], 0)


class Finalize(WorkDir):
    def setUp(self):
        super().setUp()
        self.put_json("work/shots.json", shots_doc())
        self.put_json("work/shot_answers.json", answers_doc())
        self.put_json("work/pattern_answers.json", pattern_doc())
        self.put_json("ref/words.json", timed(REF_TEXT))

    def finalize(self):
        return self.run_script("finalize_breakdown.py")

    def test_good_answers_make_the_breakdown_and_the_report(self):
        r = self.finalize()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("BREAKDOWN: 4 shots, 3 beats", r.stdout)
        bd = json.loads(read(self.p("saves", "breakdown.json")))
        breakdown_schema.validate_breakdown(bd)
        self.assertEqual(bd["video"]["orientation"], "portrait")
        self.assertEqual(bd["pattern"]["visuals_per_10s"], 2.0)
        self.assertNotIn("layout", bd)
        report = read(self.p("saves", "breakdown_report.md"))
        self.assertIn("| S01 |", report)
        self.assertIn("| hook | 0.00 | 5.00 | grab_attention | S01 |", report)

    def test_the_layout_answers_are_used_when_present(self):
        self.put_json("work/layout_answers.json", valid_breakdown()["layout"])
        self.assertEqual(self.finalize().returncode, 0)
        bd = json.loads(read(self.p("saves", "breakdown.json")))
        self.assertEqual(bd["layout"]["background"], "paper")
        report = read(self.p("saves", "breakdown_report.md"))
        self.assertIn("presenter_card: x 0.10, y 0.60, w 0.80, h 0.30", report)
        self.assertIn("Palette: #F5F0E6, #2B6BFF", report)

    def test_a_missing_shot_answer_is_refused(self):
        a = answers_doc()
        del a["S03"]
        self.put_json("work/shot_answers.json", a)
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no answer for shot S03", r.stderr)
        self.assertFalse(os.path.exists(self.p("saves", "breakdown.json")))

    def test_an_unknown_label_a_high_confidence_and_a_stray_key_are_refused(self):
        for mutate, word in ((lambda a: a["S02"].update(made_with="painted by hand"), "made_with"),
                             (lambda a: a["S02"].update(confidence=1.0), "confidence"),
                             (lambda a: a["S02"].update(quote="the words I read"), "unexpected key"),
                             (lambda a: a["S02"].pop("flags"), "missing flags"),
                             (lambda a: a.update(S99=deep(a["S01"])), "does not exist")):
            a = answers_doc()
            mutate(a)
            self.put_json("work/shot_answers.json", a)
            r = self.finalize()
            self.assertEqual(r.returncode, 1, word)
            self.assertIn(word, r.stderr)
            self.assertFalse(os.path.exists(self.p("saves", "breakdown.json")))

    def test_beat_times_come_from_the_shots_and_a_beat_with_times_is_refused(self):
        self.assertEqual(self.finalize().returncode, 0)
        bd = json.loads(read(self.p("saves", "breakdown.json")))
        got = [(b["beat"], b["start_s"], b["end_s"]) for b in bd["pattern"]["beat_table"]]
        self.assertEqual(got, [("hook", 0.0, 5.0), ("item_1", 5.0, 15.0), ("close", 15.0, 20.0)])
        pat = pattern_doc()
        pat["beat_table"][1]["start_s"] = 5.0
        self.put_json("work/pattern_answers.json", pat)
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("beat item_1", r.stderr)
        self.assertIn("times come from the shots", r.stderr)

    def test_beats_that_do_not_tile_the_shots_are_refused_with_the_beat_named(self):
        cases = [
            ("a shot that is in two beats", lambda t: t[2].update(shots=["S03", "S04"]), "beat close"),
            ("a shot in no beat", lambda t: t[1].update(shots=["S02"]), "beat close"),
            ("the beats out of order", lambda t: t[1].update(shots=["S03", "S02"]), "beat item_1"),
            ("the first beat not at the first shot", lambda t: t[0].update(shots=["S02"]), "beat hook"),
            ("an unknown shot", lambda t: t[1].update(shots=["S02", "S42"]), "beat item_1"),
            ("no shot at all", lambda t: t[1].update(shots=[]), "beat item_1"),
        ]
        for what, change, named in cases:
            pat = pattern_doc()
            change(pat["beat_table"])
            self.put_json("work/pattern_answers.json", pat)
            r = self.finalize()
            self.assertEqual(r.returncode, 1, what)
            self.assertIn(named, r.stderr, what)
            self.assertFalse(os.path.exists(self.p("saves", "breakdown.json")), what)
        pat = pattern_doc()
        del pat["beat_table"][2]                                  # the last beat stops before the last shot
        self.put_json("work/pattern_answers.json", pat)
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("stop before the last shot", r.stderr)

    def split_answers(self, **extra):
        a = answers_doc()
        a["S02"].update(split_at_s=7.5, **extra)
        self.put_json("work/shot_answers.json", a)

    def test_split_at_s_makes_two_shots_and_numbers_the_ids_again(self):
        self.split_answers()
        a = json.loads(read(self.p("work", "shot_answers.json")))
        a["S02"]["flags"] = ["missed_cut"]
        self.put_json("work/shot_answers.json", a)
        r = self.finalize()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("BREAKDOWN: 5 shots, 3 beats", r.stdout)
        bd = json.loads(read(self.p("saves", "breakdown.json")))
        breakdown_schema.validate_breakdown(bd)
        shots = bd["shots"]
        self.assertEqual([s["id"] for s in shots], ["S01", "S02", "S03", "S04", "S05"])
        self.assertEqual([(s["start_s"], s["end_s"], s["len_s"]) for s in shots[1:3]], [(5.0, 7.5, 2.5), (7.5, 10.0, 2.5)])
        self.assertEqual((shots[1]["motion_mean"], shots[2]["motion_mean"], shots[2]["static"]), (1.2, 1.2, True))
        self.assertEqual((shots[1]["flags"], shots[2]["flags"]), (["none"], ["none"]))       # the missed cut is fixed
        words = [w for w in timed(REF_TEXT)]
        first = len([w for w in words if 5.0 <= w["start"] < 7.5])
        second = len([w for w in words if 7.5 <= w["start"] < 10.0])
        self.assertEqual((shots[1]["speech_words"], shots[2]["speech_words"]), (first, second))
        self.assertEqual(shots[1]["speech_words"] + shots[2]["speech_words"], len([w for w in words if 5.0 <= w["start"] < 10.0]))
        v = bd["video"]
        self.assertEqual((v["shot_count"], v["cut_count"], v["mean_shot_s"], v["cuts_per_10s"]), (5, 4, 4.0, 2.0))
        beats = {b["beat"]: b["shots"] for b in bd["pattern"]["beat_table"]}
        self.assertEqual(beats, {"hook": ["S01"], "item_1": ["S02", "S03", "S04"], "close": ["S05"]})   # S02 meant both halves
        self.assertEqual(bd["pattern"]["fullframe_moments"], ["S05"])

    def test_a_beat_can_name_one_half_of_a_split_shot(self):
        self.split_answers()
        pat = pattern_doc()
        pat["beat_table"] = [{"beat": "hook", "shots": ["S01", "S02.1"], "job": "grab_attention"},
                             {"beat": "item_1", "shots": ["S02.2", "S03"], "job": "add_information"},
                             {"beat": "close", "shots": ["S04"], "job": "call_to_action"}]
        self.put_json("work/pattern_answers.json", pat)
        self.assertEqual(self.finalize().returncode, 0)
        bd = json.loads(read(self.p("saves", "breakdown.json")))
        got = [(b["beat"], b["shots"], b["start_s"], b["end_s"]) for b in bd["pattern"]["beat_table"]]
        self.assertEqual(got, [("hook", ["S01", "S02"], 0.0, 7.5), ("item_1", ["S03", "S04"], 7.5, 15.0), ("close", ["S05"], 15.0, 20.0)])

    def test_after_split_changes_the_second_half_only(self):
        self.split_answers(after_split={"media_kind": "browser_page", "shot_type": "text_card"})
        self.assertEqual(self.finalize().returncode, 0)
        shots = json.loads(read(self.p("saves", "breakdown.json")))["shots"]
        self.assertEqual((shots[1]["media_kind"], shots[2]["media_kind"]), ("app_screen", "browser_page"))
        self.assertEqual((shots[1]["shot_type"], shots[2]["shot_type"]), ("media_only", "text_card"))

    def test_a_bad_split_is_refused(self):
        for at, why in ((5.1, "too near the start"), (9.9, "too near the end"), (12.0, "outside the shot"), (7.555, "three decimals"),
                        ("7.5", "text"), (True, "a flag")):
            a = answers_doc()
            a["S02"]["split_at_s"] = at
            self.put_json("work/shot_answers.json", a)
            r = self.finalize()
            self.assertEqual(r.returncode, 1, why)
            self.assertIn("shot S02: split_at_s", r.stderr, why)
        a = answers_doc()
        a["S02"]["after_split"] = {"media_kind": "document"}
        self.put_json("work/shot_answers.json", a)
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("after_split needs split_at_s", r.stderr)
        self.split_answers(after_split={"quote": "x"})
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("after_split may hold only answer fields", r.stderr)
        self.split_answers()
        os.remove(self.p("ref", "words.json"))
        r = self.finalize()
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs the word times", r.stderr)
        pat = pattern_doc()
        pat["beat_table"][1]["shots"] = ["S02.1", "S03"]         # S02 is not split in this answer file
        self.put_json("work/shot_answers.json", answers_doc())
        self.put_json("work/pattern_answers.json", pat)
        self.assertEqual(self.finalize().returncode, 1)

    def test_the_report_gives_the_word_range_and_a_budget_for_every_beat(self):
        self.assertEqual(self.finalize().returncode, 0)
        report = read(self.p("saves", "breakdown_report.md"))
        self.assertIn("## 6. Word budget", report)
        self.assertIn("37 to 49 words in all (the reference had 43", report)         # 43 words, give or take 15 percent
        self.assertIn("| hook | 25% | 11 |", report)                                  # S01 holds 8 of the 32 spoken words
        self.assertIn("| item_1 | 50% | 22 |", report)
        self.assertIn("| close | 25% | 11 |", report)
        self.assertIn("Speech span share", report)

    def test_the_report_holds_no_word_from_a_planted_transcript(self):
        self.assertEqual(self.finalize().returncode, 0)
        report = read(self.p("saves", "breakdown_report.md")).lower()
        bd = read(self.p("saves", "breakdown.json")).lower()
        for w in ("garden", "hose", "lying", "pressure", "label", "kink", "steals", "nozzle", "wears", "season", "washer",
                  "blame", "tricks", "week", "follow"):
            self.assertNotRegex(report, r"\b%s\b" % w)
            self.assertNotRegex(bd, r"\b%s\b" % w)


class LayeredReport(WorkDir):
    """The report has six sections, in order, and holds numbers and labels only."""

    SECTIONS = ("## 1. Card", "## 2. Overview", "## 3. Timeline", "## 4. Shots", "## 5. Layers", "## 6. Word budget")

    def setUp(self):
        super().setUp()
        self.put_json("work/shots.json", shots_doc())
        self.put_json("work/shot_answers.json", answers_doc())
        self.put_json("work/pattern_answers.json", pattern_doc())
        r = self.run_script("finalize_breakdown.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.report = read(self.p("saves", "breakdown_report.md"))
        self.doc = json.loads(read(self.p("saves", "breakdown.json")))

    def section(self, n):
        a = self.report.index(self.SECTIONS[n])
        b = self.report.index(self.SECTIONS[n + 1]) if n + 1 < len(self.SECTIONS) else len(self.report)
        return self.report[a:b]

    def test_the_six_sections_come_in_order(self):
        at = [self.report.index(h) for h in self.SECTIONS]
        self.assertEqual(at, sorted(at))
        for h in self.SECTIONS:
            self.assertEqual(self.report.count(h + "\n"), 1, h)

    def test_the_card_is_five_lines(self):
        lines = [l for l in self.section(0).splitlines()[1:] if l.strip()]
        self.assertEqual(len(lines), 5, lines)
        for key in ("Length: 20.00 s", "Shots: 4", "Cuts per 10 s: 1.50", "Beats: 3 (hook, item_1, close)", "Made with: motion_graphics 100%"):
            self.assertTrue(any(l.startswith("- " + key) for l in lines), key)

    def test_the_overview_has_the_beats_with_jobs_and_the_pattern(self):
        text = self.section(1)
        self.assertIn("| item_1 | 5.00 | 15.00 | add_information | S02, S03 |", text)
        self.assertIn("Order inside one item: media_only", text)
        self.assertIn("Works because: list_promise", text)

    def test_the_timeline_has_one_line_per_shot(self):
        rows = [l for l in self.section(2).splitlines() if re.match(r"\| S\d\d \|", l)]
        self.assertEqual(len(rows), 4)
        self.assertIn("| S01 | 0.00-5.00 | split_presenter_media | motion_graphics | app_screen | 2 | grab_attention |", rows[0])

    def test_each_shot_has_a_section_with_its_labels(self):
        text = self.section(3)
        self.assertEqual(len(re.findall(r"(?m)^### S\d\d, ", text)), 4)
        for word in ("Type:", "Made with:", "Job:", "Camera:", "Framing:", "Presenter visible:", "Media:", "On-screen text (word counts):",
                     "Text moves:", "Motion:", "Spoken words:", "Flags:"):
            self.assertEqual(text.count(word), 4, word)

    def test_the_layers_say_what_was_not_measured(self):
        text = self.section(4)
        for head in ("### Picture", "### Packaging", "### Sound"):
            self.assertIn(head, text)
        self.assertIn("Lighting: not measured", text)
        self.assertIn("Music: not measured", text)
        self.assertIn("Spoken words: 43, at 90.00 words a minute", text)
        self.assertIn("Speech span share: 0.93", text)

    def test_the_word_budget_follows_the_reference_word_count(self):
        text = self.section(5)
        self.assertIn("37 to 49 words in all", text)
        self.assertIn("| close | 25% | 11 |", text)

    def test_no_transcript_word_reaches_the_report(self):
        # the planted words are the made-up transcript; the report is built from the checked JSON alone
        low = self.report.lower()
        for w in set(re.findall(r"[a-z]{5,}", REF_TEXT.lower())):
            if w in ("every", "first", "second", "third", "check", "before", "label"):
                continue      # plain words the report's own labels may use
            self.assertNotRegex(low, r"\b%s\b" % w, w)


class PathSafety(WorkDir):
    """Every script writes only inside the work folder: outside paths and planted links are refused."""

    def setUp(self):
        super().setUp()
        self.need_ffmpeg()
        make_cut_video(self.p("inputs", "reference_reel", "ref.mp4"), shots=(6, 6))
        words_file(self, gap=0.3, pause=0.4)
        self.put_json("work/shots.json", shots_doc())
        for i in range(1, 5):
            for k in ("first", "mid", "last"):
                write(self.p("work", "frames", "S%02d_%s.jpg" % (i, k)), "x")
        self.put_json("work/shot_answers.json", answers_doc())
        self.put_json("work/pattern_answers.json", pattern_doc())

    def cases(self, out):
        return {
            "measure_shots.py": ["--input-dir", "inputs/reference_reel", "--words", "ref/words.json", "--outdir", out],
            "make_looks.py": ["--out", out],
            "finalize_breakdown.py out": ["--out", out],
            "finalize_breakdown.py report": ["--report", out],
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
        secret = os.path.join(self.outside, "shots.json")
        write(secret, json.dumps(shots_doc()))
        os.symlink(secret, self.p("linked-shots.json"))
        r = self.run_script("finalize_breakdown.py", "--shots", "linked-shots.json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("link is refused", r.stderr)

    def test_a_bad_reference_folder_never_gives_a_traceback(self):
        r = self.run_script("measure_shots.py", "--input-dir", "../outside", "--words", "ref/words.json", "--outdir", "work")
        self.assertEqual(r.returncode, 2)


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

    def test_scripts_are_short_and_import_nothing_from_a_recipe_or_another_block(self):
        for name in self.scripts():
            text = read(os.path.join(H.SCRIPTS, name))
            self.assertLess(len(text.splitlines()), 400, name)
            self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+(rp_common|rs_common|plan_schema|check_plan|format_schema)", name)
            self.assertNotIn("../../blocks", text, name)
            self.assertNotIn("../../recipes", text, name)

    def test_the_common_file_is_a_copy_of_the_other_recipes(self):
        mine = read(os.path.join(H.SCRIPTS, "brb_common.py"))
        theirs_path = os.path.join(H.REPO, "recipes", "r-inspired-reel", "scripts", "rs_common.py")
        if not os.path.exists(theirs_path):
            self.skipTest("r-inspired-reel is not in this checkout")
        self.assertEqual(mine.split('"""', 2)[2], read(theirs_path).split('"""', 2)[2], "brb_common.py drifted from rs_common.py")

    def test_the_recipe_copy_of_the_schema_has_not_drifted(self):
        for recipe, common in (("r-reel-remake-plan", "rp_common"), ("r-reel-remake", "rr_common")):
            with self.subTest(recipe=recipe):
                theirs_path = os.path.join(H.REPO, "recipes", recipe, "scripts", "breakdown_schema.py")
                if not os.path.exists(theirs_path):
                    self.skipTest("%s is not in this checkout" % recipe)
                mine = read(os.path.join(H.SCRIPTS, "breakdown_schema.py")).replace("brb_common", "COMMON")
                theirs = read(theirs_path).replace(common, "COMMON")
                # the code from the first import on is the same; only the note on top may differ
                self.assertEqual(mine[mine.index("import math"):], theirs[theirs.index("import math"):])

    def test_no_private_path_or_key_in_the_block_folder(self):
        for d, _dirs, files in os.walk(H.BLOCK):
            if "__pycache__" in d:
                continue
            for f in files:
                if f.endswith((".jpg", ".png", ".pyc")):
                    continue
                path = os.path.join(d, f)
                text = read(path)
                self.assertNotRegex(text, "/Us" + "ers/|/priv" + "ate/tmp|/ho" + "me/[a-z]", path)
                self.assertNotRegex(text, r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9]{16,}", path)

    def test_the_looks_list_carries_the_label_rules(self):
        looks = read(os.path.join(H.SCRIPTS, "make_looks.py"))
        for word in ("browser chrome", "document for a text page", "keyword_caption", "split_at_s", "clipped at 1.0"):
            self.assertIn(word, looks, word)

    def test_the_docs_name_the_four_commands_and_the_proof_table(self):
        readme = read(os.path.join(H.BLOCK, "README.md"))
        skill = read(os.path.join(H.BLOCK, "SKILL.md"))
        for name in ("measure_shots.py", "make_looks.py", "finalize_breakdown.py"):
            self.assertIn(name, readme, name)
            self.assertIn(name, skill, name)
        self.assertRegex(readme, r"(?m)^\| What \| Status \| Detail \|$")
        self.assertRegex(skill, r"(?m)^name: b-reel-breakdown$")


if __name__ == "__main__":
    unittest.main(verbosity=2)
