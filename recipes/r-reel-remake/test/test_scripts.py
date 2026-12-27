#!/usr/bin/env python3
"""Tests of the r-reel-remake scripts: the plan checks, build_comp.mjs, the spec and the verify scripts.

  python3 -I -m unittest discover -s recipes/r-reel-remake/test -v     (from the repository root)

No account, no key, no network. build_comp.mjs tests need node and are skipped by name without it.
The project it writes is also run through the real blocks/b-hyperframes check_local.py (the local-only check).
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import helpers as H
from helpers import BLOCKS, EFFECTS, FFMPEG, NODE, RECIPE, SCRIPT, WorkDir, deep, read, valid_breakdown, valid_plan, write

BUILD = os.path.join(H.SCRIPTS, "build_comp.mjs")
CHECK_LOCAL = os.path.join(BLOCKS, "b-hyperframes", "scripts", "check_local.py")
# What the narration says, and when (in a 40 s reel, the plan's times stretched by 40 / 30).
SAID = [("Five", 0.5), ("free", 1.33), ("effects", 1.7), ("make", 2.1), ("your", 2.4), ("reel", 2.7), ("look", 3.0),
        ("pro", 3.3), ("today", 3.6), ("First", 6.8), ("the", 7.1), ("stamp", 8.0), ("lands", 8.4), ("on", 8.7),
        ("every", 9.0), ("title", 9.3), ("you", 9.6), ("ever", 10.0), ("make", 10.3), ("with", 10.6), ("it", 10.9),
        ("Second", 20.9), ("the", 21.1), ("giant", 21.33), ("captions", 21.7), ("fill", 22.0), ("the", 22.3),
        ("screen", 22.6), ("and", 23.0), ("keep", 23.4), ("viewers", 23.8), ("watching", 24.2), ("to", 24.6),
        ("the", 24.9), ("end", 25.2), ("Get", 32.0), ("them", 32.5), ("all", 33.0), ("with", 33.5), ("the", 34.0),
        ("link", 34.67), ("in", 34.9), ("bio", 35.2)]
WORDS = " ".join(t for t, _ in SAID)


def narration_words():
    return [{"text": t, "start": s, "end": round(s + 0.25, 3)} for t, s in SAID]


def check_shape_range(target, tol):
    return math.ceil(target * (1 - tol) - 1e-9), math.floor(target * (1 + tol) + 1e-9)


class PlanChecks(WorkDir):
    def setUp(self):
        super().setUp()
        self.put_json("prior/breakdown.json", valid_breakdown())
        write(self.p("prior", "script.md"), SCRIPT)

    def check(self, plan):
        self.put_json("work/remake_plan.json", plan)
        return self.run_script("check_plan.py", "--effects-dir", EFFECTS)

    def test_a_good_plan_passes_and_writes_both_saves(self):
        r = self.check(valid_plan())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CHECK PLAN: PASS (6 visuals, 4 pages)", r.stdout)
        self.assertEqual(json.loads(read(self.p("saves", "remake_plan.json")))["plan_version"], 1)
        md = read(self.p("saves", "plan.md"))
        self.assertIn("## Pages to capture", md)
        self.assertIn("https://example.com/two", md)

    def test_a_failed_check_writes_nothing(self):
        plan = valid_plan()
        plan["visuals"][1]["shot_type"] = "text_card"
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("visual V02: this recipe builds only", r.stdout)
        self.assertFalse(os.path.exists(self.p("saves", "remake_plan.json")))
        self.assertFalse(os.path.exists(self.p("saves", "plan.md")))

    def test_a_page_card_without_a_page_is_refused(self):
        plan = valid_plan()
        plan["pages"] = [p for p in plan["pages"] if p["id"] != "V04"]
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn('visual V04: a page card needs a page', r.stdout)

    def test_a_page_for_a_visual_that_shows_none_is_refused(self):
        plan = valid_plan()
        plan["pages"].append({"id": "V03", "url": "https://example.com/three"})
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("visual V03: it has a page", r.stdout)

    def test_a_slug_page_that_names_no_visual_is_allowed_but_a_missing_visual_id_is_not(self):
        plan = valid_plan()
        plan["pages"].append({"id": "V77", "url": "https://example.com/x"})
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("names no visual", r.stdout)

    def test_presenter_visuals_need_presenter_yes(self):
        plan = valid_plan()
        plan["presenter"] = "no"
        for v in plan["visuals"]:
            if v["media_source"] == "own_footage":
                v["media_source"] = "none"
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs presenter yes", r.stdout)

    def test_a_reel_with_no_presenter_can_be_all_page_cards(self):
        plan = valid_plan()
        plan["presenter"] = "no"
        for v in plan["visuals"]:
            if v["shot_type"] != "media_only":
                v["shot_type"], v["media_source"], v["effect"] = "media_only", "screen_capture", None
        plan["pages"] = [{"id": v["id"], "url": "https://example.com/%s" % v["id"].lower()} for v in plan["visuals"]]
        r = self.check(plan)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_label_belongs_on_a_media_only_visual(self):
        plan = valid_plan()
        plan["visuals"][3]["label"] = {"ordinal": "Three", "name_words": 1}
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("a label goes on a media_only visual", r.stdout)

    def test_the_schema_checks_still_run_first(self):
        plan = valid_plan()
        plan["notes"] = "free text"
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("unexpected key", r.stdout)
        plan = valid_plan()
        plan["visuals"][0]["caption_cues"][0].update(words=["tomato", "garden"], pill=None)
        r = self.check(plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("a caption word is not in the script", r.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class BuildComp(WorkDir):
    """build_comp.mjs on a tiny plan: the HTML it writes."""

    def setUp(self):
        super().setUp()
        self.plan = valid_plan()
        self.stretch = 40.0 / 30.0
        self.put_json("in/plan.json", self.plan)
        self.put_json("in/words.json", narration_words())
        write(self.p("in", "narration.wav"), "not really audio")
        write(self.p("in", "narration.mp4"), "not really video")
        write(self.p("in", "gsap.min.js"), "/* stand-in */\n")
        for pid in ("V01", "V02", "V04", "V05"):
            H.make_png(self.p("in", "pages", pid + ".png"), 320, 1250)
        self.put_json("in/captures.json", {"receipt_version": 1, "status": "done", "requested": 4, "captured": 4, "warnings": [],
                                           "pages": [{"id": p["id"], "url": p["url"], "file": "saves/captures/%s.png" % p["id"]}
                                                     for p in self.plan["pages"]]})

    def build(self, *extra, plan_obj=None, with_video=True, duration="40", receipt="out/receipt.json"):
        if plan_obj is not None:
            self.put_json("in/plan.json", plan_obj)
        args = ["node", BUILD, "--plan", "in/plan.json", "--words", "in/words.json", "--audio", "in/narration.wav",
                "--duration", duration, "--outdir", "comp", "--gsap", "in/gsap.min.js", "--captures", "in/captures.json",
                "--captures-dir", "in/pages", "--receipt", receipt]
        if with_video:
            args += ["--video", "in/narration.mp4"]
        r = subprocess.run(args + list(extra), cwd=self.work, capture_output=True, text=True, timeout=120)
        self.assertNotIn("at Object", r.stdout + r.stderr)          # a refusal is one plain line, never a stack
        return r

    def page(self, vid):
        return read(self.p("comp", "compositions", "%s.html" % vid))

    def test_root_and_one_sub_composition_for_each_visual(self):
        r = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("COMP: 6 visuals, 40 s", r.stdout)
        root = read(self.p("comp", "index.html"))
        self.assertRegex(root, r'data-composition-id="main"[^>]*data-duration="40"[^>]*data-width="1080"[^>]*data-height="1920"')
        hosts = re.findall(r'data-composition-src="compositions/(V\d\d)\.html"', root)
        self.assertEqual(hosts, ["V01", "V02", "V03", "V04", "V05", "V06"])
        for vid in hosts:
            self.assertTrue(os.path.isfile(self.p("comp", "compositions", vid + ".html")))
            self.assertIn('window.__timelines["%s"]' % vid.lower(), self.page(vid))
        self.assertIn('<audio id="vo" src="narration.wav"', root)
        self.assertIn('<script src="gsap.min.js"></script>', root)
        starts = [float(x) for x in re.findall(r'class="clip"[^>]*data-start="([0-9.]+)"', root)]
        self.assertEqual(starts, [0.0, 6.67, 13.33, 20.0, 26.67, 33.33])           # the plan's times, stretched by 40/30
        self.assertTrue(all(b > a for a, b in zip(starts, starts[1:])))

    def test_beat_starts_put_each_beat_on_the_moment_the_narration_starts_it(self):
        # the recording was made first: its beats start at 5, 12, 27 and 34 s of 40, not at the plan's 0, 5, 15, 25 stretched
        self.put_json("in/beats.json", {"item_1": 5.0, "item_2": 27.0, "close": 34.0})
        r = self.build("--beat-starts", "in/beats.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        root = read(self.p("comp", "index.html"))
        starts = [float(x) for x in re.findall(r'class="clip"[^>]*data-start="([0-9.]+)"', root)]
        # plan starts 0, 5, 10, 15, 20, 25 -> hook 0 to 5 s; item_1 5 to 27 s (plan 5 to 15); item_2 27 to 34 s; close 34 s
        self.assertEqual(starts, [0.0, 5.0, 16.0, 27.0, 30.5, 34.0])
        self.assertTrue(json.loads(read(self.p("out", "receipt.json")))["beat_starts_used"])
        for bad in ({"item_3": 9.0}, {"item_2": 5.0, "item_1": 9.0}, {"item_1": 40.0}, {"item_1": -1}):
            self.put_json("in/beats.json", bad)
            r = self.build("--beat-starts", "in/beats.json")
            self.assertEqual(r.returncode, 2, bad)
            self.assertEqual(len(r.stderr.strip().splitlines()), 1)         # one plain line

    def test_a_landscape_clip_can_be_framed_in_the_card_and_enlarged_to_fill_the_frame(self):
        r = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("object-position:50% 20%", self.page("V04"))              # the default: a portrait avatar's face sits high
        self.assertIn("transform:scale(1)", self.page("V03"))
        r = self.build("--presenter-focus-y", "50", "--fullframe-zoom", "3.2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("object-position:50% 50%", self.page("V04"))
        self.assertIn("transform:scale(3.2)", self.page("V03"))
        for bad in (("--fullframe-zoom", "9"), ("--presenter-focus-y", "-1"), ("--fullframe-zoom", "x")):
            r = self.build(*bad)
            self.assertEqual(r.returncode, 2, bad)
            self.assertEqual(len(r.stderr.strip().splitlines()), 1)

    def test_a_label_name_the_speech_tool_misheard_is_allowed_when_it_is_a_word_of_our_script(self):
        # the narration says "stamp"; the speech tool heard a name wrongly, but the name is in our own script
        self.put_json("in/looks.json", {"V02": {"label_name": "Zorbex stamp"}})
        r = self.build("--looks", "in/looks.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a word of the narration", r.stderr)
        write(self.p("in", "script.md"), "The Zorbex stamp lands.\n")
        r = self.build("--looks", "in/looks.json", "--script", "in/script.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Zorbex stamp", self.page("V02"))
        write(self.p("in", "script.md"), "The stamp lands.\n")
        self.assertEqual(self.build("--looks", "in/looks.json", "--script", "in/script.md").returncode, 1)

    def test_the_first_visual_is_fully_drawn_at_second_zero_so_the_cover_is_not_half_drawn(self):
        self.assertEqual(self.build().returncode, 0)
        first, later = self.page("V01"), self.page("V04")
        self.assertNotIn('"#v01-card", { opacity: 0', first)         # no fade-in of the page card
        self.assertNotIn('"#v01-pres", { y: 420', first)             # no slide-up of the presenter card
        self.assertNotIn("y: 420", first)
        self.assertIn('"#v04-card", { opacity: 0', later)            # later visuals still arrive with an entrance

    def test_presenter_video_keeps_one_continuous_offset(self):
        self.assertEqual(self.build().returncode, 0)
        root = read(self.p("comp", "index.html"))
        seen = {}
        for vid, start in (("V01", 0.0), ("V03", 13.33), ("V04", 20.0), ("V06", 33.33)):
            html = self.page(vid)
            m = re.search(r'<video id="%s-[pf]vid" [^>]*?data-duration="([0-9.]+)" data-media-start="([0-9.]+)"' % vid.lower(), html)
            self.assertIsNotNone(m, vid)
            self.assertAlmostEqual(float(m.group(2)), start, places=2)          # media offset = the visual's start in the reel
            seen[vid] = float(m.group(2))
            self.assertIn("muted playsinline", html)
        self.assertEqual(sorted(seen.values()), list(seen.values()))
        self.assertNotIn("<video", self.page("V02"))                             # a media_only visual has no presenter
        self.assertNotIn("<video", root)                                         # the sound is one audio element
        self.assertTrue(os.path.isfile(self.p("comp", "assets", "presenter.mp4")))
        self.assertTrue(os.path.isfile(self.p("comp", "compositions", "assets", "presenter.mp4")))

    def test_presenter_card_has_the_border_and_no_handles_by_default(self):
        self.assertEqual(self.build().returncode, 0)
        html = self.page("V04")
        self.assertNotIn("handle", html)                                         # no element and no CSS rule
        self.assertRegex(html, r"\.pres \{[^}]*border:2px solid #4C7FEA")
        self.assertRegex(html, r'<div class="pres" id="v04-pres" style="left:108px;top:1340px;width:864px;height:560px;')
        self.assertEqual(self.build("--accent", "#D9381E").returncode, 0)
        self.assertIn("border:2px solid #D9381E", self.page("V04"))
        self.assertEqual(self.build("--presenter-handles", "no").returncode, 0)
        self.assertNotIn("handle", self.page("V04"))

    def test_presenter_handles_come_back_only_when_asked_for(self):
        self.assertEqual(self.build("--presenter-handles", "yes").returncode, 0)
        html = self.page("V04")
        self.assertEqual(html.count('class="handle"'), 8)
        self.assertRegex(html, r"\.handle \{[^}]*border:2px solid #4C7FEA")

    def test_presenter_handles_option_refuses_other_values(self):
        r = self.build("--presenter-handles", "maybe")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--presenter-handles is yes or no", r.stdout + r.stderr)

    def test_page_card_scroll_and_zoom_follow_the_effect_maths(self):
        self.put_json("in/looks.json", {"V04": {"from_y": 0.10, "to_y": 0.20, "zoom": [1.0, 1.2]}})
        self.assertEqual(self.build("--looks", "in/looks.json").returncode, 0)
        html = self.page("V04")
        # card width 892 px (0.826 of 1080), picture 320 x 1250 -> height 892 * 1250 / 320 = 3484.38
        self.assertIn('width="892" height="3484.38"', html)
        self.assertIn('tl.fromTo("#v04-scroll", { y: -348.44 }, { y: -696.87, duration: 6.67, ease: "none" }, 0);', html)
        self.assertIn('{ scale: 1 }, { scale: 1.2, duration: 6.67, ease: "none", transformOrigin: "50% 0%" }', html)
        self.assertIn('<div class="urlpill">example.com/four</div>', html)
        self.assertEqual(html.count('class="dot"'), 3)

    def test_highlight_wipes_in_on_its_cue(self):
        self.put_json("in/looks.json", {"V04": {"highlight": {"x": 0.1, "y": 0.1, "w": 0.3, "h": 0.01, "cue": 0, "at": 0.5}}})
        self.assertEqual(self.build("--looks", "in/looks.json").returncode, 0)
        html = self.page("V04")
        self.assertIn('class="hl" id="v04-hl"', html)
        self.assertRegex(html, r'tl\.fromTo\("#v04-hl", \{ scaleX: 0, opacity: 0 \}, \{ scaleX: 1, opacity: 1, duration: 0\.6,.*\}, [0-9.]+\);')

    def test_label_card_text_comes_from_the_plan_and_the_narration(self):
        self.assertEqual(self.build().returncode, 0)
        html = self.page("V02")
        self.assertIn(">No. 1</div>", html)                                      # ordinal One
        self.assertIn(">No. 2</div>", self.page("V05"))
        name = re.search(r'class="itemname"[^>]*>([^<]*)<', html).group(1)
        self.assertEqual(len(name.split()), 2)                                   # name_words 2
        for w in name.split():
            self.assertIn(w.lower(), [x.lower() for x in WORDS.split()])                      # spoken words, never a typed product name
        self.assertNotIn("Plugin", html)
        self.put_json("in/looks.json", {"V02": {"label_name": "stamp lands"}})
        self.assertEqual(self.build("--looks", "in/looks.json").returncode, 0)
        self.assertIn(">stamp lands</div>", self.page("V02"))

    def test_a_label_name_that_is_not_spoken_is_refused(self):
        self.put_json("in/looks.json", {"V02": {"label_name": "tomato soup"}})
        r = self.build("--looks", "in/looks.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn('visual V02: the label word "tomato" is not a word of the narration', r.stderr)

    def test_keyword_captions_move_onto_the_narration_and_carry_the_pill(self):
        self.assertEqual(self.build().returncode, 0)
        html = self.page("V01")
        self.assertIn('<span class="w pill" id="v01-c0w0">free</span>', html)
        self.assertIn('<span class="w" id="v01-c0w1">effects</span>', html)
        words = {w["text"]: w["start"] for w in narration_words()}
        m = re.search(r'tl\.fromTo\("#v01-c0w0".*?\}, ([0-9.]+)\);', html)
        self.assertAlmostEqual(float(m.group(1)), words["free"], delta=0.01)    # the cue sits where "free" is said
        m = re.search(r'tl\.fromTo\("#v01-c0w1".*?\}, ([0-9.]+)\);', html)
        self.assertAlmostEqual(float(m.group(1)), words["effects"], delta=0.01)
        self.assertIn('class="cue white"', self.page("V06"))                      # full-frame presenter: white captions
        self.assertNotIn('class="cue white"', self.page("V04"))
        receipt = json.loads(read(self.p("out", "receipt.json")))
        self.assertEqual(receipt["caption_cues"], 4)
        self.assertEqual(receipt["caption_cues_not_found_in_narration"], 0)

    def test_a_cue_whose_words_are_not_spoken_still_builds_and_is_counted(self):
        plan = deep(self.plan)
        plan["visuals"][1]["caption_cues"] = [{"t": 6.0, "words": ["pop"], "pill": None}]
        self.assertEqual(self.build(plan_obj=plan).returncode, 0)
        self.assertEqual(json.loads(read(self.p("out", "receipt.json")))["caption_cues_not_found_in_narration"], 1)

    def test_the_paper_background_and_fonts(self):
        self.assertEqual(self.build("--paper", "#EDEBE3", "--font", "Oswald").returncode, 0)
        root = read(self.p("comp", "index.html"))
        self.assertIn("background: #EDEBE3", root)
        self.assertIn('@font-face { font-family: "Oswald"; src: local("Oswald"), local("Helvetica"), local("Arial"); }', root)
        self.assertIn('@font-face { font-family: "Oswald"', self.page("V01"))

    def test_the_project_passes_the_local_only_check(self):
        self.assertEqual(self.build().returncode, 0)
        r = subprocess.run([sys.executable, "-I", CHECK_LOCAL, "--comp", "comp"], cwd=self.work, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LOCAL_ONLY: PASS", r.stdout)
        for name in os.listdir(self.p("comp", "compositions")):
            if name.endswith(".html"):
                text = read(self.p("comp", "compositions", name))
                self.assertNotIn("innerHTML", text)
                self.assertNotRegex(text, r"https?://")

    def test_text_is_escaped_never_markup(self):
        plan = deep(self.plan)
        plan["pages"][1]["url"] = "https://example.com/two"
        caps = json.loads(read(self.p("in", "captures.json")))
        caps["pages"][1]["url"] = 'https://example.com/"><script>x</script>'
        self.put_json("in/captures.json", caps)
        self.assertEqual(self.build().returncode, 0)
        html = self.page("V02")
        self.assertNotIn("<script>x", html)
        self.assertIn("&quot;&gt;&lt;script&gt;x", html)

    def test_a_name_grid_needs_names_that_are_spoken(self):
        plan = deep(self.plan)
        plan["visuals"][2].update(shot_type="illustration_only", media_source="illustration")
        self.assertEqual(self.build(plan_obj=plan).returncode, 1)
        self.put_json("in/names.json", {"V03": ["tomato"]})
        r = self.build("--names", "in/names.json", plan_obj=plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn('the grid name "tomato" is not a word of the narration', r.stderr)
        self.put_json("in/names.json", {"V03": ["stamp", "giant", "captions", "link"]})
        r = self.build("--names", "in/names.json", plan_obj=plan)
        self.assertEqual(r.returncode, 0, r.stderr)
        html = self.page("V03")
        self.assertEqual(html.count('class="chip"'), 4)
        self.assertIn(">captions</div>", html)
        self.assertEqual(json.loads(read(self.p("out", "receipt.json")))["name_grid"], True)

    def test_a_grid_of_twenty_five_names_is_five_by_five(self):
        plan = deep(self.plan)
        plan["visuals"][2].update(shot_type="illustration_only", media_source="illustration")
        spoken = sorted({w.lower() for w in WORDS.split()})[:25]
        self.put_json("in/names.json", {"V03": spoken})
        self.assertEqual(self.build("--names", "in/names.json", plan_obj=plan).returncode, 0)
        html = self.page("V03")
        self.assertEqual(html.count('class="chip"'), 25)
        lefts = {m for m in re.findall(r'class="chip"[^>]*style="left:(\d+)px', html)}
        tops = {m for m in re.findall(r'class="chip"[^>]*style="left:\d+px;top:(\d+)px', html)}
        self.assertEqual((len(lefts), len(tops)), (5, 5))

    def test_a_page_card_without_a_picture_is_refused_by_name(self):
        caps = json.loads(read(self.p("in", "captures.json")))
        caps["pages"] = [p for p in caps["pages"] if p["id"] != "V05"]
        self.put_json("in/captures.json", caps)
        r = self.build()
        self.assertEqual(r.returncode, 1)
        self.assertIn("visual V05 is a page card but the capture receipt has no page with that id", r.stderr)

    def test_a_missing_picture_file_is_refused_by_name(self):
        os.remove(self.p("in", "pages", "V04.png"))
        r = self.build()
        self.assertEqual(r.returncode, 1)
        self.assertIn("visual V04: the page picture", r.stderr)

    def test_a_scroll_window_past_the_bottom_is_refused(self):
        self.put_json("in/looks.json", {"V04": {"from_y": 0.5, "to_y": 0.95}})
        r = self.build("--looks", "in/looks.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("visual V04: the window scrolls past the bottom", r.stderr)
        self.put_json("in/looks.json", {"V04": {"zoom": [1, 3]}})
        self.assertEqual(self.build("--looks", "in/looks.json").returncode, 1)

    def test_presenter_visuals_need_the_presenter_video(self):
        r = self.build(with_video=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs the presenter video", r.stderr)

    def test_a_video_for_a_plan_with_no_presenter_is_refused(self):
        plan = deep(self.plan)
        plan["presenter"] = "no"
        r = self.build(plan_obj=plan)
        self.assertEqual(r.returncode, 2)
        self.assertIn("presenter yes", r.stderr)

    def test_a_shot_type_that_is_not_built_is_refused(self):
        plan = deep(self.plan)
        plan["visuals"][2]["shot_type"] = "text_card"
        r = self.build(plan_obj=plan)
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not make text_card", r.stderr)

    def test_paths_outside_the_work_folder_and_bad_options_are_refused(self):
        r = subprocess.run(["node", BUILD, "--plan", "../outside/plan.json", "--words", "in/words.json", "--audio", "in/narration.wav",
                            "--duration", "40", "--outdir", "comp", "--gsap", "in/gsap.min.js"], cwd=self.work, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("outside the work folder", r.stderr)
        r = self.build("--outdir", "../outside/comp")
        self.assertEqual(r.returncode, 2)
        r = self.build("--accent", "red")
        self.assertEqual(r.returncode, 2)
        r = self.build("--font", "Bad;Font")
        self.assertEqual(r.returncode, 2)
        r = self.build("--nope", "x")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown or incomplete option", r.stderr)
        r = self.build(duration="1")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.outside, "comp")))

    def test_a_symbolic_link_input_is_refused(self):
        os.symlink(self.p("in", "words.json"), self.p("in", "linked.json"))
        r = subprocess.run(["node", BUILD, "--plan", "in/plan.json", "--words", "in/linked.json", "--audio", "in/narration.wav",
                            "--duration", "40", "--outdir", "comp", "--gsap", "in/gsap.min.js"], cwd=self.work, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("symbolic link", r.stderr)

    def test_the_look_comes_from_a_theme_file_not_from_the_command_line(self):
        self.put_json("work/theme.json", {"accent": "D9381E", "paper": "#EDEBE3", "ink": "101010", "font": "Oswald"})
        r = self.build("--theme", "work/theme.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("border:2px solid #D9381E", self.page("V04"))
        root = read(self.p("comp", "index.html"))
        self.assertIn("background: #EDEBE3", root)
        self.assertIn('font-family: "Oswald"', root)

    def test_a_theme_file_with_a_bad_value_or_key_is_refused(self):
        cases = ({"accent": "red"}, {"paper": "12345"}, {"ink": 123456}, {"font": "Bad;Font"}, {"font": "x" * 41},
                 {"font": ["Oswald"]}, {"colour": "D9381E"}, {"accent": "D9381E\n<script>"}, [], "text")
        for theme in cases:
            with self.subTest(theme=theme):
                self.put_json("work/theme.json", theme)
                r = self.build("--theme", "work/theme.json")
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("theme file", r.stderr)
        write(self.p("work", "theme.json"), "{not json")
        self.assertEqual(self.build("--theme", "work/theme.json").returncode, 2)

    def test_a_theme_file_and_the_four_options_together_are_refused(self):
        self.put_json("work/theme.json", {"accent": "D9381E"})
        r = self.build("--theme", "work/theme.json", "--accent", "#D9381E")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not both", r.stderr)

    def test_an_empty_theme_file_gives_the_defaults(self):
        self.put_json("work/theme.json", {})
        self.assertEqual(self.build("--theme", "work/theme.json").returncode, 0)
        self.assertIn("border:2px solid #4C7FEA", self.page("V04"))

    def test_outdir_may_not_be_the_work_folder_or_the_places_that_hold_the_order(self):
        for name in (".", "prior", "saves", "inputs", "ref", "saves/comp", "prior/x", "inputs/reference_reel"):
            with self.subTest(outdir=name):
                for d in ("prior", "saves", "inputs", "ref"):
                    write(self.p(d, "keep.txt"), "keep")
                r = self.build("--outdir", name)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("--outdir", r.stderr)
                for d in ("prior", "saves", "inputs", "ref"):
                    self.assertEqual(read(self.p(d, "keep.txt")), "keep")

    def test_outdir_may_not_be_a_folder_with_an_input_in_it(self):
        r = self.build("--outdir", "in")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("inside --outdir", r.stderr)
        self.assertTrue(os.path.isfile(self.p("in", "plan.json")))
        r = self.build("--receipt", "comp/receipt.json")          # the receipt would be deleted with the folder
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_outdir_with_files_this_script_did_not_build_is_refused_and_left_alone(self):
        write(self.p("comp", "mine.txt"), "not built by build_comp")
        r = self.build()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("did not build", r.stderr)
        self.assertEqual(read(self.p("comp", "mine.txt")), "not built by build_comp")

    def test_an_empty_outdir_and_one_this_script_built_are_allowed(self):
        os.makedirs(self.p("comp"))
        self.assertEqual(self.build().returncode, 0)
        self.assertTrue(os.path.isfile(self.p("comp", ".build_comp.json")))
        self.assertEqual(self.build().returncode, 0)             # a second build over its own build

    def test_a_marker_that_is_a_folder_or_a_link_does_not_count(self):
        os.makedirs(self.p("comp", ".build_comp.json"))
        self.assertEqual(self.build().returncode, 2)
        shutil.rmtree(self.p("comp"))
        os.makedirs(self.p("comp"))
        write(self.p("elsewhere.json"), "{}")
        os.symlink(self.p("elsewhere.json"), self.p("comp", ".build_comp.json"))
        self.assertEqual(self.build().returncode, 2)

    def test_outdir_that_is_a_file_or_a_link_is_refused(self):
        write(self.p("comp"), "a file")
        self.assertEqual(self.build().returncode, 2)
        os.remove(self.p("comp"))
        os.makedirs(self.p("real"))
        os.symlink(self.p("real"), self.p("comp"))
        self.assertEqual(self.build().returncode, 2)

    def test_a_rebuild_replaces_the_folder(self):
        self.assertEqual(self.build().returncode, 0)
        write(self.p("comp", "stale.html"), "old")
        self.assertEqual(self.build().returncode, 0)
        self.assertFalse(os.path.exists(self.p("comp", "stale.html")))

    def test_the_receipt_holds_ids_times_and_counts_only(self):
        self.assertEqual(self.build().returncode, 0)
        rc = json.loads(read(self.p("out", "receipt.json")))
        self.assertEqual([v["id"] for v in rc["visuals"]], ["V01", "V02", "V03", "V04", "V05", "V06"])
        self.assertEqual(rc["stretch"], 1.333)
        self.assertEqual(rc["label_cards"], 2)
        self.assertEqual(rc["visuals"][-1]["end_s"], 40)
        text = json.dumps(rc).lower()
        for w in ("stamp", "giant", "bio"):
            self.assertNotIn(w, text)


class CapturePages(WorkDir):
    """capture_pages.py with a stand-in block: b-page-capture takes lower case ids, the plan's visual ids are V02."""

    def setUp(self):
        super().setUp()
        self.blocks = os.path.join(self.work, "fakeblocks")
        write(os.path.join(self.blocks, "b-page-capture", "scripts", "capture.py"),
              "import json, os, re, sys\n"
              "a = sys.argv\n"
              "pages = json.load(open(a[a.index('--pages') + 1]))\n"
              "out = a[a.index('--outdir') + 1]\n"
              "assert all(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,40}', p['id']) for p in pages), pages\n"
              "os.makedirs(out, exist_ok=True)\n"
              "done = []\n"
              "for p in pages:\n"
              "    if p['id'] == 'v03':\n"
              "        continue\n"
              "    open(os.path.join(out, p['id'] + '.png'), 'wb').write(b'x')\n"
              "    done.append({'id': p['id'], 'url': p['url'], 'file': out + '/' + p['id'] + '.png', 'width': 10, 'height': 20,\n"
              "                 'sha256': 'a' * 64, 'bytes': 1, 'chrome': 'fake', 'captured_at': 'now'})\n"
              "json.dump({'capture_version': 1, 'pages': done}, open(os.path.join(os.path.dirname(out), 'captures.json'), 'w'))\n"
              "sys.exit(1 if len(done) < len(pages) else 0)\n")
        plan = valid_plan()
        plan["pages"] = [{"id": "V01", "url": "https://example.com/1"}, {"id": "V02", "url": "https://example.com/2"},
                         {"id": "V04", "url": "https://example.com/4"}, {"id": "V05", "url": "https://example.com/5"}]
        self.put_json("saves/remake_plan.json", plan)

    def test_visual_ids_are_sent_in_lower_case_and_the_receipt_keeps_the_plan_ids(self):
        r = self.run_script("capture_pages.py", "--blocks-dir", self.blocks)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CAPTURE: done (4 of 4 pages)", r.stdout)
        rec = json.loads(read(self.p("saves", "captures.json")))
        self.assertEqual([e["id"] for e in rec["pages"]], ["V01", "V02", "V04", "V05"])
        self.assertEqual(rec["pages"][1]["file"], "saves/captures/v02.png")
        self.assertEqual(json.loads(read(self.p("work", "pages.json")))[1]["id"], "v02")

    def test_a_page_the_block_could_not_capture_is_a_warning(self):
        plan = json.loads(read(self.p("saves", "remake_plan.json")))
        plan["pages"][2] = {"id": "v03", "url": "https://example.com/3"}
        plan["visuals"][2]["shot_type"] = "media_only"
        self.put_json("saves/remake_plan.json", plan)
        r = self.run_script("capture_pages.py", "--blocks-dir", self.blocks)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CAPTURE: partial (3 of 4 pages)", r.stdout)
        rec = json.loads(read(self.p("saves", "captures.json")))
        self.assertEqual(rec["status"], "partial")
        self.assertTrue(rec["warnings"])

    def test_allow_host_is_passed_to_the_block_only_when_asked_and_only_for_loopback(self):
        fake = os.path.join(self.blocks, "b-page-capture", "scripts", "capture.py")
        write(fake, read(fake).replace("done = []", "done = []\nopen('args.txt', 'w').write(' '.join(a))"))
        r = self.run_script("capture_pages.py", "--blocks-dir", self.blocks)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("--allow-host", read(self.p("args.txt")))
        r = self.run_script("capture_pages.py", "--blocks-dir", self.blocks, "--allow-host", "127.0.0.1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--allow-host 127.0.0.1", read(self.p("args.txt")))
        for host in ("localhost", "10.0.0.1", "example.com"):
            self.assertEqual(self.run_script("capture_pages.py", "--blocks-dir", self.blocks, "--allow-host", host).returncode, 2, host)

    def test_a_loopback_page_with_a_port_is_a_plan_page_but_other_http_pages_are_not(self):
        import plan_schema
        plan = valid_plan()
        visuals = plan["visuals"]
        for url in ("http://127.0.0.1:8000/", "http://127.0.0.1:8123/docs/index.html?x=1"):
            self.assertEqual(plan_schema.page_problems([{"id": "V02", "url": url}], visuals), [], url)
        for url in ("http://127.0.0.1/", "http://127.0.0.1:8/", "http://127.0.0.2:8000/", "http://localhost:8000/", "http://example.com/",
                    "http://127.0.0.1:8000@evil.example/", "http://127.0.0.1:8000.evil.example/", "http://127.0.0.1:80000x/"):
            self.assertTrue(plan_schema.page_problems([{"id": "V02", "url": url}], visuals), url)

    def test_two_ids_that_differ_only_in_capitals_are_refused(self):
        plan = json.loads(read(self.p("saves", "remake_plan.json")))
        plan["pages"].append({"id": "v02", "url": "https://example.com/6"})
        self.put_json("saves/remake_plan.json", plan)
        r = self.run_script("capture_pages.py", "--blocks-dir", self.blocks)
        self.assertEqual(r.returncode, 1)
        self.assertIn("differ only in capital letters", r.stdout + r.stderr)


