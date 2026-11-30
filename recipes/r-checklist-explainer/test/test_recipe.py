#!/usr/bin/env python3
"""Offline checks for r-checklist-explainer.

  python3 -I recipes/r-checklist-explainer/test/test_recipe.py -v
"""
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPE = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(RECIPE))
SCRIPTS = os.path.join(RECIPE, "scripts")
BLOCKS = os.path.join(ROOT, "blocks")
sys.path.insert(0, SCRIPTS)

import beats  # noqa: E402
import build_fx_recipe  # noqa: E402
import palette_resolve  # noqa: E402
import plan_beats  # noqa: E402
import heygen_inputs  # noqa: E402

BRAND_HEXES = ("0F172A", "F97316", "F1F5F9")
NAVY = ("#0C1842", "#FDFDFC", "#FDA107")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def tree_text():
    parts = []
    for dirpath, dirs, files in os.walk(RECIPE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "test")]
        for name in files:
            if name.endswith((".py", ".md", ".json", ".yaml", ".yml")):
                parts.append(read(os.path.join(dirpath, name)))
    return "\n".join(parts)


class OrderAndFiles(unittest.TestCase):
    def test_beat_order_is_the_required_list(self):
        self.assertEqual(beats.EFFECTS, (
            "progress_list", "glass_widgets", "comment_sheet", "app_card", "studio_split",
            "clone_wall", "limelight", "editor_timeline", "backdrop_words", "follow_button",
        ))
        self.assertTrue(beats.BEATS[5][2])  # clone_wall needs a matte
        self.assertTrue(beats.BEATS[6][2])  # limelight
        self.assertTrue(beats.BEATS[8][2])  # neon words behind the person
        self.assertEqual(beats.BEATS[-1][0], "follow_button")

    def test_manifest_and_steps_name_that_order(self):
        manifest = json.loads(read(os.path.join(RECIPE, "manifest.json")))
        self.assertEqual(manifest["effects"], [
            "e-progress-list", "e-glass-widgets", "e-comment-sheet", "e-app-card", "e-studio-split",
            "e-clone-wall", "e-limelight", "e-editor-timeline", "e-backdrop-words", "e-follow-button",
        ])
        step = read(os.path.join(RECIPE, "steps", "03-plan-beats.md"))
        numbered = [line for line in step.splitlines() if re.match(r"^\d+\. ", line)]
        self.assertEqual([beats.EFFECTS[i] in numbered[i] for i in range(len(beats.EFFECTS))],
                         [True] * len(beats.EFFECTS))

    def test_block_paths_exist(self):
        text = tree_text()
        named = set(re.findall(r"\.\./\.\./blocks/(b-[A-Za-z0-9_-]+)", text))
        self.assertTrue(named)
        for name in named:
            self.assertTrue(os.path.isdir(os.path.join(BLOCKS, name)), name)

    def test_no_brand_hex_and_no_baked_id(self):
        text = tree_text().upper()
        for hx in BRAND_HEXES:
            self.assertNotIn(hx, text)
        self.assertNotRegex(text, "avatarId\"\\s*:\\s*\"[A-Za-z0-9]")

    def test_docs_say_what_a_brand_recipe_supplies_and_that_there_is_no_link(self):
        skill = read(os.path.join(RECIPE, "SKILL.md"))
        self.assertIn("## What a brand recipe supplies", skill)
        self.assertIn("## How a my- recipe uses this template", skill)
        self.assertIn("no mechanism", skill.lower())
        self.assertIn("my-", skill)
        self.assertIn("navy-amber", skill.lower())


