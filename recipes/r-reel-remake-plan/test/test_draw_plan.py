#!/usr/bin/env python3
"""Tests for step 3: draw_plan.py, plan_pages.py and plan_look.py. No account, no network beyond this computer.

  python3 -I -m unittest discover -s recipes/r-reel-remake-plan/test -v     (from the repository root)

A stand-in for b-page-capture reads each page over 127.0.0.1 and keeps its HTML, so the tests can read what a browser
would draw. One test uses the real block with a real Chrome; it is skipped, by name, when there is no Chrome.
"""
import errno
import hashlib
import html
import json
import os
import random
import re
import subprocess
import sys
import unittest
from unittest import mock

import helpers as H
from helpers import SCRIPT, WorkDir, deep, read, read_bytes, valid_breakdown, valid_plan, visual, write

import check_plan  # noqa: E402  (path set by helpers)
import draw_plan  # noqa: E402
import plan_look  # noqa: E402
import plan_pages  # noqa: E402
from rp_common import Stop, write_atomic  # noqa: E402

SAMPLE = os.path.join(H.RECIPE, "examples", "sample-run")
BRAND = {"name": "Test brand", "palette": {"bg": "#101820", "fg": "#FFFFFF", "accent": "#FEE715"}}
TEXT = re.compile(r'<p style="(left|right):(-?\d+)px;top:(-?\d+)px;font:(\d+) (\d+)px[^"]*">(.*?)</p>', re.S)


def words_of(page):
    return [html.unescape(m[5]) for m in TEXT.findall(page)]


def pieces_of(page):
    """The texts of each card or line of a page, top to bottom."""
    return [words for words in (words_of(part) for part in page.split("<div ")) if words]


def busy_plan(per_beat):
    """valid_plan() with `per_beat` short visuals in every beat."""
    plan, rows = valid_plan(), []
    for beat, start, end in (("hook", 0.0, 5.0), ("item_1", 5.0, 15.0), ("item_2", 15.0, 25.0), ("close", 25.0, 30.0)):
        step = (end - start) / per_beat
        for n in range(per_beat):
            rows.append(visual(len(rows) + 1, beat, round(start + n * step, 2), round(start + (n + 1) * step, 2)))
    return dict(plan, visuals=rows)


