"""Tests for the first step, which gets the words of the reel, and for how step 01 reads them.

  python3 -I recipes/r-reels-faceless/test/test_write_script.py -v        (from the repository root)

The script commands come from the step pages and run as argument lists, as a bot runs them: no shell, no network,
no account. Each test is one order in its own temporary run folder. The rules inside `script_note.py` have their
own tests in `blocks/b-script/test/`.
"""
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BLOCKS = ROOT.parent.parent / "blocks"
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
STEP_00, STEP_01 = ((ROOT / "steps" / name).read_text(encoding="utf-8") for name in ("00-write-script.md", "01-voice-over.md"))


def commands(page):
    """The script_note.py commands in the page's text blocks, in the page's order, as argument lists."""
    lines = "".join(re.findall(r"```text\n(.*?)```", page, re.S)).splitlines()
    return [shlex.split(line.replace("$BLOCKS_DIR", BLOCKS.as_posix())) for line in lines if "script_note.py" in line]


# A command added to a page, or taken out of it, stops this file here: give it a name and a test.
SAVE_TYPED, SAVE_ORDER, CHECK, SAVE_GO_AHEAD, ASK, SAVE_YES = commands(STEP_00)
GET_WORDS, SAVE_SECOND_YES, GET_SECOND_WORDS = commands(STEP_01)

BOTS = ("Most people water their plants on the same day every week, and that is what kills them. "
        "A plant does not know what day it is. It only knows if the soil is dry. "
        "So push one finger into the pot, down to the second joint. "
        "If it comes out clean, water slowly until it runs out at the bottom. "
        "If soil sticks to it, walk away and check again after 3 days. "
        "In winter most plants drink less, so the gap gets longer. "
        "Try it on one pot this week and watch the new leaves. "
        "Follow along for one small plant habit every Sunday.")
OWN = "I killed 12 plants before I learned this. *Really.* " + BOTS     # `check` would refuse this from a bot
LONG_TOPIC = " ".join(["A reel about watering plants, for people in small flats with little light."] * 6)
KNOWN = {"says": "Check the soil again after 3 days", "source": "brief"}
FOUND = {"says": "Most plants drink less in winter", "source": "https://www.example.org/winter", "title": "Plants in winter"}