class Palette(unittest.TestCase):
    def test_empty_brief_is_navy_amber(self):
        got = palette_resolve.resolve({})
        self.assertEqual((got["bg"], got["fg"], got["accent"]), NAVY)
        self.assertEqual(got["palette"]["name"], "navy-amber")

    def test_brand_bg_fg_accent_overrides_and_primary_is_not_text(self):
        brand = palette_resolve.resolve({"brand": {"palette": {
            "bg": "#102030", "fg": "#F4F1EA", "accent": "#E24A3B"}}})
        self.assertEqual(brand["bg"], "#102030")
        self.assertEqual(brand["fg"], "#F4F1EA")
        self.assertEqual(brand["accent"], "#E24A3B")
        social = palette_resolve.resolve({"brand": {"palette": {"primary": "#112233"}}})
        self.assertEqual(social["accent"], "#112233")
        self.assertEqual(social["fg"], "#FDFDFC")
        self.assertEqual(social["bg"], "#0C1842")


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.old)

    def _narration(self, word="FOCUS"):
        os.makedirs("work")
        with open("work/narration.txt", "w", encoding="utf-8") as fh:
            fh.write("Today we %s the work in ten short beats.\n" % word.lower())

    def test_params_follow_the_files_and_the_effect_rules(self):
        self._narration("later")
        os.makedirs("inputs/word")
        with open("inputs/word/word.txt", "w", encoding="utf-8") as fh:
            fh.write("focus")
        os.makedirs("inputs/end_card")
        os.makedirs("inputs/cta")
        with open("inputs/end_card/end_card.txt", "w", encoding="utf-8") as fh:
            fh.write("Save this")
        with open("inputs/cta/cta.txt", "w", encoding="utf-8") as fh:
            fh.write("See the guide")
        copy = plan_beats.load_copy()
        body = plan_beats.plan(30.0, copy)
        effects = [row["effect"] for row in body["beats"]]
        self.assertEqual(tuple(effects), beats.EFFECTS)
        by = {row["effect"]: row for row in body["beats"]}
        self.assertEqual(by["limelight"]["params"]["word"], "FOCUS")
        self.assertEqual(by["limelight"]["params"]["bg_blur"], 2)
        self.assertEqual(by["backdrop_words"]["params"]["glow"], "glow")
        self.assertEqual(by["glass_widgets"]["params"]["ui_scale"], 1.0)
        self.assertEqual(by["follow_button"]["params"]["label"], "Save this")
        self.assertEqual(by["follow_button"]["params"]["done_label"], "See the guide")
        self.assertTrue(by["clone_wall"]["needs_matte"])
        self.assertEqual(by["follow_button"]["end"], 30.0)

    def test_missing_copy_does_not_invent_a_brand_line(self):
        self._narration("plain")
        body = plan_beats.plan(24.0, plan_beats.load_copy())
        follow = [row for row in body["beats"] if row["effect"] == "follow_button"][0]
        self.assertEqual(follow["params"], {})
        self.assertEqual(body["end_card"], "")
        self.assertEqual(body["cta"], "")

    def test_build_fx_recipe_keeps_order_palette_and_optional_matte(self):
        self._narration("plain")
        body = plan_beats.plan(20.0, plan_beats.load_copy())
        pal = palette_resolve.resolve({})
        recipe = build_fx_recipe.build(body, "prior/talking_head.mp4", "work/voice.wav", pal, "")
        names = [e["name"] for e in recipe["segments"][0]["effects"]]
        self.assertEqual(tuple(names), beats.EFFECTS)
        self.assertNotIn("matte", recipe["segments"][0])
        self.assertEqual(recipe["palette"]["name"], "navy-amber")
        self.assertEqual(recipe["audio"]["voice"], "work/voice.wav")
        with_matte = build_fx_recipe.build(body, "a.mp4", "v.wav", pal, "work/matte.mp4")
        self.assertEqual(with_matte["segments"][0]["matte"], "work/matte.mp4")


class HeygenInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.old)

    def _script(self):
        os.makedirs("inputs/script")
        words = " ".join("word%d" % i for i in range(60))
        with open("inputs/script/script.txt", "w", encoding="utf-8") as fh:
            fh.write(words)

    def test_default_background_is_navy_amber_and_ids_are_parameters(self):
        self._script()
        os.makedirs("inputs/avatar_id")
        os.makedirs("inputs/voice_id")
        with open("inputs/avatar_id/avatar_id.txt", "w", encoding="utf-8") as fh:
            fh.write("avatar-from-the-order")
        with open("inputs/voice_id/voice_id.txt", "w", encoding="utf-8") as fh:
            fh.write("voice-from-the-order")
        self.assertEqual(heygen_inputs.main([]), 0)
        with open("work/heygen.json", encoding="utf-8") as fh:
            got = json.load(fh)
        self.assertEqual(got["background"], "#0C1842")
        self.assertEqual(got["avatar_id"], "avatar-from-the-order")
        self.assertEqual(got["voice_id"], "voice-from-the-order")

    def test_brand_palette_bg_is_the_avatar_background(self):
        self._script()
        with open("brief.json", "w", encoding="utf-8") as fh:
            json.dump({"brand": {"heygen": {"avatarId": "av1", "voiceId": "vo1"},
                                  "palette": {"bg": "#102030", "fg": "#F4F1EA", "accent": "#E24A3B"}}}, fh)
        self.assertEqual(heygen_inputs.main([]), 0)
        with open("work/heygen.json", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["background"], "#102030")

    def test_missing_avatar_asks_and_does_not_invent_one(self):
        self._script()
        os.makedirs("inputs/voice_id")
        with open("inputs/voice_id/voice_id.txt", "w", encoding="utf-8") as fh:
            fh.write("vo1")
        self.assertEqual(heygen_inputs.main([]), 3)
        with open("needs_input.json", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["inputId"], "avatar_id")
        self.assertFalse(os.path.isfile("work/heygen.json"))


if __name__ == "__main__":
    unittest.main()