class DrawPlan(WorkDir):
    def setUp(self):
        super().setUp()
        self.blocks = os.path.join(self.outside, "blocks")
        self.block = H.fake_capture_block(self.blocks)
        self.put_json("prior/breakdown.json", valid_breakdown())
        self.put_json("prior/remake_plan.json", valid_plan())
        write(self.p("prior", "script.md"), SCRIPT)
        self.put_json("brief.json", {"intent": "x", "brand": BRAND})

    def mode(self, name):
        write(os.path.join(self.block, "mode.txt"), name)

    def draw(self, *extra, code=0):
        r = self.run_script("draw_plan.py", "--blocks-dir", self.blocks, *extra)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(os.listdir(self.p("work")) if os.path.isdir(self.p("work")) else [], [])      # nothing stays under work/
        return r.stdout + r.stderr

    def html_pages(self):
        count = json.loads(read(self.p("saves", "pages.json")))["count"]
        return [read(os.path.join(self.block, "seen", "page-%d.html" % n)) for n in range(1, count + 1)]

    def test_the_pages_hold_every_word_every_visual_and_the_brand(self):
        self.assertIn("PAGES: ", self.draw())
        pages = self.html_pages()
        first, rest = words_of(pages[0]), [t for page in pages[1:] for t in words_of(page)]
        for text in ("Test brand", "Plan for our reel", "30 s", "The parts", "You film or find", "Your bot makes"):
            self.assertIn(text, first)
        self.assertIn(" ".join(SCRIPT.split()[:9]), " ".join(rest))
        shown = " ".join(rest)
        for paragraph in SCRIPT.split("\n\n"):
            self.assertIn(paragraph, shown)
        self.assertEqual([t for t in rest if t.startswith("Visual ")], ["Visual %d" % n for n in range(1, 7)])
        for part in ("Hook", "Item 1", "Item 2", "Close", "Words on screen at 16 s: giant CAPTIONS", "Label: One, then a name of 2 words",
                     "Effect clip made by your bot: Stamp"):
            self.assertIn(part, rest)
        for page in pages:
            self.assertIn("Plan only. Not a post.", words_of(page))
            self.assertIn("--bg:#101820", page)

    def test_page_1_says_what_the_plan_says(self):
        self.draw()
        name, title, facts, parts, film, make, foot = pieces_of(self.html_pages()[0])
        self.assertEqual((name, title, foot[0]), (["Test brand"], ["Plan for our reel"], "Plan only. Not a post."))
        self.assertEqual(facts, ["30 s", "long", "6", "visuals", "Yes", "presenter"])
        self.assertEqual(parts, ["The parts", "Hook", "0 to 5 s", "Item 1", "5 to 15 s", "Item 2", "15 to 25 s", "Close", "25 to 30 s"])
        self.assertEqual(film, ["You film or find", "Presenter on camera", "4 clips, 20 s", "Other clips you film", "1 clip, 5 s",
                                "Screen recordings or page", "2 clips, 10 s", "pictures"])
        self.assertEqual(make, ["Your bot makes", "Effect clips", "2 pieces, 10 s", "Effects to use: Giant captions, Stamp"])
        bars = re.findall(r'<i style="left:(\d+)px;top:\d+px;width:(\d+)px;height:22px;background:var\(--bar\)', self.html_pages()[0])
        whole = plan_pages.WIDTH - 450
        self.assertEqual([(int(a), int(b)) for a, b in bars], [(200 + round(whole * a / 30), round(whole * b / 30)) for a, b in ((0, 5), (5, 10), (15, 10), (25, 5))])

    def test_the_other_pages_say_what_the_plan_says(self):
        self.draw()
        pieces = [p for page in self.html_pages()[1:] for p in pieces_of(page)]
        self.assertEqual([p for p in pieces if p[0] in ("Hook", "Item 1", "Item 2", "Close")],
                         [["Hook", "0 to 5 s"], ["Item 1", "5 to 15 s"], ["Item 2", "15 to 25 s"], ["Close", "25 to 30 s"]])
        split, screen = "Split screen: presenter and media", "Screen recording or page picture"
        self.assertEqual([p for p in pieces if p[0].startswith("Visual ")], [
            ["Visual 1", "0 to 5 s", split, "Film it yourself", "Words on screen at 1 s: FREE effects"],
            ["Visual 2", "5 to 10 s", split, screen, "Label: One, then a name of 2 words", "Words on screen at 6 s: stamp"],
            ["Visual 3", "10 to 15 s", "Media, full screen", "Effect clip made by your bot: Stamp"],
            ["Visual 4", "15 to 20 s", split, screen, "Label: Two, then a name of 2 words", "Words on screen at 16 s: giant CAPTIONS"],
            ["Visual 5", "20 to 25 s", "Media, full screen", "Effect clip made by your bot: Giant captions"],
            ["Visual 6", "25 to 30 s", "Presenter, full screen", "Film it yourself", "Words on screen at 26 s: LINK in bio"]])

    def test_a_visual_and_its_web_page_have_the_name_the_plan_gives_them(self):
        plan = valid_plan()
        for v, ident in zip(plan["visuals"], ("V02", "V10", "V15", "V20", "V21", "V100")):
            v["id"] = ident
        plan["pages"] = [{"id": "V20", "url": "https://example.com/tool"}, {"id": "price-page", "url": "https://example.com/price"}]
        self.put_json("prior/remake_plan.json", plan)
        self.draw()
        pages = self.html_pages()
        self.assertIn(["Web pages to show", "Visual 20: https://example.com/tool", "price-page: https://example.com/price"], pieces_of(pages[0]))
        self.assertEqual([t for page in pages[1:] for t in words_of(page) if t.startswith("Visual ")], ["Visual %d" % n for n in (2, 10, 15, 20, 21, 100)])

    def test_pages_json_describes_the_saved_pictures(self):
        self.draw()
        doc = json.loads(read(self.p("saves", "pages.json")))
        self.assertEqual((doc["pages_version"], doc["width"], doc["height"], doc["count"]), (1, 1080, 1920, len(doc["pages"])))
        self.assertEqual(sorted(os.listdir(self.p("saves"))), sorted([p["file"] for p in doc["pages"]] + ["pages.json"]))
        for row in doc["pages"]:
            data = read_bytes(self.p("saves", row["file"]))
            self.assertEqual((row["sha256"], row["bytes"]), (hashlib.sha256(data).hexdigest(), len(data)))
        self.assertEqual([v for row in doc["pages"] for v in row["visuals"]], ["V0%d" % n for n in range(1, 7)])

    def test_brand_text_is_shown_and_never_run(self):
        for name in ('<script>alert(1)</script>', '"><img src=x onerror=alert(1)>', "</style><style>body{display:none}", "A\u0000\u202e\nB & C", "", None, 7):
            with self.subTest(name=name):
                self.put_json("brief.json", {"brand": {"name": name}})
                self.draw()
                for page in self.html_pages():
                    self.assertNotRegex(page.lower(), r"<script|<img|onerror=[^&]*>|<style>body\{display")
                    self.assertEqual(page.count("<style>"), 1)
                    self.assertIn("default-src 'none'", page)
                    self.assertNotRegex(page, r"https?://|url\(|@import")
        self.put_json("brief.json", {"brand": {"name": "Smith & <Sons>"}})
        self.draw()
        self.assertIn("Smith & <Sons>", words_of(self.html_pages()[0]))

    def test_a_brief_without_a_brand_or_no_brief_uses_the_plain_set(self):
        for brief in ({}, {"brand": "x"}, {"brand": {"palette": "red"}}, []):
            self.put_json("brief.json", brief)
            self.draw()
            self.assertIn("--bg:%s;" % plan_look.DEFAULT_COLOURS[0], self.html_pages()[0])
        os.remove(self.p("brief.json"))
        self.draw()

    def test_a_very_long_word_is_broken_and_no_letter_is_lost(self):
        long_word = "".join(random.Random(3).choice("abcdefghijklmnopqrstuvwxyzMW") for _ in range(400))
        write(self.p("prior", "script.md"), SCRIPT.replace("title", long_word))
        self.draw()
        self.assertIn(long_word, "".join(t for page in self.html_pages() for t in words_of(page)))

    def test_long_page_addresses_are_shown_in_full(self):
        plan = valid_plan()
        plan["pages"] = [{"id": "V0%d" % n, "url": "https://example.com/%d/" % n + "abcdefghij" * 25} for n in range(1, 7)]
        self.put_json("prior/remake_plan.json", plan)
        self.draw()
        shown = "".join("".join(t.split()) for page in self.html_pages() for t in words_of(page))
        for page in plan["pages"]:
            self.assertIn(page["url"], shown)

    def test_a_plan_with_too_many_visuals_is_refused_not_cut(self):
        self.put_json("prior/remake_plan.json", busy_plan(25))
        out = self.draw(code=1)
        self.assertRegex(out, r"the plan has 100 visuals and needs \d+ pages; this recipe draws at most 12\. Join short visuals")
        self.assertFalse(os.path.exists(self.p("saves")))

    def test_a_shorter_plan_leaves_no_old_page_behind(self):
        self.put_json("prior/remake_plan.json", busy_plan(8))
        self.draw()
        many = json.loads(read(self.p("saves", "pages.json")))["count"]
        self.put_json("prior/remake_plan.json", valid_plan())
        self.draw()
        few = json.loads(read(self.p("saves", "pages.json")))["count"]
        self.assertLess(few, many)
        self.assertEqual(len([n for n in os.listdir(self.p("saves")) if n.endswith(".png")]), few)

    def test_a_failure_leaves_the_last_good_pages_as_they_were(self):
        self.draw()
        before = {n: read_bytes(self.p("saves", n)) for n in os.listdir(self.p("saves"))}
        for mode, code, part in (("fails", 1, "page page-"), ("no chrome", 3, "Chrome or Chromium was not found"), ("small", 1, "page-1 is not 1080x1920"),
                                 ("same", 1, "two pages came out as the same picture")):
            with self.subTest(mode=mode):
                self.mode(mode)
                out = self.draw(code=code)
                self.assertIn(part, out)
                self.assertNotIn("\x1b", out)
                self.assertEqual({n: read_bytes(self.p("saves", n)) for n in os.listdir(self.p("saves"))}, before)

    def test_a_page_that_cannot_be_replaced_costs_no_good_page(self):
        self.put_json("prior/remake_plan.json", busy_plan(8))
        self.draw()
        before = sorted(os.listdir(self.p("saves")))
        for name in before:
            write(self.p("saves", name), "good " + name)
        self.put_json("prior/remake_plan.json", busy_plan(6))

        def open_elsewhere(root, relpath, data):
            if relpath.endswith("page_2.png"):
                raise PermissionError(13, "in use")
            return write_atomic(root, relpath, data)
        with mock.patch.object(draw_plan, "write_atomic", open_elsewhere), self.assertRaises(Stop) as stopped:
            draw_plan.run(["--workdir", self.work, "--blocks-dir", self.blocks])
        self.assertEqual((stopped.exception.code, stopped.exception.msg),
                         (1, "cannot replace saves/page_2.png: close the program that has it open, then draw the pages again"))
        self.assertEqual(sorted(os.listdir(self.p("saves"))), before)
        self.assertEqual([n for n in before if read_bytes(self.p("saves", n)) != b"good " + n.encode()], ["page_1.png"])

    def stopped(self):
        with self.assertRaises(Stop) as stopped:
            draw_plan.run(["--workdir", self.work, "--blocks-dir", self.blocks])
        return stopped.exception.code, stopped.exception.msg

    def test_an_old_page_or_a_page_list_that_is_in_use_gets_the_same_plain_message(self):
        self.put_json("prior/remake_plan.json", busy_plan(8))
        self.draw()
        last = "saves/page_%d.png" % json.loads(read(self.p("saves", "pages.json")))["count"]
        self.put_json("prior/remake_plan.json", valid_plan())
        in_use = PermissionError(13, "in use")
        text = "cannot replace %s: close the program that has it open, then draw the pages again"
        remove = os.remove
        with mock.patch.object(draw_plan.os, "remove", lambda path: (_ for _ in ()).throw(in_use) if path.endswith(os.path.basename(last)) else remove(path)):
            self.assertEqual(self.stopped(), (1, text % last))
        with mock.patch.object(draw_plan, "write_json", self.fails_at("saves/pages.json", in_use, draw_plan.write_json)):
            self.assertEqual(self.stopped(), (1, text % "saves/pages.json"))

    @staticmethod
    def fails_at(name, error, real):
        def write_it(root, relpath, data):
            if relpath == name:
                raise error
            return real(root, relpath, data)
        return write_it

    def test_a_full_disk_and_any_other_reason_are_named(self):
        self.draw()
        for number, text in ((errno.ENOSPC, "cannot write saves/page_2.png: the disk is full. Free some space, then draw the pages again"),
                             (errno.EIO, "cannot write saves/page_2.png: %s" % os.strerror(errno.EIO))):
            with self.subTest(number=number), mock.patch.object(draw_plan, "write_atomic", self.fails_at("saves/page_2.png", OSError(number, os.strerror(number)), write_atomic)):
                self.assertEqual(self.stopped(), (1, text))

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "a read-only folder does not stop this user")
    def test_a_read_only_folder_is_named(self):
        for name in ("saves", "work"):
            with self.subTest(name=name):
                os.makedirs(self.p(name), exist_ok=True)
                os.chmod(self.p(name), 0o555)
                self.addCleanup(os.chmod, self.p(name), 0o755)
                self.assertRegex(self.draw(code=1), r"cannot write %s\S*: the folder is read-only\. Allow writing to it, then draw the pages again" % name)
                os.chmod(self.p(name), 0o755)

    def test_an_old_page_12_does_not_stay(self):
        write(self.p("saves", "page_12.png"), "old")
        self.draw()
        self.assertFalse(os.path.exists(self.p("saves", "page_12.png")))

    def test_a_missing_block_is_exit_3(self):
        r = self.run_script("draw_plan.py", "--blocks-dir", os.path.join(self.outside, "nowhere"))
        self.assertEqual(r.returncode, 3)
        self.assertIn("b-page-capture is missing", r.stderr)

    def test_a_plan_or_script_that_no_longer_passes_its_checks_is_not_drawn(self):
        bad = valid_plan()
        bad["visuals"][2]["effect"] = "e-no-such-effect"
        self.put_json("prior/remake_plan.json", bad)
        self.assertIn("e-no-such-effect", self.draw(code=1))
        self.put_json("prior/remake_plan.json", valid_plan())
        write(self.p("prior", "script.md"), SCRIPT + " " + "more " * 40)
        self.draw(code=1)
        self.assertFalse(os.path.exists(self.p("saves")))

    def test_only_this_computer_is_asked_and_only_for_the_drawn_pages(self):
        self.draw()
        calls = json.loads(read(os.path.join(self.block, "seen", "calls.json")))
        for page in calls["pages"]:
            self.assertRegex(page["url"], r"^http://127\.0\.0\.1:\d+/page-\d+\.html$")
        args = dict(zip(calls["args"][::2], calls["args"][1::2]))
        self.assertEqual((args["--allow-host"], args["--width"], args["--height"], args["--scale"]), ("127.0.0.1", "1080", "1920", "1"))

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_a_link_in_the_place_of_a_page_is_refused(self):
        target = os.path.join(self.outside, "victim.txt")
        write(target, "original")
        for name in ("page_1.png", "page_12.png", "pages.json"):
            os.makedirs(self.p("saves"), exist_ok=True)
            os.symlink(target, self.p("saves", name))
            self.assertIn("link is refused", self.draw(code=2))
            self.assertEqual(read(target), "original")
            os.remove(self.p("saves", name))

    def test_a_real_chrome_draws_the_sample_plan(self):
        for name in ("breakdown.json", "remake_plan.json", "script.md"):
            write(self.p("prior", name), read(os.path.join(SAMPLE, name)))
        r = self.run_script("draw_plan.py")
        if r.returncode == 3:
            self.skipTest("no Chrome or Chromium here")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(read(self.p("saves", "pages.json")))
        self.assertEqual(doc["count"], len([n for n in os.listdir(SAMPLE) if re.fullmatch(r"page_\d+\.png", n)]))
        self.need_ffmpeg()
        for row in doc["pages"]:
            r = subprocess.run([sys.executable, "-I", os.path.join(H.BLOCKS, "b-qa-gate", "check.py"), "--kind", "image", "--spec",
                                os.path.join(H.RECIPE, "acceptance.json"), "--input", "saves/" + row["file"], "--out", "work/qa.json"],
                               cwd=self.work, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 4, r.stdout + r.stderr)                  # measured and passed; the looks are the bot's


