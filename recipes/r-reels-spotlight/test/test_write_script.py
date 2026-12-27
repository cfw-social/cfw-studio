#!/usr/bin/env python3
"""Step 00 as its page says it: the page's own command blocks, run in bash and in zsh.

  python3 -I recipes/r-reels-spotlight/test/test_write_script.py -v

The blocks and the example question are read from steps/00-write-script.md and run in a temporary work folder.
The bot's own part, looking up and writing, is a fixed draft here. No network and no real video: step 00 only
counts the files. Needs the b-script block beside the recipe. A shell that is not installed is skipped by name.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import BLOCKS, RECIPE_DIR, Tmp, load_json, read, write_json, write_text

STEP = "steps/00-write-script.md"
WORDS = ("Most small bakeries plan the bread by hand, and a lot of it ends up in the bin. There is a simpler way. "
         "Write down what you sold today, not what you baked. The app Kalesto shows 3 orders at a glance, and it has "
         "been out since 2019. Look at the same day last week, and bake the smaller number first. Keep that list next "
         "to the oven, because a plan you cannot see is a plan you will not follow.")
FACTS = [{"says": "Kalesto shows 3 orders at a glance", "source": "brief"},
         {"says": "Kalesto came out in 2019", "source": "https://www.example.org/history", "title": "Kalesto history"}]


def blocks(kind, text):
    return re.findall(r"```%s\n(.*?)```" % kind, text, re.S)


def part(number, kind="bash"):
    """The one command block (or JSON block) in part 1, 2 or 3 of the page."""
    found = blocks(kind, read(STEP).split("\n### %d. " % number)[1].split("\n##")[0])
    if len(found) != 1:
        raise AssertionError("part %d of %s holds %d %s blocks, not one" % (number, STEP, len(found), kind))
    return found[0]


class PathsThroughThePage:
    """Every path a bot can take. The two classes below run all of them, one in each shell."""
    shell = None

    def setUp(self):
        super().setUp()
        self.wd = self.path("work folder")
        write_json(self.at("brief.json"), {"intent": "A reel about planning bread. Kalesto shows 3 orders at a glance.", "brand": {"name": "Sample Co"}})
        shutil.copytree(os.path.join(BLOCKS, "b-script"), self.path("my blocks", "b-script"))   # a space the page has to quote
        write_text(self.path("bin", "python3"), "#!/bin/sh\nexec '%s' \"$@\"\n" % sys.executable)   # the Python that runs this test
        os.chmod(self.path("bin", "python3"), 0o755)

    def at(self, rel):
        return os.path.join(self.wd, rel)

    def sh(self, commands, code=0):
        env = {"PATH": self.path("bin") + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.tmp, "LANG": "C.UTF-8",
               "RECIPE_DIR": RECIPE_DIR, "BLOCKS_DIR": self.path("my blocks")}
        r = subprocess.run([shutil.which(self.shell), "-c", commands], cwd=self.wd, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def film(self, name="my clip.mov"):
        write_text(self.at("inputs/talking_head/" + name), "stand-in")

    def draft(self, script=WORDS):
        write_json(self.at("work/script_draft.json"), {"script": script, "facts": FACTS})

    def asked(self):
        return os.path.exists(self.at("needs_input.json"))

    def the_note_holds(self, script):
        note = load_json(self.at("saves/script_note.json"))
        self.assertEqual((note["from"], note["script"]), ("video", script))
        self.assertFalse(self.asked(), "the answered question is still there")
        return note

    def hint_in_step_02(self):
        """What the next step makes of the note, with the commands of the shared page and of step 02."""
        copy = re.search(r"`(cp -R saves/[^`]*)`", read("steps/_shared.md")).group(1)
        self.sh(copy + "\n" + re.search(r"(?m)^python3 .*--write-hint .*$", read("steps/02-transcribe.md")).group(0))
        with open(self.at("work/hint.txt"), encoding="utf-8") as fh:
            return fh.read()

    def test_a_video_needs_only_the_note(self):
        self.film()
        self.sh(part(1))
        self.the_note_holds(None)

    def test_two_videos_are_refused(self):
        self.film("one.mp4")
        self.film("two.mp4")
        self.assertIn("exactly one file, and holds 2", self.sh(part(1), code=1))
        self.assertFalse(os.path.exists(self.at("saves/script_note.json")))

    def test_a_typed_answer_is_not_taken_for_the_video(self):
        self.draft()
        self.sh(part(3))
        write_text(self.at("inputs/talking_head/talking_head.md"), "Make it shorter, and say we have 7 shops")
        self.assertIn("holds text, not a video", self.sh(part(1), code=1))
        self.assertTrue(self.asked())
        self.draft(WORDS + " We use it in 7 shops.")
        added = re.search(r"add `(--person-text inputs/talking_head)` to `check`", read(STEP).replace("\n", " ")).group(1)
        self.sh(part(3).replace("--person-text inputs/cta", "--person-text inputs/cta " + added))
        self.assertIn("7 shops", load_json(self.at("needs_input.json"))["reason"])

    def test_no_video_then_a_script_to_film_then_the_video(self):
        self.assertIn("holds 0", self.sh(part(1), code=1))
        self.draft()
        self.sh(part(3))
        question = load_json(self.at("needs_input.json"))
        self.assertEqual((question["inputId"], question["count"]), ("talking_head", 1))
        self.assertIn(WORDS, question["reason"])
        self.assertIn("Kalesto history (example.org/history)", question["reason"])
        self.assertLessEqual(len(question["reason"]), 1000)
        self.assertEqual(os.listdir(self.at("saves")), [], "a step that asks leaves no saves")
        self.film()
        self.sh(part(1))
        self.assertEqual([p["address"] for p in self.the_note_holds(WORDS)["pages"]], ["example.org/history"])
        self.assertEqual(self.hint_in_step_02(), "Sample Co, Kalesto, 2019")

    def test_the_video_is_enough_when_the_work_folder_is_gone(self):
        self.draft()
        self.sh(part(3))
        shutil.rmtree(self.at("work"))
        self.film()
        self.sh(part(1))
        self.the_note_holds(None)
        self.assertEqual(self.hint_in_step_02(), "Sample Co")

    def test_the_question_for_a_person_with_their_own_words(self):
        self.sh(part(1), code=1)
        write_text(self.at("needs_input.json"), part(2, "json"))
        self.film()
        self.sh(part(1))
        self.the_note_holds(None)

    def test_a_number_with_no_source_is_not_put_to_the_person(self):
        self.draft()
        self.sh(part(3))
        os.remove(self.at("needs_input.json"))
        self.draft(WORDS.replace("3 orders", "40 orders"))
        self.assertIn("no source for: 40.", self.sh(part(3), code=1))
        self.assertFalse(self.asked(), "the older script that passed was asked about instead")

    def test_a_number_in_the_call_to_action_is_known(self):
        self.draft(WORDS + " Follow for 5 baking tips.")
        self.assertIn("no source for: 5.", self.sh(part(3), code=1))
        for name, typed in (("cta.md", "Follow for 5 baking tips"), ("cta.json", '{"text": "Follow for 5 baking tips", "handle": "@sampleco"}')):
            with self.subTest(name):
                shutil.rmtree(self.at("work"))   # the check remembers what the person typed before
                self.draft(WORDS + " Follow for 5 baking tips.")
                write_text(self.at("inputs/cta/" + name), typed)
                self.sh(part(3))
                self.assertTrue(self.asked())
                os.remove(self.at("inputs/cta/" + name))


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class InBash(PathsThroughThePage, Tmp):
    shell = "bash"


@unittest.skipUnless(shutil.which("zsh"), "needs zsh")
class InZsh(PathsThroughThePage, Tmp):
    shell = "zsh"


class PageTest(unittest.TestCase):
    def test_every_command_block_of_the_page_is_run_above(self):
        self.assertEqual(blocks("bash", read(STEP)), [part(1), part(3)])

    def test_the_example_question_is_valid_and_asks_for_the_video(self):
        question = json.loads(part(2, "json"))
        self.assertEqual((sorted(question), question["inputId"], question["count"]), (["count", "inputId", "reason"], "talking_head", 1))
        self.assertNotRegex(question["reason"], r"[/\\_`]", "the person reads this: no paths, no file names")

    def test_the_lengths_in_the_text_are_the_ones_in_the_command(self):
        low, high = re.search(r"--min-words (\d+) --max-words (\d+)", part(3)).groups()
        self.assertIn("%s to %s words" % (low, high), read(STEP))
        window = load_json(os.path.join(RECIPE_DIR, "manifest.json"))["deliverable"]["durationSec"]
        self.assertIn("%(min)d to %(max)d seconds" % window, json.loads(part(2, "json"))["reason"])

    def test_no_page_says_the_person_must_bring_a_video_before_an_order(self):
        old = re.compile(r"(?i)required start input|once it is present|supplied by the order|places? the order with (?:your|their) video"
                         r"|talking_head \(required|`talking_head` \| yes|this is the first step|only `plan_broll` may ask")
        for rel in ["README.md", "SKILL.md"] + ["steps/" + n for n in sorted(os.listdir(os.path.join(RECIPE_DIR, "steps")))]:
            self.assertIsNone(old.search(" ".join(read(rel).split())), rel)
        self.assertIn("| `talking_head` | no |", read("README.md"))
        self.assertIn("- talking_head (optional", read("SKILL.md"))


class ManifestTest(unittest.TestCase):
    def setUp(self):
        manifest = load_json(os.path.join(RECIPE_DIR, "manifest.json"))
        self.steps, self.inputs = manifest["steps"], {i["id"]: i for i in manifest["inputs"]}

    def test_the_first_step_runs_on_the_bots_computer_and_no_step_on_a_server(self):
        first = self.steps[0]
        self.assertEqual((first["id"], first["runsOn"], first["when"], first["instructions"]), ("write_script", "computer", "always", STEP))
        self.assertEqual([s["id"] for s in first["saves"]], ["script_note"])
        self.assertNotIn("server", [s["runsOn"] for s in self.steps])

    def test_who_may_ask_for_what_is_the_same_on_the_shared_page(self):
        self.assertEqual(self.steps[0]["canAsk"], ["talking_head"])
        self.assertEqual({s["id"]: s["canAsk"] for s in self.steps if s.get("canAsk")}, {"write_script": ["talking_head"], "plan_broll": ["broll"]})
        self.assertIn("two steps may ask: `write_script` for `talking_head`, and `plan_broll` for `broll`", read("steps/_shared.md"))

    def test_an_order_can_start_without_the_video(self):
        video = self.inputs["talking_head"]
        self.assertEqual((video["required"], video["count"]), (False, {"min": 0, "max": 1}))
        self.assertEqual(video["neededAt"], "start", "CFW puts an attached video only into an input needed at the start")

    def test_the_weights_add_up_and_every_step_has_its_page(self):
        self.assertEqual(sum(s["weight"] for s in self.steps), 100)
        for s in self.steps:
            self.assertTrue(os.path.isfile(os.path.join(RECIPE_DIR, s["instructions"])), s["id"])


if __name__ == "__main__":
    unittest.main()