class TheWords(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="faceless words é ' ")
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        self.put("brief.json", {"intent": "A reel about watering plants. Say: check again after 3 days.", "brand": {"name": "Test Brand"}})

    def put(self, name, value):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def get(self, name):
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def is_there(self, name):
        return (self.folder / name).exists()

    def person_types(self, text, into="script"):
        """An answer takes the place of the older one."""
        self.put("inputs/%s/%s.md" % (into, into), text)

    def bot(self, command, code=0):
        """Run one command of a page in the run folder, and return what it printed."""
        done = subprocess.run([sys.executable, "-I", *command[1:]], cwd=self.folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def refused(self, command, why):
        self.assertIn(why, self.bot(command, code=1))

    def write(self, script=BOTS, facts=(KNOWN,)):
        self.put("work/script_draft.json", {"script": script, "facts": list(facts)})
        return self.bot(CHECK)

    def write_and_ask(self, script=BOTS, facts=(KNOWN,)):
        """The step stops with a question that shows the whole script, and with no saves."""
        self.write(script, facts)
        self.bot(ASK)
        question = self.get("needs_input.json")
        self.assertEqual(question["inputId"], "script")
        self.assertIn(script, question["reason"])
        self.assertFalse(self.is_there("saves"))

    def step_00_ends(self, came_from, script):
        """The note holds the words, and no question is left. Step 01 gets it in prior/, with a fresh work/."""
        note = self.get("saves/script_note.json")
        self.assertEqual((note["from"], note["script"]), (came_from, script))
        self.assertFalse(self.is_there("needs_input.json"))
        (self.folder / "saves").rename(self.folder / "prior")
        shutil.rmtree(self.folder / "work", ignore_errors=True)
        return note

    def step_01_reads(self, script, command=GET_WORDS):
        self.bot(command)
        self.assertEqual((self.folder / "work/script.txt").read_text(encoding="utf-8"), script + "\n")

    def test_a_typed_script_is_used_word_for_word(self):
        self.person_types(OWN)
        self.bot(SAVE_TYPED)
        self.step_00_ends("person", OWN)
        self.step_01_reads(OWN)

    def test_the_order_text_can_be_the_script(self):
        self.put("brief.json", {"intent": OWN})
        self.bot(SAVE_ORDER)
        self.step_00_ends("order", OWN)
        self.step_01_reads(OWN)

    def test_a_script_inside_a_longer_request_is_copied_out(self):
        self.put("brief.json", {"intent": "Make a reel with this script, please:\n\n" + OWN})
        copy, command = re.search(r"to `(work/[^`]+)`\. Then `(save [^`]+)`", STEP_00).groups()
        self.put(copy, OWN)
        self.bot(SAVE_TYPED[:2] + shlex.split(command))
        self.step_00_ends("person", OWN)
        self.step_01_reads(OWN)

    def test_with_only_a_topic_the_person_sees_the_script_and_says_yes(self):
        self.write_and_ask(facts=[KNOWN, FOUND])
        self.refused(SAVE_YES, "holds no short answer")
        self.person_types("Yes, looks good!")
        self.bot(SAVE_YES)
        note = self.step_00_ends("written", BOTS)
        self.assertEqual((note["answer"], [page["title"] for page in note["pages"]]), ("Yes, looks good!", ["Plants in winter"]))
        self.step_01_reads(BOTS)

    def test_an_answer_that_says_nothing_leaves_the_question_open(self):
        self.write_and_ask()
        for nothing in ("", "\u2026", "\u2014", "\u200d"):
            self.person_types(nothing)
            self.refused(SAVE_YES, "holds no short answer")
        self.assertTrue(self.is_there("needs_input.json"))
        self.person_types("\u0b86\u0bae\u0bcd")
        self.bot(SAVE_YES)
        self.step_00_ends("written", BOTS)

    def test_go_ahead_skips_the_question_only_when_the_brief_names_every_page(self):
        self.write()
        self.refused(SAVE_GO_AHEAD, "does not say go_ahead")
        self.person_types("show_me", into="script_check")
        self.refused(SAVE_GO_AHEAD, "does not say go_ahead")
        self.person_types("go_ahead", into="script_check")
        self.assertIn("the brief does not name", self.write(facts=[KNOWN, FOUND]))
        self.refused(SAVE_GO_AHEAD, "a page the brief does not name")
        self.assertNotIn("the brief does not name", self.write())
        self.bot(SAVE_GO_AHEAD)
        self.step_00_ends("written", BOTS)
        self.step_01_reads(BOTS)

    def test_a_change_needs_a_new_question_and_a_new_yes(self):
        self.write_and_ask()
        self.person_types("Yes, but start with a question")
        changed = "Do you water your plants on a fixed day? " + BOTS
        self.write(changed)
        self.refused(SAVE_YES, "nobody was asked about this script")
        self.write_and_ask(changed)
        self.refused(SAVE_YES, "still holds the text from before the question")
        self.person_types("yes")
        self.bot(SAVE_YES)
        self.step_00_ends("written", changed)

    def test_the_answer_can_be_their_own_script(self):
        self.write_and_ask()
        self.person_types(OWN)
        self.refused(SAVE_YES, "is their own script")
        self.bot(SAVE_TYPED)
        self.step_00_ends("person", OWN)
        self.step_01_reads(OWN)

    def test_a_short_script_of_their_own_is_made_longer_and_shown(self):
        short = "I killed 12 plants before I learned this. Never water by the calendar."
        self.person_types(short)
        self.refused(SAVE_TYPED, "so it is not a script")
        self.write_and_ask(short + " " + BOTS, [KNOWN, {"says": "12 plants died", "source": "person"}])
        self.person_types("Yes, but drop the first line")
        changed = "Never water by the calendar: it cost me 12 plants. " + BOTS       # their number stays known after the new answer
        self.write_and_ask(changed)
        self.person_types("yes")
        self.bot(SAVE_YES)
        self.step_00_ends("written", changed)

    def test_directions_typed_beside_a_script_in_the_order_are_not_read_out(self):
        self.put("brief.json", {"intent": OWN})
        self.person_types(LONG_TOPIC)
        self.bot(SAVE_ORDER)
        self.step_00_ends("order", OWN)
        self.step_01_reads(OWN)

    def test_a_yes_to_a_script_that_is_gone_is_not_used(self):
        self.write_and_ask()
        self.person_types("yes")
        shutil.rmtree(self.folder / "work")
        self.assertIn("cannot read work/script_checked.json", self.bot(SAVE_YES, code=2))
        self.write()
        self.refused(SAVE_YES, "nobody was asked about this script")

    def test_a_long_topic_is_never_read_out_as_the_script(self):
        self.person_types(LONG_TOPIC)
        self.person_types("go_ahead", into="script_check")
        self.write()
        self.bot(SAVE_GO_AHEAD)
        self.step_00_ends("written", BOTS)
        self.step_01_reads(BOTS)

    def test_a_script_typed_after_step_00_wins_in_step_01(self):
        self.person_types("go_ahead", into="script_check")
        self.write()
        self.bot(SAVE_GO_AHEAD)
        self.step_00_ends("written", BOTS)
        self.person_types(OWN)
        self.step_01_reads(OWN)

    def test_a_second_voice_needs_a_second_yes(self):
        script = BOTS.replace("3 days", "4 days")
        shorter = script.replace("In winter most plants drink less, so the gap gets longer. ", "")
        self.person_types("Watering plants. Say: check again after 4 days.")    # only the note knows this number later on
        self.write_and_ask(script, [{"says": "Check again after 4 days", "source": "person"}])
        self.person_types("yes")
        self.bot(SAVE_YES)
        facts = self.step_00_ends("written", script)["facts"]
        self.step_01_reads(script)
        self.write_and_ask(shorter, facts)
        self.refused(SAVE_SECOND_YES, "still holds the text from before the question")
        self.person_types("yes")
        self.bot(SAVE_SECOND_YES)
        self.assertEqual(self.get("work/script_note.json")["script"], shorter)
        self.assertFalse(self.is_there("needs_input.json") or self.is_there("saves"))
        self.step_01_reads(shorter, GET_SECOND_WORDS)


class TheContract(unittest.TestCase):
    def test_the_bot_writes_the_script_first_and_may_ask_only_about_it(self):
        first = MANIFEST["steps"][0]
        self.assertEqual((first["id"], first["runsOn"], first["canAsk"]), ("write_script", "computer", ["script"]))
        self.assertEqual([save["id"] for save in first["saves"]], ["script_note"])
        self.assertNotIn("server", [step["runsOn"] for step in MANIFEST["steps"]])

    def test_the_weights_add_up_and_every_step_page_exists(self):
        self.assertEqual(sum(step["weight"] for step in MANIFEST["steps"]), 100)
        for step in MANIFEST["steps"]:
            self.assertTrue((ROOT / step["instructions"]).is_file(), step["instructions"])

    def test_the_script_is_optional_and_the_bots_own_is_shown_by_default(self):
        inputs = {item["id"]: item for item in MANIFEST["inputs"]}
        self.assertEqual((inputs["script"]["required"], inputs["script"]["count"]["min"]), (False, 0))
        self.assertEqual([choice["id"] for choice in inputs["script_check"]["choices"]], ["show_me", "go_ahead"])
        self.assertEqual(inputs["script_check"]["default"], "show_me")

    def test_no_page_says_the_person_must_bring_a_script(self):
        must = re.compile(r"`script` \(required|writes? one with (you|the person)|as the `script` input|unsuitable script|Receive `inputs/script/`")
        for path in [ROOT / "SKILL.md", ROOT / "README.md", *(ROOT / "steps").glob("*.md")]:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(must.search(text), path.name)
            if path.parent == ROOT:
                self.assertRegex(text, r"\*\*No script yet\?\*\* Leave ", path.name)
        self.assertIn("No script? Leave this empty", MANIFEST["inputs"][0]["prompt"])


if __name__ == "__main__":
    unittest.main()