class Layout(unittest.TestCase):
    def pages(self, plan, script=SCRIPT, name="Test brand"):
        return plan_pages.lay_out(plan, script.split("\n\n"), name)

    def assert_fits(self, pages):
        for page in pages:
            below = 0
            for top, piece in page:
                self.assertGreaterEqual(top, below)
                below = top + piece.height
                self.assertLessEqual(below, 1824)                                   # the line at the foot starts at 1836
                for side, x, _y, weight, size, text in TEXT.findall("".join(piece.html)):
                    room = plan_pages.WIDTH - int(x)
                    self.assertLessEqual(plan_pages.width_of(html.unescape(text), int(size), weight == "700"), room + 0.01, text)

    def test_every_plan_fits_its_pages_and_loses_nothing(self):
        rng = random.Random(11)
        effects = sorted(n for n in os.listdir(H.EFFECTS) if n.startswith("e-"))
        for case in range(150):
            plan = busy_plan(rng.randint(1, 9))
            paragraphs = []
            for _ in range(4):
                paragraphs.append(" ".join("".join(rng.choice("abcdefghijklmnopqrstuvwxyzABCMWäß汉🙂'-.,") for _ in range(rng.choice((1, 3, 6, 9, 14, 60))))
                                           for _ in range(rng.randint(1, 90))))
            for v in plan["visuals"]:
                v["media_source"] = rng.choice(sorted(plan_pages.MEDIA))
                v["shot_type"] = rng.choice(sorted(plan_pages.SHOTS))
                v["effect"] = rng.choice(effects + [None] * 20)
                v["label"] = rng.choice((None, {"ordinal": "Ten", "name_words": rng.randint(1, 9)}))
                v["caption_cues"] = [{"t": v["start_s"], "words": ["W" * rng.randint(1, 60)] * rng.randint(1, 3), "pill": None} for _ in range(rng.randint(0, 4))]
            with self.subTest(case=case):
                pages = self.pages(plan, "\n\n".join(paragraphs), "M" * rng.randint(0, 200))
                self.assert_fits(pages)
                self.assertEqual([p.visual for page in pages for _t, p in page if p.visual], [v["id"] for v in plan["visuals"]])
                spoken = ["".join(p.html) for page in pages for _t, p in page if p.part and not p.visual and "--onaccent" not in "".join(p.html)]
                shown = "".join("".join(html.unescape(m[5]).split()) for piece in spoken for m in TEXT.findall(piece))
                self.assertTrue(shown == "".join("".join(p.split()) for p in paragraphs), "a letter of the script was lost")

    def test_every_kind_of_visual_is_counted_on_page_1(self):
        for shot in plan_pages.SHOTS:
            for media in plan_pages.MEDIA:
                plan = dict(valid_plan(), visuals=[visual(1, "hook", 0.0, 30.0, shot_type=shot, media_source=media)])
                page = "".join("".join(p.html) for p in plan_pages.overview(plan, ""))
                self.assertRegex(page, r">1 (clip|piece), 30 s<", (shot, media))
                self.assertEqual("Presenter on camera" in page, "presenter" in shot, (shot, media))

    def test_page_1_and_plan_md_count_the_same_things_to_make(self):
        made = {"graphic_card": "Cards", "illustration": "Drawings", "effect_sample": "Effect clips"}
        for shot in plan_pages.SHOTS:
            for media in plan_pages.MEDIA:
                want = made.get(media)
                if media == "none" and "presenter" not in shot:                      # nothing is filmed or found, so the bot makes the picture
                    want = "Drawings" if shot == "illustration_only" else "Cards"
                plan = dict(valid_plan(), visuals=[visual(1, "hook", 0.0, 30.0, shot_type=shot, media_source=media)])
                cards = [words_of("".join(p.html)) for p in plan_pages.overview(plan, "")]
                page = [card[1:] for card in cards if card[0] == "Your bot makes"]
                build = check_plan.plan_md(plan).split("## Build list\n\n")[1].split("\n\n")[0].splitlines()
                with self.subTest(shot=shot, media=media):
                    self.assertEqual(page, [[want, "1 piece, 30 s"]] if want else [])
                    self.assertEqual(build, ["- %s: %s" % (n, "V01" if n == want else "none") for n in ("Cards", "Drawings", "Effect clips", "effects")])

    def test_a_part_that_runs_over_starts_the_next_page_with_its_name(self):
        pages = self.pages(busy_plan(9))
        for before, after in zip(pages[1:], pages[2:]):
            part = after[0][1].part
            self.assertIsNotNone(part)
            text = html.unescape("".join(after[0][1].html))
            self.assertEqual("(continued)" in text, before[-1][1].part == part)

    def test_drawings_exist_for_every_kind_of_shot_and_media(self):
        for shot in plan_pages.SHOTS:
            for media in plan_pages.MEDIA:
                drawing = plan_look.sketch({"shot_type": shot, "media_source": media})
                self.assertTrue(drawing.startswith("<svg") and drawing.endswith("</svg>"))
                self.assertNotIn("%", drawing)

    def test_the_labels_cover_exactly_what_the_plan_may_hold(self):
        import breakdown_schema
        import plan_schema
        self.assertEqual(set(plan_pages.SHOTS), set(breakdown_schema.SHOT_TYPES))
        self.assertEqual(set(plan_pages.MEDIA), set(plan_schema.MEDIA_SOURCES))