@unittest.skipUnless(FFMPEG, "ffmpeg and ffprobe are not installed")
class SpecAndVerify(WorkDir):
    def test_make_spec_sets_the_window_from_the_narration(self):
        self.need_ffmpeg()
        H.make_avatar_video(self.p("prior", "narration.mp4"), seconds=12)
        r = self.run_script("make_spec.py", "--narration", "prior/narration.mp4", "--spec", os.path.join(RECIPE, "acceptance.json"),
                            "--out", "work/spec.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SPEC: duration window 11.0 to 13.0 s", r.stdout)
        spec = json.loads(read(self.p("work", "spec.json")))
        win = next(c for c in spec["checks"] if c["type"] == "duration_window")
        self.assertEqual((win["min_s"], win["max_s"]), (11.0, 13.0))
        self.assertEqual(len(spec["checks"]), len(json.loads(read(os.path.join(RECIPE, "acceptance.json")))["checks"]))
        r = self.run_script("make_spec.py", "--narration", "prior/narration.mp4", "--spec", os.path.join(RECIPE, "acceptance.json"),
                            "--out", "../outside/spec.json")
        self.assertNotEqual(r.returncode, 0)

    def test_make_spec_stays_inside_the_hard_window(self):
        self.need_ffmpeg()
        H.make_avatar_video(self.p("prior", "narration.mp4"), seconds=4)
        r = self.run_script("make_spec.py", "--narration", "prior/narration.mp4", "--spec", os.path.join(RECIPE, "acceptance.json"),
                            "--out", "work/spec.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("leaves no window", r.stdout + r.stderr)


class ShapeTolerance(WorkDir):
    """The word window is 15 percent. A recording the person already made (a presenter_clip) fixes the script's
    words, so then, and only then, step 1 may widen it (up to 0.5). The window is written to saves/shape.json,
    the later steps read it from there, and step 5 shows it in verify.json."""

    def setUp(self):
        super().setUp()
        bd = valid_breakdown()
        self.words = len(re.findall(r"[A-Za-z']+", SCRIPT))
        bd["video"]["word_count"] = round(self.words / 1.18)   # the script is about 18 percent longer than the reference
        self.put_json("prior/breakdown.json", bd)
        write(self.p("prior", "script.md"), SCRIPT)

    def shape(self, *extra):
        return self.run_script("check_script_shape.py", "--breakdown", "prior/breakdown.json", "--script", "prior/script.md", *extra)

    def with_clip(self):
        write(self.p("inputs", "presenter_clip", "me.mp4"), "a clip")

    def test_the_default_window_refuses_and_a_wider_one_needs_a_presenter_clip(self):
        r = self.shape()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("give or take 15%", r.stdout)
        r = self.shape("--tolerance", "0.2")                        # no clip: refused outright
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("presenter_clip", r.stdout + r.stderr)
        self.with_clip()
        r = self.shape("--tolerance", "0.2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.shape("--tolerance", "0.6").returncode, 2)
        self.assertEqual(self.shape("--tolerance", "nan").returncode, 2)

    def test_an_empty_clip_folder_or_a_link_is_not_a_clip(self):
        os.makedirs(self.p("inputs", "presenter_clip"))
        self.assertEqual(self.shape("--tolerance", "0.2").returncode, 2)
        os.symlink(self.p("prior", "script.md"), self.p("inputs", "presenter_clip", "me.mp4"))
        self.assertEqual(self.shape("--tolerance", "0.2").returncode, 2)

    def test_the_receipt_records_the_window_in_numbers(self):
        self.with_clip()
        r = self.shape("--tolerance", "0.25", "--receipt", "saves/shape.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        got = json.loads(read(self.p("saves", "shape.json")))
        target = json.loads(read(self.p("prior", "breakdown.json")))["video"]["word_count"]
        self.assertEqual(got, {"check": "shape", "tolerance": 0.25, "words": self.words, "allowed_min": math.ceil(target * 0.75 - 1e-9),
                               "allowed_max": math.floor(target * 1.25 + 1e-9), "presenter_clip": True, "verdict": "PASS"})

    def test_a_failed_check_writes_a_fail_receipt(self):
        r = self.shape("--receipt", "saves/shape.json")
        self.assertEqual(r.returncode, 1)
        got = json.loads(read(self.p("saves", "shape.json")))
        self.assertEqual((got["verdict"], got["tolerance"], got["presenter_clip"]), ("FAIL", 0.15, False))

    def test_a_later_step_reads_the_window_from_the_receipt(self):
        self.with_clip()
        self.assertEqual(self.shape("--tolerance", "0.25", "--receipt", "prior/shape.json").returncode, 0)
        self.assertEqual(self.shape("--tolerance-from", "prior/shape.json").returncode, 0)
        self.assertEqual(self.shape("--tolerance-from", "prior/shape.json", "--tolerance", "0.2").returncode, 2)   # one or the other
        self.put_json("prior/bad.json", {"check": "overlap", "tolerance": 0.25})
        self.assertEqual(self.shape("--tolerance-from", "prior/bad.json").returncode, 2)
        self.put_json("prior/bad.json", {"check": "shape", "tolerance": 0.9})
        self.assertEqual(self.shape("--tolerance-from", "prior/bad.json").returncode, 2)
        self.put_json("prior/bad.json", {"check": "shape", "tolerance": True})
        self.assertEqual(self.shape("--tolerance-from", "prior/bad.json").returncode, 2)
        os.remove(self.p("inputs", "presenter_clip", "me.mp4"))                  # the step has no clip: the widened window is refused
        self.assertEqual(self.shape("--tolerance-from", "prior/shape.json").returncode, 2)


class VerifyWindowAndLimit(WorkDir):
    """verify_outputs.py reads shape.json and overlap.json and refuses a widened check it was not told about."""

    def setUp(self):
        super().setUp()
        self.bd = valid_breakdown()
        write(self.p("prior", "script.md"), SCRIPT)
        self.put_json("prior/breakdown.json", self.bd)
        self.words = len(re.findall(r"[A-Za-z']+", SCRIPT))

    def verify(self):
        r = self.run_script("verify_outputs.py", "--effects-dir", EFFECTS)
        return r, (json.loads(read(self.p("saves", "verify.json"))) if os.path.exists(self.p("saves", "verify.json")) else None)

    def stage(self, tol=0.15, clip=False, limit=6, words=None):
        lo, hi = check_shape_range(self.bd["video"]["word_count"], tol)
        self.put_json("prior/shape.json", {"check": "shape", "tolerance": tol, "words": words or self.words, "allowed_min": lo,
                                           "allowed_max": hi, "presenter_clip": clip, "verdict": "PASS"})
        self.put_json("prior/overlap.json", {"check": "overlap", "limit": limit, "verdict": "PASS"})
        self.put_json("prior/cleanup.json", {"check": "cleanup", "verdict": "PASS"})
        for name in ("breakdown_report.md", "plan.md"):
            write(self.p("prior", name), "# x\n")
        self.put_json("prior/remake_plan.json", valid_plan())
        for name in ("captures.json", "narration_words.json", "comp_receipt.json", "narration.mp4", "reel.mp4"):
            write(self.p("prior", name), "{}")

    def rows(self, report):
        return {r["id"]: r["status"] for r in report["checks"]}

    def test_the_window_and_the_limit_are_recorded_in_verify_json(self):
        self.stage()
        r, report = self.verify()
        rows = self.rows(report)
        self.assertEqual((report["shape_tolerance"], report["overlap_limit"]), (0.15, 6))
        self.assertEqual((rows["script_shape"], rows["shape_receipt"], rows["overlap_limit"]), ("PASS", "PASS", "PASS"))

    def test_an_overlap_limit_other_than_six_fails(self):
        for limit in (7, 12, 50, 5, "6", None, True):
            with self.subTest(limit=limit):
                self.stage(limit=limit)
                r, report = self.verify()
                self.assertEqual(self.rows(report)["overlap_limit"], "FAIL")
                self.assertIn("overlap_limit", r.stdout)
                self.assertEqual(r.returncode, 1)

    def test_a_widened_window_without_a_presenter_clip_fails(self):
        self.stage(tol=0.25, clip=False)
        r, report = self.verify()
        self.assertEqual(self.rows(report)["script_shape"], "FAIL")
        self.assertIn("presenter_clip", r.stdout)

    def test_a_widened_window_with_a_presenter_clip_passes_and_is_recorded(self):
        self.bd["video"]["word_count"] = round(self.words / 1.18)
        self.put_json("prior/breakdown.json", self.bd)
        self.stage(tol=0.25, clip=True)
        r, report = self.verify()
        self.assertEqual(self.rows(report)["script_shape"], "PASS")
        self.assertEqual(report["shape_tolerance"], 0.25)

    def test_a_script_outside_the_recorded_window_fails_even_with_a_receipt_that_says_pass(self):
        self.bd["video"]["word_count"] = round(self.words / 1.18)
        self.put_json("prior/breakdown.json", self.bd)
        self.stage(tol=0.15, clip=False)                     # the script is 18 percent long, the receipt says 15 percent
        r, report = self.verify()
        self.assertEqual(self.rows(report)["script_shape"], "FAIL")

    def test_a_receipt_that_does_not_match_the_script_fails(self):
        self.stage(words=self.words + 5)
        r, report = self.verify()
        self.assertEqual(self.rows(report)["shape_receipt"], "FAIL")

    def test_a_bad_window_in_the_receipt_fails(self):
        for tol in (0.9, 0.0, "0.15", None, True):
            with self.subTest(tol=tol):
                self.stage()
                got = json.loads(read(self.p("prior", "shape.json")))
                got["tolerance"] = tol
                self.put_json("prior/shape.json", got)
                r, report = self.verify()
                self.assertEqual(self.rows(report)["script_shape"], "FAIL")

    def test_a_words_file_whose_times_collapsed_is_refused(self):
        import verify_outputs
        good = [{"text": "w%d" % i, "start": i * 0.5, "end": i * 0.5 + 0.3} for i in range(20)]
        self.assertTrue(verify_outputs.words_ok(good))
        collapsed = good[:10] + [{"text": "x%d" % i, "start": 22.2, "end": 22.4} for i in range(14)]   # what whisper.cpp did with a hint list
        self.assertFalse(verify_outputs.words_ok(collapsed))
        five = good[:10] + [{"text": "x%d" % i, "start": 22.2, "end": 22.4} for i in range(5)]
        self.assertTrue(verify_outputs.words_ok(five))
        self.assertFalse(verify_outputs.words_ok(five + [{"text": "y", "start": 22.2, "end": 22.4}]))

    def test_verify_outputs_no_longer_takes_a_number_on_the_command_line(self):
        r = self.run_script("verify_outputs.py", "--help")
        self.assertNotIn("--shape-tolerance", r.stdout)
        self.assertEqual(self.run_script("verify_outputs.py", "--shape-tolerance", "0.3").returncode, 2)


class StaticChecks(unittest.TestCase):
    def test_the_manifest_has_five_steps_and_no_blocks_key(self):
        m = json.loads(read(os.path.join(RECIPE, "manifest.json")))
        self.assertEqual([s["id"] for s in m["steps"]], ["breakdown_and_script", "plan_and_capture", "narrate", "assemble", "final_checks"])
        self.assertEqual(m["deliverable"], {"kind": "video", "aspect": "9:16", "width": 1080, "height": 1920, "durationSec": {"min": 10, "max": 125}})
        self.assertEqual([i["id"] for i in m["inputs"]][:5], ["reference_reel", "topic", "cta", "presenter", "pages"])
        for s in m["steps"]:
            self.assertNotIn("blocks", s.get("uses", {}), s["id"])
            self.assertTrue(os.path.isfile(os.path.join(RECIPE, s["instructions"])), s["instructions"])
            self.assertTrue(s["saves"] and s["checks"], s["id"])
            self.assertTrue(set(s.get("canAsk", [])) <= {i["id"] for i in m["inputs"]})
        self.assertEqual(m["steps"][2]["uses"]["optionalProviders"], ["heygen"])
        self.assertEqual(m["needs"]["providers"], [])
        ids = [x["id"] for s in m["steps"] for x in s["saves"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_acceptance_check_has_an_id_and_the_spec_is_for_this_recipe(self):
        spec = json.loads(read(os.path.join(RECIPE, "acceptance.json")))
        self.assertEqual(spec["recipe"], "r-reel-remake")
        ids = [c["id"] for c in spec["checks"]]
        self.assertEqual(len(ids), len(set(ids)))
        for want in ("presenter_in_split_visuals", "page_cards_readable", "captions_clear_of_face", "nothing_of_the_reference"):
            self.assertIn(want, ids)
        self.assertTrue({c["type"] for c in spec["checks"]} <= {"dims", "duration_window", "mean_volume", "perceptual", "qa_gate"})

    def test_the_schema_copy_has_not_drifted_from_the_block(self):
        def body(path, common):
            text = read(path)
            return text[text.index("import math"):].replace(common, "COMMON")
        block = body(os.path.join(BLOCKS, "b-reel-breakdown", "scripts", "breakdown_schema.py"), "brb_common")
        mine = body(os.path.join(H.SCRIPTS, "breakdown_schema.py"), "rr_common")
        self.assertEqual(block, mine)

    def test_the_common_file_has_not_drifted_from_the_plan_recipe(self):
        other = os.path.join(os.path.dirname(RECIPE), "r-reel-remake-plan", "scripts", "rp_common.py")
        if not os.path.isfile(other):
            self.skipTest("r-reel-remake-plan is not here")
        strip = lambda t: t[t.index("import json"):].replace("rr_common", "X").replace("rp_common", "X")
        self.assertEqual(strip(read(os.path.join(H.SCRIPTS, "rr_common.py"))), strip(read(other)))

    def test_no_script_or_text_holds_a_private_path_or_a_key(self):
        for base, _dirs, files in os.walk(RECIPE):
            if "__pycache__" in base or base.endswith("test"):
                continue
            for f in files:
                if f.lower().endswith((".jpg", ".png", ".mp4")):     # the sample's sheet and preview: pictures, no text
                    continue
                text = read(os.path.join(base, f))
                self.assertNotRegex(text, r"/Users/|/home/[a-z]|C:\\\\Users", os.path.join(base, f))
                self.assertNotRegex(text, r"(?i)api[_-]?key\s*[:=]\s*['\"][A-Za-z0-9]{12,}", f)

    def test_the_manifest_names_chrome_npm_and_node_where_a_step_needs_them(self):
        steps = {s["id"]: s["uses"]["tools"] for s in json.loads(read(os.path.join(RECIPE, "manifest.json")))["steps"]}
        self.assertIn("chrome", steps["plan_and_capture"])
        for tool in ("chrome", "npm", "node>=22"):
            self.assertIn(tool, steps["assemble"])

    def test_needs_tools_lists_the_same_names_as_the_steps_and_the_pages(self):
        m = json.loads(read(os.path.join(RECIPE, "manifest.json")))
        # CFW compares the names letter for letter, so "node" and "node>=22" would be two tools
        self.assertEqual({t for s in m["steps"] for t in s["uses"]["tools"]}, set(m["needs"]["tools"]))
        for s in m["steps"]:
            page = read(os.path.join(RECIPE, s["instructions"]))
            for tool in ("ffmpeg", "ffprobe"):
                self.assertEqual(tool in s["uses"]["tools"], tool in page, "%s: %s" % (s["id"], tool))

    def test_the_steps_pass_no_order_text_colour_or_font_on_a_command_line(self):
        step4 = read(os.path.join(H.STEPS, "04-assemble.md"))
        for flag in ("--accent", "--paper", "--ink", "--font", "$ACCENT", "$PAPER", "$INK", "$FONT"):
            self.assertNotIn(flag, step4)
        self.assertIn("--theme work/theme.json", step4)
        shared = read(os.path.join(H.STEPS, "_shared.md"))
        self.assertIn("never part of a shell command", shared)
        self.assertIn("work/theme.json", shared)
        self.assertIn("presenter_clip", shared)               # the one allowed widening is stated
        for name in sorted(os.listdir(H.STEPS)):
            text = read(os.path.join(H.STEPS, name))
            self.assertNotRegex(text, r"captures/V[0-9]", name)   # the block writes lower case file names (v02.png)
            if not name.startswith("01-"):                         # only step 1 chooses the window; the later steps read it
                self.assertNotIn("SHAPE_TOL", text, name)

    def test_the_sample_is_small_and_its_receipts_show_the_checks_that_ran(self):
        sample = os.path.join(RECIPE, "examples", "sample-run")
        size = sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(sample) for f in fs)
        self.assertLess(size, 3 * 1024 * 1024)
        for f in sorted(os.listdir(sample)):
            if f.endswith(".json"):
                json.loads(read(os.path.join(sample, f)))
        verify = json.loads(read(os.path.join(sample, "verify.json")))
        self.assertEqual((verify["verdict"], verify["overlap_limit"]), ("PASS", 6))
        self.assertLessEqual(verify["shape_tolerance"], 0.5)
        shape = json.loads(read(os.path.join(sample, "shape.json")))
        self.assertEqual(shape["tolerance"], verify["shape_tolerance"])
        self.assertEqual(json.loads(read(os.path.join(sample, "overlap.json")))["limit"], 6)

    def test_the_sample_inputs_script_takes_the_clip_from_the_caller(self):
        script = os.path.join(RECIPE, "examples", "sample-run", "make-inputs.sh")
        self.assertNotIn("/..", read(script))      # a saved recipe holds no folder above its own
        with tempfile.TemporaryDirectory() as tmp:
            for clip in ([], ["no-such-clip.mp4"]):
                r = subprocess.run(["bash", script, "out", "script.md", *clip], cwd=tmp, capture_output=True, text=True)
                self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
                self.assertIn("Give the clip file after the script file.", r.stderr)
                self.assertEqual(os.listdir(tmp), [])

    def test_the_recipe_has_the_right_files(self):
        for name in ("manifest.json", "SKILL.md", "README.md", "acceptance.json", "LEARNINGS.md"):
            self.assertTrue(os.path.isfile(os.path.join(RECIPE, name)), name)
        for n in ("01-breakdown-and-script.md", "02-plan-and-capture.md", "03-narrate.md", "04-assemble.md", "05-final-checks.md", "_shared.md"):
            self.assertTrue(os.path.isfile(os.path.join(H.STEPS, n)), n)

    def test_the_markdown_has_no_fancy_dashes_and_ascii_diagrams_are_fenced(self):
        for base, _dirs, files in os.walk(RECIPE):
            for f in files:
                if f.endswith(".md"):
                    text = read(os.path.join(base, f))
                    self.assertNotIn("\u2014", text, f)
                    self.assertTrue(text.count("```") % 2 == 0, f)


if __name__ == "__main__":
    unittest.main(verbosity=2)
