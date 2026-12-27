"""Every recipe template packs as a brand recipe CFW can save. Standard library only.

Run from anywhere:  python3 tests/test_recipes_pack.py
Also collected by pytest (see pytest.ini).
"""
import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECIPES = ROOT / "recipes"
# These two start from a topic: the bot researches and writes the words itself.
BOT_WRITES_THE_WORDS = ("r-reels-faceless", "r-reels-spotlight")
# A path a page writes out, or one that starts with a name the pages set. One with a <blank> or a * is skipped.
WHOLE = r"(?![A-Za-z0-9_./-]*[<*{$])"
PACKED_PATH = re.compile(r"(?<![A-Za-z0-9_./-])((?:blocks/b-|effects/(?:e-|fx/))[A-Za-z0-9_./-]*[A-Za-z0-9_])" + WHOLE)
NAMED_PATH = re.compile(r"\$\{?([A-Z][A-Z0-9_]*)\}?\"?/([A-Za-z0-9_./-]*[A-Za-z0-9_])" + WHOLE)
FOLDER = {"BLOCKS_DIR": "blocks/", "EFFECTS_DIR": "effects/", "RECIPE_DIR": ""}
SHORT_NAME = re.compile(r"(?m)(?:^|[\s;])([A-Z][A-Z0-9_]*)=\"?\$\{?([A-Z][A-Z0-9_]*)\}?\"?/([A-Za-z0-9_./-]*[A-Za-z0-9_])\"?(?=[\s;]|$)")


def paths_named_by(page):
    text, folder = page.read_text(encoding="utf-8"), dict(FOLDER)
    for name, base, rest in SHORT_NAME.findall(text):
        if base in folder and name not in FOLDER:
            folder[name] = folder[base] + rest + "/"
    return sorted(set(PACKED_PATH.findall(text)) | {folder[name] + rest for name, rest in NAMED_PATH.findall(text) if name in folder})


def recipes():
    return sorted(p.name for p in RECIPES.glob("r-*") if p.is_dir())


def load_script():
    spec = importlib.util.spec_from_file_location("pack_recipe", ROOT / "tools" / "pack_recipe.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


class RecipesPack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        script, top = load_script(), Path(cls.tmp.name).resolve()
        cls.packs = {}
        for name in recipes():
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = script.main([str(RECIPES / name), "--name", "my-probe", "--version", "1", "--commit", "a" * 40,
                                    "--out", str(top / name), "--json"])
            cls.packs[name] = code, json.loads(out.getvalue()), top / name

    def test_there_are_recipes_to_pack(self):
        self.assertGreaterEqual(len(self.packs), 13)

    def test_every_recipe_can_be_saved(self):
        for name, (code, got, _) in self.packs.items():
            with self.subTest(recipe=name):
                self.assertEqual(got.get("stopped", []), [])
                self.assertEqual((code, got["ready"], got["problems"]), (0, True, []))

    def test_every_step_runs_on_the_bots_computer(self):
        for name in self.packs:
            manifest = json.loads((RECIPES / name / "manifest.json").read_text(encoding="utf-8"))
            with self.subTest(recipe=name):
                self.assertEqual({step["runsOn"] for step in manifest["steps"]}, {"computer"})

    def test_the_bot_writes_the_words_when_the_person_sent_none(self):
        for name in BOT_WRITES_THE_WORDS:
            manifest = json.loads((RECIPES / name / "manifest.json").read_text(encoding="utf-8"))
            with self.subTest(recipe=name):
                self.assertEqual(manifest["steps"][0]["id"], "write_script")
                self.assertEqual([i["id"] for i in manifest["inputs"] if i["required"]], [], "an order may start from a topic")
                self.assertTrue((self.packs[name][2] / "blocks/b-script/scripts/script_note.py").is_file())

    def test_no_line_may_lead_above_the_pack(self):
        for name, (_, got, _) in self.packs.items():
            with self.subTest(recipe=name):
                self.assertEqual([note for note in got.get("notes", []) if "may go up a folder" in note], [])

    def test_every_file_a_page_names_is_in_the_pack(self):
        for name, (_, _, folder) in self.packs.items():
            pages = [folder / "SKILL.md"] + sorted((folder / "steps").glob("*.md"))
            named = [(page.name, path) for page in pages for path in paths_named_by(page)]
            with self.subTest(recipe=name):
                self.assertTrue(named, "this test reads no path of this recipe")
                self.assertEqual([(page, path) for page, path in named if not (folder / path).exists()], [])

    def test_a_step_that_calls_heygen_may_ask_for_the_ids_it_needs(self):
        # CFW refuses a question for an input that is not in the step's canAsk, and the order is then stuck.
        for name in self.packs:
            manifest = json.loads((RECIPES / name / "manifest.json").read_text(encoding="utf-8"))
            for step in manifest["steps"]:
                uses = step.get("uses", {})
                if "heygen" in sum(uses.get("providers", []), []) + uses.get("optionalProviders", []):
                    with self.subTest(recipe=name, step=step["id"]):
                        self.assertEqual({"avatar_id", "voice_id"} - set(step.get("canAsk", [])), set())


if __name__ == "__main__":
    unittest.main()