class Look(unittest.TestCase):
    def test_a_palette_that_is_missing_or_hard_to_read_gives_the_plain_set(self):
        for palette in (None, {}, "x", {"bg": "#000000"}, {"bg": "#777777", "fg": "#888888", "accent": "#FF0000"}, {"bg": "red", "fg": "#FFFFFF", "accent": "#FF0000"},
                        {"bg": "#FFFFFF;}", "fg": "#000000", "accent": "#FF0000"}, {"bg": 1, "fg": 2, "accent": 3}):
            self.assertEqual(plan_look.colours({"palette": palette})["bg"], plan_look.DEFAULT_COLOURS[0], palette)
        self.assertEqual(plan_look.colours({"palette": {"bg": "#777777", "fg": "#888888", "accent": "#FF0000"}})["accent"], "#FF0000")

    def test_the_bars_of_page_1_can_be_seen_on_every_palette(self):
        page = "".join("".join(p.html) for p in plan_pages.overview(valid_plan(), ""))
        (track, bar), = set(zip(*[iter(re.findall(r"height:22px;background:var\(--(\w+)\)", page))] * 2))
        rng = random.Random(9)
        some = (lambda: rng.randrange(0x1000000), lambda: rng.randrange(256) * 0x010101, lambda: sum(rng.randrange(80) << s for s in (0, 8, 16)))
        palettes = [{"bg": "#FFFFFF", "fg": "#000000", "accent": "#CCCCCC"}, {"primary": "#0F172A", "accent": "#334155"}]      # both were unseen once
        for n in range(24000):
            keys = ("accent",) if n % 4 == 0 else ("bg", "fg", "accent")
            palettes.append({k: "#%06x" % some[n % 3]() for k in keys})
        bad = [p for p in palettes for c in [plan_look.colours({"palette": p})] if plan_look.contrast(c[bar], c[track]) < 3]
        self.assertEqual((len(bad), bad[:3]), (0, []))

    def test_a_bar_keeps_the_brand_colour_when_it_can_be_seen(self):
        for palette in ({}, {"bg": "#101820", "fg": "#FFFFFF", "accent": "#FEE715"}, {"bg": "#FFFFFF", "fg": "#111111", "accent": "#0055FF"}):
            c = plan_look.colours({"palette": palette})
            self.assertEqual((c["bar"], c["track"]), (c["accent"], c["line"]), palette)

    def test_text_can_be_read_on_every_palette_that_is_used(self):
        rng = random.Random(5)
        for _ in range(3000):
            palette = {k: "#%06x" % rng.choice((rng.randrange(0x1000000), 0, 0xFFFFFF)) for k in ("bg", "fg", "accent")}
            c = plan_look.colours({"palette": palette})
            for front, back in (("fg", "bg"), ("fg", "card"), ("muted", "card"), ("muted", "bg"), ("onaccent", "accent")):
                self.assertGreaterEqual(plan_look.contrast(c[front], c[back]), 4.49, (palette, front, back))
            self.assertGreaterEqual(plan_look.contrast(c["accent"], c["bg"]), 1.59, palette)
            self.assertGreaterEqual(sum(v * s for v, s in zip(plan_look.rgb(c["bg"]), (0.299, 0.587, 0.114))), 22, palette)

    def test_a_brand_with_no_background_or_text_colour_keeps_its_accent_on_the_plain_set(self):
        bg, fg, _orange = plan_look.DEFAULT_COLOURS
        c = plan_look.colours({"palette": {"primary": "#0055FF", "secondary": "#00AA88", "accent": "#FFCC00"}})     # what a CFW style preset sends
        self.assertEqual((c["bg"], c["fg"], c["accent"]), (bg, fg, "#FFCC00"))
        self.assertEqual(plan_look.colours({"palette": {"accent": bg}})["accent"], fg)                              # it could not be seen
        c = plan_look.colours({"palette": {"bg": "#FFFFFF", "fg": "#111111"}})
        self.assertEqual((c["bg"], c["fg"], c["accent"]), ("#FFFFFF", "#111111", "#111111"))

    def test_other_names_for_the_same_colours_work(self):
        c = plan_look.colours({"palette": {"background": "ffffff", "text": "#111111", "primary": "#0055ff"}})
        self.assertEqual((c["bg"], c["fg"], c["accent"]), ("#FFFFFF", "#111111", "#0055FF"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
