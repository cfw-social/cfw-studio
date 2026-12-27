"""tools/pack_recipe.py packs a recipe the way CFW takes it, and stops when it would have to guess.

Standard library only. It writes to temporary folders, never into this repository.

Run from anywhere:  python3 tests/test_pack_recipe.py
Also collected by pytest (see pytest.ini).
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "pack_recipe.py"
COMMIT = "a" * 40
POSIX = os.name != "nt"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pack_recipe = load("pack_recipe")
build_index = load("build_index")


def run(*argv):
    """Run the script in this process: (exit code, what it printed, what it printed as errors)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pack_recipe.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def run_json(*argv):
    code, out, _ = run(*argv, "--json")
    return code, json.loads(out)


def write(path, text, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    if mode is not None:
        os.chmod(path, mode)


def tree_of(folder):
    """{path: sha256} for every file under a folder."""
    found = {}
    for here, _, names in os.walk(folder):
        for name in names:
            path = Path(here) / name
            found[path.relative_to(folder).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


# ---------------------------------------------------------------------------
# A small stand-in for this repository
# ---------------------------------------------------------------------------

MANIFEST = {
    "manifestFormat": 1, "recipe": "r-demo", "recipeVersion": "2026.1.1", "label": "Demo",
    "deliverable": {"kind": "image", "aspect": "1:1", "width": 1080, "height": 1080},
    "needs": {"os": ["macos"], "engines": ["codex"], "tools": ["python3"], "providers": []},
    "inputs": [{"id": "topic", "label": "Topic", "kinds": ["text"], "required": True,
                "count": {"min": 1, "max": 1}, "neededAt": "start"}],
    "steps": [{"id": "make", "label": "Make", "weight": 100, "runsOn": "computer", "uses": {"tools": ["python3"]},
               "when": "always", "instructions": "steps/01-make.md",
               "saves": [{"id": "image", "kind": "image", "preview": True}]}],
}
STEP = """Run `python3 ../../blocks/b-one/run.py` with the look `e-glow`.

BLOCKS_DIR="$RECIPE_DIR/../../blocks"
EFFECTS_DIR="$RECIPE_DIR/../../effects"

Read no file outside the work folder and `$RECIPE_DIR/../..`.
"""
MAKE_PY = """import os
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCKS = os.path.join(HERE, "..", "..", "..", "blocks")
OWN = os.path.join(HERE, "..", "steps")
RECIPE = Path(__file__).resolve().parent.parent
"""
TOOL_PY = """import os

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "effects", "fx")
"""
PACKED = sorted([
    "README.md", "SKILL.md", "STUDIO-LICENSE", "manifest.json", "scripts/make.py", "steps/01-make.md", "tool.py",
    "blocks/b-one/README.md", "blocks/b-one/run.py", "blocks/b-two/README.md",
    "effects/e-glow/effect.json", "effects/fx/__init__.py", "effects/presets/soft.json",
    "effects/scripts/download_models.sh", "effects/requirements.txt", "effects/README.md", "effects/LICENSE",
])


def make_studio(top):
    """One recipe, three blocks, two effects and the shared effects files. Returns (root, recipe folder)."""
    root = top / "studio"
    write(root / "LICENSE", "MIT\n")
    write(root / "blocks/b-one/README.md", "Use `../../blocks/b-one/run.py`. It needs `../b-two`.\n")
    write(root / "blocks/b-one/run.py", "print('one')\n", 0o755)
    write(root / "blocks/b-one/test/test_one.py", "assert True\n")
    write(root / "blocks/b-two/README.md", "Two.\n")
    write(root / "blocks/b-spare/README.md", "Spare.\n")
    write(root / "effects/e-glow/effect.json", "{}\n")
    write(root / "effects/e-spare/effect.json", "{}\n")
    write(root / "effects/fx/__init__.py", "")
    write(root / "effects/fx/__pycache__/x.pyc", "left behind by a tool")
    write(root / "effects/presets/soft.json", "{}\n")
    write(root / "effects/scripts/download_models.sh", "#!/bin/sh\n", 0o755)
    write(root / "effects/requirements.txt", "pillow\n")
    write(root / "effects/README.md", "Effects.\n")
    write(root / "effects/LICENSE", "MIT\n")
    recipe = root / "recipes" / "r-demo"
    write(recipe / "manifest.json", json.dumps(MANIFEST, indent=2) + "\n")
    write(recipe / "SKILL.md", "---\nname: r-demo\ndescription: Demo.\n---\n")
    write(recipe / "README.md", "See [the design](../../docs/DESIGN.md) and [a sister recipe](../r-other/).\n")
    write(recipe / "steps/01-make.md", STEP)
    write(recipe / "scripts/make.py", MAKE_PY)
    write(recipe / "tool.py", TOOL_PY)
    write(recipe / "test/test_demo.py", "assert True\n")
    return root, recipe


class Studio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.root, self.recipe = make_studio(self.top)
        self.out = self.top / "packed"

    def pack(self, *more, recipe=None, name="my-demo", version="1", out=None):
        return run_json(recipe or self.recipe, "--root", self.root, "--name", name, "--version", version,
                        "--out", out or self.out, "--commit", COMMIT, *more)

    def stops(self, *more, **how):
        """Pack must stop, and write nothing. Returns the lines it stopped on."""
        code, got = self.pack(*more, **how)
        self.assertEqual((code, got["ready"]), (2, False), got)
        self.assertFalse((how.get("out") or self.out).exists(), "it stopped, but it wrote the folder")
        self.assertTrue(got["stopped"])
        return got["stopped"]

    def packs(self, files, *more):
        """Pack a fresh stand-in repository with these files added: (exit code, the report, the packed folder)."""
        self.count = getattr(self, "count", 0) + 1
        top = self.top / ("case%d" % self.count)
        root, recipe = make_studio(top)
        for rel, text in files.items():
            write(recipe / rel, text)
        code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1", "--out", top / "packed",
                             "--commit", COMMIT, *more)
        return code, got, top / "packed"

    def must_stop(self, rel, text, why):
        code, got, out = self.packs({rel: text})
        self.assertEqual(code, 2, got)
        self.assertFalse(out.exists(), "it stopped, but it wrote the folder")
        mine = [line for line in got["stopped"] if line.startswith(rel)]
        self.assertTrue(any(why in line for line in mine), got["stopped"])


# ---------------------------------------------------------------------------
# What a pack holds
# ---------------------------------------------------------------------------

class Packing(Studio):
    def test_it_copies_the_recipe_its_blocks_its_effects_and_the_shared_code(self):
        before = tree_of(self.root)
        code, got = self.pack()
        self.assertEqual((code, got["ready"], got["problems"]), (0, True, []))
        self.assertEqual(sorted(f["path"] for f in got["files"]), PACKED)
        self.assertEqual(got["uses"], {"blocks": ["b-one", "b-two"], "effects": ["e-glow"]})
        self.assertEqual(got["leftOut"], ["test/", "blocks/b-one/test/"])
        self.assertEqual(got["cameFrom"], {"kind": "template", "name": "r-demo", "commit": COMMIT})
        self.assertEqual((got["recipe"], got["recipeVersion"], got["postKind"]), ("my-demo", "1", "image or carousel"))
        self.assertEqual(tree_of(self.root), before, "packing changed the repository")

    def test_the_list_it_prints_is_the_folder_it_wrote(self):
        _, got = self.pack()
        for entry in got["files"]:
            self.assertEqual(set(entry), {"path", "sha256", "mode"})  # the exact shape CFW takes
            self.assertIn(entry["mode"], (420, 493))
        self.assertEqual({f["path"]: f["sha256"] for f in got["files"]}, tree_of(self.out))
        self.assertEqual(got["totalBytes"], sum(got["sizes"].values()))
        self.assertEqual(got["sizes"]["blocks/b-one/run.py"], len("print('one')\n"))

    @unittest.skipUnless(POSIX, "Windows has no executable bit")
    def test_it_keeps_which_files_can_run(self):
        _, got = self.pack()
        modes = {f["path"]: f["mode"] for f in got["files"]}
        self.assertEqual({p for p, m in modes.items() if m == 493},
                         {"blocks/b-one/run.py", "effects/scripts/download_models.sh"})
        self.assertTrue(os.access(self.out / "blocks/b-one/run.py", os.X_OK))
        self.assertFalse(os.access(self.out / "manifest.json", os.X_OK))

    def test_it_sets_the_name_and_version_and_keeps_the_rest_of_the_manifest(self):
        self.pack(name="my-weekly-tips", version="7")
        saved = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, dict(MANIFEST, recipe="my-weekly-tips", recipeVersion="7"))

    def test_it_changes_the_path_forms_it_knows(self):
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / "steps/01-make.md").read_text(encoding="utf-8"),
                         "Run `python3 ./blocks/b-one/run.py` with the look `e-glow`.\n\n"
                         'BLOCKS_DIR="$RECIPE_DIR/blocks"\nEFFECTS_DIR="$RECIPE_DIR/effects"\n\n'
                         'Read no file outside the work folder and `$RECIPE_DIR`.\n')
        self.assertEqual((self.out / "scripts/make.py").read_text(encoding="utf-8"),
                         MAKE_PY.replace('"..", "..", "..", "blocks"', '"..", "blocks"'))
        self.assertEqual((self.out / "tool.py").read_text(encoding="utf-8"),
                         TOOL_PY.replace('"..", "..", "effects"', '"effects"'))
        self.assertEqual((self.out / "blocks/b-one/README.md").read_text(encoding="utf-8"),
                         "Use `./blocks/b-one/run.py`. It needs `../b-two`.\n")
        self.assertEqual(got["pathsChanged"], 7)
        # Each changed path now points at something that is in the pack.
        self.assertTrue((self.out / "scripts" / ".." / "blocks" / "b-one" / "run.py").is_file())
        self.assertTrue((self.out / "effects" / "fx").is_dir())
        self.assertTrue((self.out / "blocks" / "b-one" / ".." / "b-two").is_dir())

    def test_the_plain_report_has_what_a_bot_sends(self):
        code, out, err = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1",
                             "--out", self.out, "--commit", COMMIT)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Recipe my-demo, version 1.", out)
        self.assertIn("  recipe: my-demo   recipeVersion: 1", out)
        self.assertIn("  postKind: image or carousel", out)
        self.assertIn('  uses: {"blocks": ["b-one", "b-two"], "effects": ["e-glow"]}', out)
        self.assertIn('  cameFrom: {"kind": "template", "name": "r-demo", "commit": "%s"}' % COMMIT, out)
        sha = hashlib.sha256((self.out / "SKILL.md").read_bytes()).hexdigest()
        self.assertRegex(out, r"(?m)^  %s +\d+ 420 SKILL\.md$" % sha)
        self.assertIn("Left out (2): test/, blocks/b-one/test/", out)
        self.assertIn("What CFW checks that this script does not:", out)
        self.assertTrue(out.rstrip().endswith("READY for check_recipe_save. CFW has the last word."))

    def test_the_plain_report_says_not_ready_and_why(self):
        bad = json.loads(json.dumps(MANIFEST))
        bad["steps"][0]["runsOn"] = "server"
        write(self.recipe / "manifest.json", json.dumps(bad, indent=2))
        code, out, _ = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1", "--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("NOT READY. CFW would refuse this (1):", out)
        self.assertNotIn("READY for check_recipe_save", out)
        self.assertIn("--check", out.rstrip().splitlines()[-1])

    def test_links_to_pages_of_the_repository_stay_and_are_counted(self):
        _, got = self.pack()
        self.assertEqual((self.out / "README.md").read_bytes(), (self.recipe / "README.md").read_bytes())
        said = "2 link(s) to pages of this repository were left as they are: README.md:1. Those pages are not in the packed recipe."
        self.assertIn(said, got["notes"])

    def test_every_page_of_a_copied_block_gets_its_paths_changed(self):
        pages = ("SKILL.md", "README.md", "docs/more.md")
        for page in pages:
            write(self.root / "blocks/b-one" / page, "Run `python3 ../../blocks/b-one/run.py` with `$RECIPE_DIR/../../blocks/b-two`.\n")
        code, got = self.pack()
        self.assertEqual((code, got["ready"]), (0, True), got)
        for page in pages:
            with self.subTest(page=page):
                self.assertEqual((self.out / "blocks/b-one" / page).read_text(encoding="utf-8"),
                                 "Run `python3 ./blocks/b-one/run.py` with `$RECIPE_DIR/blocks/b-two`.\n")

    def test_code_inside_a_copied_block_is_never_changed(self):
        write(self.root / "blocks/b-one/run.py",
              'HERE = __file__\nOTHER = "../../blocks/b-two/x"\nUP = os.path.join(HERE, "..", "..", "x")\n')
        code, _ = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / "blocks/b-one/run.py").read_bytes(), (self.root / "blocks/b-one/run.py").read_bytes())

    def test_a_copied_blocks_page_keeps_a_path_to_something_that_is_not_here(self):
        write(self.root / "blocks/b-one/README.md",
              "Use `../../blocks/b-one/run.py` and `../../effects/fx/`. "
              "An old note names `../../blocks/b-gone/run.py` and `../../effects/e-gone/`.\n")
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / "blocks/b-one/README.md").read_text(encoding="utf-8"),
                         "Use `./blocks/b-one/run.py` and `./effects/fx/`. "
                         "An old note names `../../blocks/b-gone/run.py` and `../../effects/e-gone/`.\n")
        self.assertEqual(got["uses"], {"blocks": ["b-one"], "effects": ["e-glow"]})
        self.assertTrue(any(note.startswith("4 link(s)") and "are: README.md:1, blocks/b-one/README.md:1. " in note
                            for note in got["notes"]), got["notes"])

    def test_a_file_that_is_not_text_is_copied_as_it_is(self):
        data = b"\x89PNG\x00../../blocks/b-spare\xff"
        write(self.recipe / "assets/card.png", data)
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / "assets/card.png").read_bytes(), data)
        self.assertNotIn("b-spare", got["uses"]["blocks"])

    def test_more_blocks_and_effects_can_be_asked_for(self):
        code, got = self.pack("--block", "b-spare", "--effect", "e-spare")
        self.assertEqual(code, 0)
        self.assertEqual(got["uses"], {"blocks": ["b-one", "b-spare", "b-two"], "effects": ["e-glow", "e-spare"]})
        self.assertTrue((self.out / "effects/e-spare/effect.json").is_file())

    def test_all_effects(self):
        _, got = self.pack("--all-effects")
        self.assertEqual(got["uses"]["effects"], ["e-glow", "e-spare"])

    def test_a_recipe_with_no_effect_gets_no_effects_folder(self):
        write(self.recipe / "steps/01-make.md", "Run `python3 ../../blocks/b-one/run.py`.\n")
        (self.recipe / "tool.py").unlink()
        code, got = self.pack()
        self.assertEqual((code, got["uses"]["effects"]), (0, []))
        self.assertFalse((self.out / "effects").exists())

    def test_a_block_named_in_an_old_style_manifest_is_copied(self):
        old = json.loads(json.dumps(MANIFEST))
        old["steps"][0]["uses"] = ["b-spare"]
        write(self.recipe / "manifest.json", json.dumps(old, indent=2))
        code, got = self.pack()
        self.assertEqual(code, 1, "the old manifest shape is packed, and reported as one CFW would refuse")
        self.assertIn("b-spare", got["uses"]["blocks"])
        self.assertTrue(any("steps[0].uses" in p for p in got["problems"]), got["problems"])

    def test_your_own_copy_outside_the_repository_packs_too(self):
        mine = self.top / "mine"
        for rel in tree_of(self.recipe):
            write(mine / rel, (self.recipe / rel).read_bytes())
        code, got = self.pack(recipe=mine)
        self.assertEqual((code, got["cameFrom"]["name"]), (0, "r-demo"))
        code, got = self.pack("--from", "r-carousel", recipe=mine, out=self.top / "again")
        self.assertEqual((code, got["cameFrom"]["name"]), (0, "r-carousel"))


# ---------------------------------------------------------------------------
# When it stops
# ---------------------------------------------------------------------------

class Stopping(Studio):
    def test_a_path_it_does_not_know_stops_it_with_the_file_and_the_line(self):
        cases = [
            ("steps/01-make.md", "cat ../../../notes.txt", "points above the recipe folder"),
            ("steps/01-make.md", 'cd "$HERE/../../blocks"', "after something this script cannot follow"),
            ("steps/01-make.md", "See ../../../blocks/b-one", "points above the recipe folder"),
            ("steps/01-make.md", "dir ..\\..\\blocks", "points above the recipe folder"),
            ("steps/01-make.md", 'x = os.path.join(here, "..", "..", "blocks")', 'a quoted ".."'),
            ("scripts/make.py", 'DATA = os.path.join(base, "..", "..", "data")', 'a quoted ".."'),
            ("scripts/make.py", "ROOT = Path(base).parent.parent", "walks up two or more folders"),
            ("scripts/make.py", "ROOT = Path(base).parents[1]", "walks up two or more folders"),
            ("scripts/make.py", "ROOT = os.path.dirname(os.path.dirname(base))", "walks up two or more folders"),
            ("scripts/make.py", "TOP = Path(__file__).resolve().parent.parent.parent", "above the recipe folder"),
            ("scripts/make.py", "TOP = Path(__file__).resolve().parents[2]", "above the recipe folder"),
            ("scripts/make.py", "UP = os.path.join(HERE, os.pardir)", "pardir"),
            ("scripts/run.sh", "cp ../r-other/thing.txt .", "another recipe"),
            ("README.md", "The scripts are shared with `../r-other/`.", "another recipe"),
            ("steps/01-make.md", "bash ../../recipes/r-other/scripts/run.sh", "points above the recipe folder"),
        ]
        for n, (rel, line, why) in enumerate(cases):
            with self.subTest(line=line):
                top = self.top / f"case{n}"
                root, recipe = make_studio(top)
                old = (recipe / rel).read_text(encoding="utf-8") if (recipe / rel).exists() else ""
                write(recipe / rel, old + line + "\n")
                code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1",
                                     "--out", top / "packed")
                self.assertEqual(code, 2)
                self.assertFalse((top / "packed").exists(), "it stopped, but it wrote the folder")
                self.assertEqual(len(got["stopped"]), 1, got["stopped"])
                at = old.count("\n") + 1
                self.assertTrue(got["stopped"][0].startswith(f"{rel}:{at}: "), got["stopped"][0])
                self.assertIn(why, got["stopped"][0])
                self.assertIn("--keep-as-is", got["hint"])

    def test_a_file_can_be_left_out_or_kept_as_it_is(self):
        odd = "x = base.parent.parent  # it reads ../../blocks/b-spare/README.md\n"
        write(self.recipe / "scripts/odd.py", odd)
        self.assertIn("scripts/odd.py:1:", self.stops()[0])

        code, got = self.pack("--leave-out", "scripts/odd.py")
        self.assertEqual(code, 0)
        self.assertFalse((self.out / "scripts/odd.py").exists())
        self.assertIn("scripts/odd.py", got["leftOut"])
        self.assertNotIn("b-spare", got["uses"]["blocks"])

        kept = self.top / "kept"
        code, got = self.pack("--keep-as-is", "scripts/odd.py", out=kept)
        self.assertEqual(code, 0)
        self.assertEqual((kept / "scripts/odd.py").read_text(encoding="utf-8"), odd)
        self.assertIn("b-spare", got["uses"]["blocks"], "a kept file still gets the blocks it names")
        self.assertTrue((kept / "blocks/b-spare/README.md").is_file())

    def test_a_block_an_effect_or_a_file_inside_one_can_be_left_out(self):
        code, got = self.pack("--leave-out", "effects/e-glow", "--leave-out", "blocks/b-two",
                              "--leave-out", "blocks/b-one/README.md", "--leave-out", "effects/README.md")
        self.assertEqual(code, 0)
        self.assertEqual(got["uses"], {"blocks": ["b-one"], "effects": []})
        for gone in ("effects/e-glow", "blocks/b-two", "blocks/b-one/README.md", "effects/README.md"):
            self.assertFalse((self.out / gone).exists(), gone)
        self.assertTrue((self.out / "effects/fx").is_dir(), "tool.py still reaches the shared effects code")
        self.assertEqual(sorted(got["leftOut"]), sorted(["test/", "effects/e-glow/", "blocks/b-one/test/",
                                                        "blocks/b-one/README.md", "effects/README.md"]))

    def test_what_cannot_be_left_out(self):
        for value in ("nope.md", "../r-demo/SKILL.md", "blocks", "blocks/b-nope", "/", "steps/./01-make.md"):
            with self.subTest(value=value):
                self.assertIn("there is no such path", self.stops("--leave-out", value)[0])
        self.assertIn("cannot be left out", self.stops("--leave-out", "manifest.json")[0])
        self.assertIn("there is no such path", self.stops("--keep-as-is", "blocks/b-one/run.py")[0])

    def test_a_block_or_effect_that_is_not_here_stops_it(self):
        self.assertIn("--block names the block b-nope", self.stops("--block", "b-nope")[0])
        self.assertIn("--effect names the effect e-nope", self.stops("--effect", "e-nope")[0])
        write(self.recipe / "steps/01-make.md", STEP + "Then `../../blocks/b-gone/run.py`.\n")
        self.assertIn("steps/01-make.md names the block b-gone", self.stops()[0])

    def test_a_file_cfw_never_stores_is_not_copied(self):
        names = [".env", "keys/id_rsa.pub", "notes/CLAUDE.md", ".github/workflows/ci.yml", "cert/site.pem"]
        if POSIX:
            names += ["a:b.txt", "back\\slash.md"]
        for n, name in enumerate(names):
            with self.subTest(name=name):
                top = self.top / f"name{n}"
                root, recipe = make_studio(top)
                write(recipe / name, "x\n")
                args = [recipe, "--root", root, "--name", "my-demo", "--version", "1"]
                code, got = run_json(*args, "--out", top / "packed")
                self.assertEqual(code, 2)
                self.assertFalse((top / "packed").exists())
                self.assertTrue(got["stopped"][0].startswith(name + ": "), got["stopped"])
                self.assertIn("--leave-out", got["hint"])
                code, got = run_json(*args, "--out", top / "packed", "--leave-out", name)
                self.assertEqual((code, got["ready"]), (0, True))
                self.assertNotIn(name, [f["path"] for f in got["files"]])

    def test_the_size_limits(self):
        write(self.recipe / "big.bin", b"\x01" * (2 * 1024 * 1024 + 1))
        self.assertIn("2 MiB", self.stops()[0])
        self.assertIn("leave it out with --leave-out", self.stops()[0], "it is stopped before the file is read")
        (self.recipe / "big.bin").unlink()

        for n in range(8):  # each file fits, the sum does not
            write(self.recipe / f"media/{n}.bin", bytes([n + 1]) * (2 * 1024 * 1024 - 8))
        self.assertIn("15 MiB", self.stops()[0])
        for n in range(8):
            (self.recipe / f"media/{n}.bin").unlink()

        for n in range(500):
            write(self.recipe / f"many/{n:03d}.txt", "x")
        self.assertIn("at most 500", self.stops()[0])

    def test_a_file_that_is_not_a_plain_file_stops_it(self):
        try:
            os.mkfifo(self.recipe / "pipe")
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this system cannot make a named pipe here")
        self.assertIn("pipe is not a plain file", self.stops()[0])
        code, got = self.pack("--leave-out", "pipe")
        self.assertEqual((code, "pipe" in got["leftOut"]), (0, True), "left out, it is never opened")
        os.mkfifo(self.out / "pipe")
        code, got = run_json("--check", self.out)
        self.assertEqual(code, 2)
        self.assertIn("pipe is not a plain file", got["stopped"][0])

    def test_cfw_takes_100_names_of_blocks_or_effects_in_small_letters(self):
        write(self.root / "blocks/b-Loud/README.md", "Loud.\n")
        code, got = self.pack("--block", "b-Loud")
        self.assertEqual(code, 1)
        self.assertTrue(any(p.startswith("uses.blocks:") for p in got["problems"]), got["problems"])
        for n in range(100):
            write(self.root / ("effects/e-more-%03d/effect.json" % n), "{}\n")
        code, got = self.pack("--all-effects", out=self.top / "many")
        self.assertEqual((code, len(got["uses"]["effects"])), (1, 102))
        self.assertTrue(any(p.startswith("uses.effects:") for p in got["problems"]), got["problems"])

    def test_links_are_not_copied(self):
        try:
            os.symlink(self.recipe / "SKILL.md", self.recipe / "also.md")
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this system cannot make links here")
        self.assertIn("also.md is a link", self.stops()[0])

    def test_where_it_may_write(self):
        self.assertIn("inside this repository", self.stops(out=self.root / "packed")[0])

        write(self.out / "keep.txt", "mine\n")
        code, got = self.pack()
        self.assertEqual(code, 2)
        self.assertIn("new folder or an empty one", got["stopped"][0])
        self.assertEqual(tree_of(self.out), {"keep.txt": hashlib.sha256(b"mine\n").hexdigest()})

        mine = self.top / "mine"
        for rel in tree_of(self.recipe):
            write(mine / rel, (self.recipe / rel).read_bytes())
        self.assertIn("inside each other", self.stops(recipe=mine, out=mine / "packed")[0])

    def test_an_empty_out_folder_is_fine(self):
        self.out.mkdir()
        code, _ = self.pack()
        self.assertEqual(code, 0)

    def test_a_packed_folder_is_not_packed_twice(self):
        self.pack()
        again = self.top / "again"
        self.assertIn("looks packed", self.stops(recipe=self.out, out=again)[0])

    def test_a_folder_that_is_not_a_recipe(self):
        self.assertIn("is not a recipe folder", self.stops(recipe=self.root / "blocks" / "b-one")[0])
        self.assertIn("is not a folder", self.stops(recipe=self.recipe / "SKILL.md")[0])
        write(self.recipe / "manifest.json", "{not json")
        self.assertIn("cannot be read as JSON", self.stops()[0])

    def test_the_name_the_version_and_the_commit_must_fit_cfw(self):
        for name in ("demo", "r-demo", "my-", "my-a", "my-Demo", "my-demo_x", "my-" + "a" * 62):
            with self.subTest(name=name):
                self.assertIn("--name must be", self.stops(name=name)[0])
        for version in ("0", "01", "1.5", "v1", "1000000", ""):
            with self.subTest(version=version):
                self.assertIn("--version must be", self.stops(version=version)[0])
        self.assertIn("--commit must be", self.stops("--commit", "abc")[0])
        self.assertIn("--from must be", self.stops("--from", "Not A Name")[0])
        code, _ = self.pack(name="my-" + "a" * 61, version="999999")
        self.assertEqual(code, 0)

    def test_a_stop_says_nothing_about_paths_when_paths_are_not_the_reason(self):
        code, _, err = run(self.recipe, "--root", self.root, "--name", "demo", "--version", "1", "--out", self.out)
        self.assertEqual(code, 2)
        lines = err.splitlines()
        self.assertEqual(lines[0], "pack_recipe: stopped. Nothing was written.")
        self.assertTrue(lines[1].startswith("- --name must be"), lines)
        self.assertEqual(len(lines), 2, "a bad name is not a path problem, so no path advice follows")

    def test_a_path_stop_comes_with_the_ways_out(self):
        write(self.recipe / "scripts/odd.py", "x = base.parent.parent\n")
        code, out, err = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1", "--out", self.out)
        self.assertEqual((code, out), (2, ""))
        lines = err.splitlines()
        self.assertEqual(lines[0], "pack_recipe: stopped. Nothing was written.")
        self.assertTrue(lines[1].startswith("- scripts/odd.py:1: "), lines)
        self.assertIn("--leave-out PATH", lines[2])
        self.assertIn("--keep-as-is PATH", lines[2])

    def test_a_manifest_cfw_would_refuse_is_packed_and_reported(self):
        bad = json.loads(json.dumps(MANIFEST))
        bad["steps"][0]["runsOn"] = "server"
        write(self.recipe / "manifest.json", json.dumps(bad, indent=2))
        code, got = self.pack()
        self.assertEqual((code, got["ready"]), (1, False))
        self.assertTrue(any("server" in p for p in got["problems"]), got["problems"])
        self.assertTrue((self.out / "manifest.json").is_file(), "the folder is written, so the manifest can be fixed")

    def test_a_step_file_that_is_missing_is_reported(self):
        (self.recipe / "steps/01-make.md").unlink()
        code, got = self.pack()
        self.assertEqual(code, 1)
        self.assertEqual(got["problems"], ["manifest.json steps[0].instructions: steps/01-make.md is not in the folder"])


# ---------------------------------------------------------------------------
# Every ".." is changed, shown to be safe, counted, or a stop
# ---------------------------------------------------------------------------

class NoName(Studio):
    def test_a_manifest_with_no_name_or_version_is_not_packed(self):
        for key in ("recipe", "recipeVersion"):
            with self.subTest(key=key):
                manifest = {k: value for k, value in MANIFEST.items() if k != key}
                write(self.recipe / "manifest.json", json.dumps(manifest, indent=2))
                stopped = self.stops()
                self.assertEqual(len(stopped), 1, stopped)
                self.assertIn('manifest.json has no "%s" at its top' % key, stopped[0])


HERE_PY = "import os\nHERE = os.path.dirname(os.path.abspath(__file__))\n"
UP_TO_BLOCKS = 'B = os.path.join(HERE, "..", "..", "..", "blocks")\n'


class Paths(Studio):
    def test_a_path_that_leaves_the_recipe_folder_stops_it(self):
        cases = [
            ("run.sh", '. "$RECIPE_DIR/../common.sh"\n', "points above the recipe folder"),
            ("run.sh", 'cat "$(dirname "$0")/../README.md"\n', "points above the recipe folder"),
            ("run.sh", 'cd "$(dirname "$0")" && cd ..\n', "cannot tell where it starts from"),
            ("run.bat", "type %~dp0..\\README.md\r\n", "points above the recipe folder"),
            ("run.py", HERE_PY + 'X = os.path.join(HERE, "..", "shared.py")\n', "above the recipe folder"),
            ("run.py", "from pathlib import Path\n"
                       'X = Path(__file__).resolve().parent / ".." / ".." / "tools" / "x.py"\n', "above the recipe folder"),
            ("run.py", HERE_PY + "X = os.path.dirname(HERE)\n", "above the recipe folder"),
            ("scripts/lib/x.py", 'import os\nX = os.path.join(RECIPE_DIR, "..", "..", "tools", "x.py")\n', 'a quoted ".."'),
            ("scripts/x.py", 'import os\nX = os.path.join("..", "..", "blocks")\n', 'a quoted ".."'),
            ("scripts/x.py", HERE_PY + 'X = HERE + "/../../../blocks"\n', "after something this script cannot follow"),
            ("run.mjs", "const up = path.join(__dirname, '..', '..', 'blocks');\n", 'a quoted ".."'),
            ("data/plan.json", '{"template": "../templates/card.html"}\n', "cannot tell where it starts from"),
            ("notes.txt", "See [the design](../../docs/DESIGN.md).\n", "points above the recipe folder"),
            ("run.sh", "python3 -c 'import os; print(os.path.join(os.getcwd(), os.pardir))'\n", "pardir"),
            ("run.sh", "python3 - <<'EOF'\nfrom pathlib import Path\nTOP = Path.cwd().parent.parent\nEOF\n",
             "walks up two or more folders"),
            ("steps/02-more.md", "Find the top with `Path(base).parents[2]`.\n", "walks up two or more folders"),
            ("scripts/x.py", "def broken(:\nUP = os.path.join(HERE, os.pardir)\n", "pardir"),
            ("scripts/x.py", "def broken(:\nTOP = Path(base).parent.parent\n", "walks up two or more folders"),
            ("scripts/x.py", HERE_PY + 'X = os.path.join(HERE, "/opt/shared", "..", "..", "x")\n', 'a quoted ".."'),
            ("scripts/x.py", HERE_PY + 'X = os.path.join(HERE, name, "..", "x")\n', 'a quoted ".."'),
            ("steps/02-more.md", 'Run `cat "$(dirname "$0")/../README.md"`.\n', "after something this script cannot follow"),
        ]
        for rel, text, why in cases:
            with self.subTest(text=text):
                self.must_stop(rel, text, why)

    def test_it_never_changes_a_path_into_something_else(self):
        cases = [
            ("run.sh", 'ls "$RECIPE_DIR/../.."/recipes/r-other/\n', "points above the recipe folder"),
            ("run.sh", "cp $RECIPE_DIR/../../*.md /tmp/x\n", "points above the recipe folder"),
            ("notes.txt", "../../blocks.md\n", "points above the recipe folder"),
            ("notes.txt", "../../effects.yaml\n", "points above the recipe folder"),
            ("notes.txt", "../../blocks-old/b-one\n", "points above the recipe folder"),
            ("run.sh", "sh ../../blocks/_shared/util.sh\n", "blocks/_shared is not a block"),
            ("run.sh", "python3 ../../effects/e-nope/run.py\n", "names the effect e-nope"),
            ("run.sh", "python3 ../../effects/examples/demo.py\n", "effects/examples is not copied"),
            ("run.sh", 'sh ../../blocks/"_shared"/util.sh\n', "points above the recipe folder"),
            ("scripts/x.py", 'import os\nwork = "/data/work/a/b"\nX = os.path.join(work, "..", "..", "blocks")\n',
             'a quoted ".."'),
            ("scripts/x.py", HERE_PY + 'X = os.path.join(HERE, "..", "..", "..", "blocks", "_shared")\n',
             "blocks/_shared is not a block"),
            ("scripts/x.py", HERE_PY + 'X = os.path.join(HERE, "..", "..", "..", "effects", "e-nope")\n',
             "names the effect e-nope"),
        ]
        for rel, text, why in cases:
            with self.subTest(text=text):
                self.must_stop(rel, text, why)

    def test_a_name_is_followed_only_when_it_can_only_be_a_folder_of_the_recipe(self):
        cases = [
            ("a parameter has the same name",
             HERE_PY + "\n\ndef find(HERE):\n    return os.path.join(HERE, \"..\", \"..\", \"..\", \"blocks\")\n"),
            ("the name is set twice", HERE_PY + "HERE = os.getcwd()\n" + UP_TO_BLOCKS),
            ("a loop sets the name", HERE_PY + "for HERE in []:\n    pass\n" + UP_TO_BLOCKS),
            ("os is not the os module", HERE_PY.replace("import os", "import fake as os") + UP_TO_BLOCKS),
            ("a star import can set any name", "from helpers import *\n" + HERE_PY + UP_TO_BLOCKS),
            ("__file__ is set by the file", 'import os\n__file__ = "/tmp/x"\nHERE = os.path.dirname(__file__)\n' + UP_TO_BLOCKS),
            ("the file is not Python that can be parsed", HERE_PY + UP_TO_BLOCKS + "def broken(:\n"),
            ("the path starts from the folder it is run in", "import os\nHERE = os.getcwd()\n" + UP_TO_BLOCKS),
            ("a comment sits between the parts",
             HERE_PY + 'B = os.path.join(HERE, "..",  # up\n                 "..", "..", "blocks")\n'),
            ("the dots are not written as dots",
             HERE_PY + 'B = os.path.join(HERE, "\\x2e\\x2e", "\\x2e\\x2e", "\\x2e\\x2e", "secrets")\n'),
            ("it walks up again from a changed name", HERE_PY + UP_TO_BLOCKS + "TOP = os.path.dirname(os.path.dirname(B))\n"),
            ("a comment sits before the last dots",
             HERE_PY + 'B = os.path.join(HERE, "..", "..",  # up\n                 "..", "blocks")\n'),
            ("it walks up again after blocks", HERE_PY + 'B = os.path.join(HERE, "..", "..", "..", "blocks", "..", "x")\n'),
            ("a part starts again at a drive", HERE_PY + 'X = os.path.join(HERE, "C:x", "..", "y")\n'),
            ("a match may set the name", HERE_PY + "match x:\n    case {'a': 1, **HERE}:\n        pass\n" + UP_TO_BLOCKS),
            ("join may be the one of another module",
             HERE_PY + "try:\n    from os.path import join\nexcept ImportError:\n    from helpers import join\n"
             + UP_TO_BLOCKS.replace("os.path.join", "join")),
            ("os.path is a file of the recipe's own package",
             "from .os.path import abspath, dirname, join\nHERE = dirname(abspath(__file__))\n"
             + UP_TO_BLOCKS.replace("os.path.join", "join")),
            ("one step too many", HERE_PY + 'B = os.path.join(HERE, "..", "..", "..", "..", "blocks")\n'),
            ("one step too few", HERE_PY + 'B = os.path.join(HERE, "..", "..", "blocks")\n'),
            ("Path is not the one from pathlib", 'from helpers import Path\nX = Path(__file__).parent / ".." / "steps"\n'),
            ("dirname and join are not the ones from os.path",
             'from helpers import dirname, join\nHERE = dirname(__file__)\nB = join(HERE, "..", "..", "..", "blocks")\n'),
            ("pathlib is not the pathlib module",
             'import helpers as pathlib\nX = pathlib.Path(__file__).parent / ".." / "steps"\n'),
            ("a folder up is taken from a path that still holds a .. part",
             HERE_PY + 'BASE = os.path.dirname(os.path.join(HERE, "x", ".."))\nB = os.path.join(BASE, "..", "..", "blocks")\n'),
            ("a folder up is taken from a path that ends with an empty part",
             HERE_PY + 'BASE = os.path.dirname(os.path.join(HERE, "sub", ""))\n' + UP_TO_BLOCKS.replace("HERE", "BASE")),
            ("fspath does not work out the .. parts",
             HERE_PY + 'BASE = os.path.dirname(os.fspath(os.path.join(HERE, "x", "..")))\n'
             + 'B = os.path.join(BASE, "..", "..", "blocks")\n'),
            ("absolute() does not work out the .. parts",
             "import os\nfrom pathlib import Path\n"
             'BASE = (Path(__file__).parent / "x" / "..").absolute().parent\nB = os.path.join(BASE, "..", "..", "blocks")\n'),
        ]
        for why, text in cases:
            with self.subTest(why=why):
                code, got, out = self.packs({"scripts/x.py": text})
                self.assertEqual(code, 2, got)
                self.assertFalse(out.exists())
                self.assertTrue(any(line.startswith("scripts/x.py:") for line in got["stopped"]), got["stopped"])

    def test_a_changed_path_still_finds_its_file(self):
        text = (HERE_PY
                + 'BLOCKS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "blocks"))\n'
                + 'RUN = os.path.join(BLOCKS, "b-one", "run.py")\n'
                + "FX = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),\n"
                + '                                  "..", "..", "..", "effects", "fx", "__init__.py"))\n'
                + 'ESCAPED = os.path.join(HERE, "\\x2e\\x2e", "\\x2e\\x2e", "..", "blocks", "b-one")\n'
                + 'ACCENT = {"\u00e9\u00e9": os.path.join(HERE, "..", "..", "..", "blocks")}\n')
        code, got, out = self.packs({"scripts/find.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        packed = (out / "scripts/find.py").read_text(encoding="utf-8")
        self.assertIn('BLOCKS = os.path.normpath(os.path.join(HERE, "..", "blocks"))\n', packed)
        self.assertIn('                                  "..", "effects", "fx", "__init__.py"))\n', packed)
        self.assertIn('ESCAPED = os.path.join(HERE, "..", "blocks", "b-one")\n', packed)
        self.assertIn('ACCENT = {"\u00e9\u00e9": os.path.join(HERE, "..", "blocks")}\n', packed)
        for where, source in ((out, packed), (out.parent / "studio" / "recipes" / "r-demo", text)):
            names = {"__file__": str(where / "scripts" / "find.py")}
            exec(compile(source, "find.py", "exec"), names)  # this test's own lines, nothing from a recipe
            for name in ("RUN", "FX", "ESCAPED"):
                self.assertTrue(os.path.exists(names[name]), "%s does not find %s" % (name, names[name]))
        self.assertTrue(str(Path(names["RUN"]).resolve()).startswith(str(out.parent / "studio" / "blocks")))

    def test_a_path_is_changed_in_a_file_with_old_mac_line_ends(self):
        text = (HERE_PY + UP_TO_BLOCKS).replace("\n", "\r")
        code, got, out = self.packs({"scripts/x.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_bytes(),
                         text.replace('"..", "..", "..", "blocks"', '"..", "blocks"').encode("utf-8"))

    def test_a_block_or_effect_that_only_a_join_names_is_copied(self):
        text = (HERE_PY
                + 'RUN = os.path.join(HERE, "..", "..", "..", "blocks", "b-spare", "README.md")\n'
                + 'LOOK = os.path.join(HERE, "..", "..", "..", "effects", "e-spare")\n')
        code, got, out = self.packs({"scripts/find.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertIn("b-spare", got["uses"]["blocks"])
        self.assertIn("e-spare", got["uses"]["effects"])
        self.assertTrue((out / "blocks/b-spare/README.md").is_file(), "the path was changed, so the block must be there")
        self.assertTrue((out / "effects/e-spare/effect.json").is_file())
        self.must_stop("scripts/find.py", HERE_PY + 'RUN = os.path.join(HERE, "..", "..", "..", "blocks", "b-nope", "x.py")\n',
                       "names the block b-nope")

    def test_a_test_or_plain_words_are_not_a_path(self):
        safe_py = ('"""Usage: python3 safe.py --spec ../recipe/acceptance.json\n\n'
                   "Refused: an odd value, '..', and a path outside the folder.\n\"\"\"\n"
                   "import os\n\n\n"
                   "def inside(parts, rel):\n"
                   "    # the notes are in ../notes\n"
                   '    if ".." in parts or rel.startswith("..") or rel == "..":\n'
                   "        return False\n"
                   '    return rel not in (".", "..") and rel not in {"..", "."}\n')
        safe_js = "const inside = (r) => r !== '' && !r.startsWith('..') && r !== '..';\n"
        code, got, out = self.packs({"scripts/safe.py": safe_py, "render.mjs": safe_js,
                                     "page.html": '<span class="accent">..</span>\n'})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/safe.py").read_text(encoding="utf-8"), safe_py)
        self.assertEqual((out / "render.mjs").read_text(encoding="utf-8"), safe_js)
        self.assertTrue(any(note.startswith("2 path(s) in Python comments or docstrings") for note in got["notes"]),
                        got["notes"])

    def test_a_walk_up_that_stays_inside_the_recipe_is_left_as_it_is(self):
        files = {
            "scripts/verify.sh": '#!/bin/sh\nRECIPE_DIR="$(cd "$(dirname "$0")/.." && pwd)"\n',
            "scripts/lib/deep.py": HERE_PY + 'TEMPLATES = os.path.join(HERE, "..", "..", "templates")\n'
                                             "SCRIPTS = os.path.dirname(HERE)\n"
                                             'ASSETS = os.path.join(HERE, "../../assets")\n'
                                             'TOP = os.path.dirname(os.path.abspath(os.path.join(HERE, "..", "x")))\n'
                                             'STEPS = os.path.join(TOP, "..", "steps")\n',
            "scripts/lib/paths.py": "from pathlib import Path\n"
                                    'P = (Path(__file__).parent / ".." / "x").resolve().parent\n'
                                    'Q = P / ".." / "steps"\n',
            "steps/02-more.md": "See [the skill](../SKILL.md) and [the first step](01-make.md).\n",
        }
        code, got, out = self.packs(files)
        self.assertEqual((code, got["ready"]), (0, True), got)
        for rel, text in files.items():
            self.assertEqual((out / rel).read_text(encoding="utf-8"), text, rel)
        self.assertTrue(any(note.startswith("2 link(s)") for note in got["notes"]), "a link inside the recipe is not counted")

    def test_what_may_follow_blocks_and_effects(self):
        before = ("Blocks live in `../../blocks/`. They are in ../../blocks. Call `../../blocks/b-<name>/run.py`.\n"
                  'FX="$RECIPE_DIR/../../effects/fx"\nPYTHONPATH=../../effects:$PYTHONPATH\n'
                  "Then ../../blocks/b-one.\n")
        after = ("Blocks live in `./blocks/`. They are in ./blocks. Call `./blocks/b-<name>/run.py`.\n"
                 'FX="$RECIPE_DIR/effects/fx"\nPYTHONPATH=./effects:$PYTHONPATH\n'
                 "Then ./blocks/b-one.\n")
        code, got, out = self.packs({"steps/02-more.md": before})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), after)


    def test_a_step_up_from_a_changed_path_stops_it(self):
        """A changed path points inside the pack. One folder up from it was the top of this repository."""
        plain = HERE_PY + 'BLOCKS = os.path.abspath(os.path.join(HERE, "..", "..", "..", "blocks"))\n'
        cases = [
            plain + 'REPO = os.path.dirname(BLOCKS)\nINDEX = os.path.join(REPO, "INDEX.md")\n',
            plain + 'INDEX = os.path.join(BLOCKS, "..", "INDEX.md")\n',
            plain + 'LOOKS = os.path.join(BLOCKS, "..", "effects", "e-glow")\n',
            plain + "REPO = os.path.split(BLOCKS)[0]\n",
            plain + "from pathlib import Path\nREPO = Path(BLOCKS).parent\n",
            plain + 'from pathlib import Path\nTOOLS = Path(BLOCKS).with_name("tools")\n',
            HERE_PY + UP_TO_BLOCKS + "REPO = os.path.dirname(B)\n",  # the path was not made plain first
            HERE_PY + 'ONE = os.path.join(HERE, "..", "..", "..", "blocks", "b-one")\n'
                      "REPO = os.path.dirname(os.path.dirname(ONE))\n",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.must_stop("scripts/x.py", text, "walks up out of blocks/ or effects/")

    def test_a_step_up_that_stays_inside_blocks_is_left_alone(self):
        text = (HERE_PY + 'RUN = os.path.join(HERE, "..", "..", "..", "blocks", "b-one", "run.py")\n'
                "ONE = os.path.dirname(RUN)\n"
                'SPARE = os.path.join(ONE, "..", "b-spare")\n')
        code, got, out = self.packs({"scripts/x.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"),
                         text.replace('"..", "..", "..", "blocks"', '"..", "blocks"'))
        self.assertTrue((out / "blocks/b-spare/README.md").is_file(), "the path points at b-spare, so it must be there")

    def test_a_walk_up_written_another_way_stops_it(self):
        path = "from pathlib import Path\n"
        cases = [
            ("import os\nfrom os import pardir as up\nHERE = os.path.dirname(os.path.abspath(__file__))\n"
             'B = os.path.join(HERE, up, up, up, "blocks", "b-one")\n', "pardir"),
            ("import os\nfrom os.path import pardir as up\nX = os.path.join(os.getcwd(), up)\n", "pardir"),
            (HERE_PY + 'UP = os.pardir\nB = os.path.join(HERE, UP, UP, UP, "blocks")\n', "pardir"),
            (path + 'N = 3\nB = Path(__file__).resolve().parents[N] / "blocks" / "b-one"\n', "without a plain number"),
            (path + 'B = Path(__file__).resolve().parents[-1] / "etc"\n', "without a plain number"),
            (path + "B = Path(__file__).resolve().parents[1:]\n", "without a plain number"),
            (path + 'B = Path(__file__).resolve().parent.parent.with_name("r-other")\n', "above the recipe folder"),
            (path + 'B = Path(__file__).resolve().parent.parent.with_suffix(".bak")\n', "above the recipe folder"),
            (path + 'B = Path(__file__).resolve().parent.parent.with_stem("r-other")\n', "above the recipe folder"),
            (HERE_PY + 'B = os.path.join(os.path.split(os.path.split(HERE)[0])[0], "r-other")\n',
             "above the recipe folder"),
            (path + 'B = Path(__file__).resolve().parent.joinpath("..", "..")\n', "above the recipe folder"),
            (path + "for folder in Path(__file__).resolve().parents:\n    print(folder)\n", "every folder above"),
            ('X = "." "./shared.py"\n', 'a ".." path part this script cannot follow'),
            ("import os\np = os.getcwd()\nfor _ in range(3):\n    a = p = os.path.dirname(p)\n", "a folder above itself"),
            (path + "p = Path(__file__).resolve()\nwhile not (p / 'x.git').exists():\n    p = p.parent\n",
             "a folder above itself"),
            ("import os\np = os.getcwd()\nfor _ in range(3):\n    p = os.path.dirname(p)\n", "a folder above itself"),
            ("import os\np = os.getcwd()\nfor _ in range(3):\n    p = os.path.split(os.path.abspath(p))[0]\n",
             "a folder above itself"),
            (HERE_PY + 'B = os.path.dirname(os.path.join(HERE, "..", "..", ".."))\n', "above the recipe folder"),
            (path + 'B = (Path(__file__).parent / ".." / ".." / "..").parent\n', "above the recipe folder"),
            ("def broken(:\nB = Path(base).parents[n]\n", "without a plain number"),
            (path + "def top(p):\n    return p.with_name('x').parent\n", "walks up two or more folders"),
            ("import os\ndef top(p):\n    return os.path.dirname(os.path.split(p)[0])\n", "walks up two or more folders"),
        ]
        for text, why in cases:
            with self.subTest(text=text):
                self.must_stop("scripts/x.py", text, why)

    def test_the_same_forms_inside_the_recipe_are_left_alone(self):
        files = {"scripts/lib/a.py": "import os\nfrom pathlib import Path\n"
                                     "HERE = Path(__file__).resolve().parent\n"
                                     'DATA = HERE.with_name("data")\n'
                                     'NOTE = (HERE / "x.txt").with_suffix(".md")\n'
                                     "SCRIPTS = os.path.split(os.path.split(os.path.abspath(__file__))[0])[0]\n"
                                     "RECIPE = HERE.parents[1]\n"
                                     "SCRIPTS_TOO = HERE.parents[0]\n"
                                     'ONE = os.path.dirname(os.path.join(os.path.dirname(__file__), "..", "x"))\n'
                                     "inside = HERE in Path(out_file).parents and Path(out_file) not in HERE.parents\n"
                                     "name = os.path.split(out_file)[1]\n"
                                     "q = other.parent\n"}
        code, got, out = self.packs(files)
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/lib/a.py").read_text(encoding="utf-8"), files["scripts/lib/a.py"])

    def test_a_name_set_from_itself_many_times_is_read_fast(self):
        lines = ["import os", "p0 = os.path.dirname(os.path.abspath(__file__))"]
        for n in range(1, 60):  # each name is set twice from the one before: a slow reader would take 2**59 steps
            lines += ['p%d = os.path.join(p%d, "a")' % (n, n - 1), 'p%d = os.path.join(p%d, "b")' % (n, n - 1)]
        code, got, _ = self.packs({"scripts/x.py": "\n".join(lines) + "\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)

    def test_only_the_recipe_folder_variable_is_the_recipe_folder(self):
        for line in ('ls "$MY_OTHER_RECIPE_DIR/../.."\n', 'python3 "$NOT_RECIPE_DIR/../../blocks/b-one/run.py"\n',
                     'python3 "$recipe_dir/../../blocks/b-one/run.py"\n', "ls ${XRECIPE_DIR}/../../effects\n"):
            with self.subTest(line=line):
                self.must_stop("run.sh", line, "after something this script cannot follow")

    def test_a_lone_up_part_is_a_path_wherever_it_stands(self):
        for line in ("cd ..>/dev/null\n", "cd ..,\n", "X=[..]\n", "f() { cd ..}\n", "PYTHONPATH=..:$PYTHONPATH\n",
                     "export PATH=$PATH:..\n", "gcc -I.. x.c\n", "tar -C.. -xf x.tar\n", "cd sub && cd ..\n"):
            with self.subTest(line=line):
                self.must_stop("run.sh", line, '".."')
        self.must_stop("run.bat", "cd /d %~dp1..\r\n", '".."')
        self.must_stop("steps/02-more.md", "Then go up with `cd ..` and look.\n", '".."')
        safe = "wait.. then 1..10 and {1..5} and ...args and main..HEAD and a.. b\n"
        code, got, out = self.packs({"run.sh": safe})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.sh").read_text(encoding="utf-8"), safe)

    def test_the_top_of_this_repository_is_changed_only_in_the_words_of_a_page(self):
        top = "the top of this repository"
        cases = [
            ("run.sh", 'STUDIO="$RECIPE_DIR/../.."\npython3 "$STUDIO/tools/x.py"\n'),
            ("run.sh", 'cd "$RECIPE_DIR/../.."\n'),
            ("steps/02-more.md", 'Set it:\n\n```bash\ncd "$RECIPE_DIR/../.."\n```\n'),
            ("steps/02-more.md", "Set it:\n\n   ~~~\n   ls $RECIPE_DIR/../..\n   ~~~\n"),
            ("steps/02-more.md", "> ```\n> ls $RECIPE_DIR/../..\n> ```\n"),
            ("steps/02-more.md", "A fence that is never closed:\n\n````sh\nls $RECIPE_DIR/../..\n```\n"),
            ("steps/02-more.md", "````sh\n```\nls $RECIPE_DIR/../..\n````\n"),
            ("steps/02-more.md", "```sh\n~~~\nls $RECIPE_DIR/../..\n```\n"),
            ("steps/02-more.md", "```sh\n```sh\nls $RECIPE_DIR/../..\n```\n"),
            ("steps/02-more.md", 'First set `STUDIO="$RECIPE_DIR/../.."`.\n'),
            ("steps/02-more.md", "Run `tool --root=$RECIPE_DIR/../..` once.\n"),
            ("steps/02-more.md", "Run `tool --root ${env:X} X = ${RECIPE_DIR}/../..` once.\n"),
        ]
        for rel, text in cases:
            with self.subTest(text=text):
                self.must_stop(rel, text, top)
        words = ("Read nothing outside `$RECIPE_DIR/../..`.\n\n```text\nplain\n```\n\nNor `${RECIPE_DIR}/../..`.\n"
                 "```one line``` and `$RECIPE_DIR/../..` again.\n")
        code, got, out = self.packs({"steps/02-more.md": words})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), words.replace("/../..", ""))

    def test_a_block_or_effect_picked_by_a_variable_is_named_in_the_report(self):
        files = {"run.sh": "python3 ../../blocks/$NAME/check.py\nls ../../effects/*\n",
                 "steps/02-more.md": 'Call `../../blocks/b-<name>/run.py`.\n\n```bash\n'
                                     'python3 "$RECIPE_DIR/../../blocks/$PICK/run.py"\n```\n',
                 "scripts/x.py": HERE_PY + 'RUN = os.path.join(HERE, "..", "..", "..", "blocks", name, "run.py")\n'}
        code, got, out = self.packs(files)
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.sh").read_text(encoding="utf-8"), "python3 ./blocks/$NAME/check.py\nls ./effects/*\n")
        note = [n for n in got["notes"] if n.startswith("A variable or a pattern picks the block or effect at ")]
        self.assertEqual(len(note), 1, got["notes"])
        for where in ("run.sh:1", "run.sh:2", "steps/02-more.md:4", "scripts/x.py:%d" % (HERE_PY.count("\n") + 1)):
            self.assertIn(where, note[0])
        self.assertNotIn("steps/02-more.md:1", note[0], "words in a page are not a command")
        self.assertIn("--block, --effect or --all-effects", note[0])
        _, got, _ = self.packs({})
        self.assertFalse([n for n in got["notes"] if n.startswith("A variable or a pattern")], got["notes"])

    def test_a_block_named_with_no_path_this_script_knows_is_copied(self):
        cases = {
            "a variable with another name": {"run.sh": 'BLOCKS="$RECIPE_DIR/../../blocks"\npython3 "$BLOCKS/b-spare/run.py"\n'},
            "the same in a page": {"steps/02-more.md": '```bash\nB="$RECIPE_DIR/../../blocks"\nsh "$B/b-spare/run.sh"\n```\n'},
            "a name joined on later": {"scripts/x.py": HERE_PY + UP_TO_BLOCKS + 'RUN = os.path.join(B, "b-spare", "x.py")\n'},
            "a list of files": {"run.sh": 'B="$RECIPE_DIR/../../blocks"\nfor f in b-spare/README.md; do test -f "$B/$f"; done\n'},
            "a Windows path in a page": {"steps/02-more.md": "Run `%BLOCKS_DIR%\\b-spare\\run.bat`.\n"},
        }
        for what, files in cases.items():
            with self.subTest(what=what):
                code, got, out = self.packs(files)
                self.assertEqual((code, got["ready"]), (0, True), got)
                self.assertIn("b-spare", got["uses"]["blocks"])
                self.assertTrue((out / "blocks/b-spare/README.md").is_file())
        for what, files in {"words about a block in a page": {"README.md": "This recipe does not use `b-spare`.\n"},
                            "a longer word": {"notes.txt": "b-sparely, xb-spare, b-spare_2 and b-spare-2 are not blocks.\n"},
                            "a longer word in a page": {"README.md": "See x/b-spare-old and x/b-spare_2.\n"}}.items():
            with self.subTest(what=what):
                code, got, _ = self.packs(files)
                self.assertEqual((code, got["ready"]), (0, True), got)
                self.assertNotIn("b-spare", got["uses"]["blocks"])

    def test_an_import_is_read_from_the_file_it_is_in(self):
        inside = {"scripts/a.mjs": "import x from '../lib/x.mjs';\nconst y = require(\"../lib/y.js\");\n"
                                   "const z = await import('../lib/z.mjs');\nexport * from '../lib/w.mjs';\n"
                                   "import '../lib/side.mjs';\n",
                  "scripts/deep/b.ts": "import { x } from '../../lib/x';\n"}
        code, got, out = self.packs(inside)
        self.assertEqual((code, got["ready"]), (0, True), got)
        for rel, text in inside.items():
            self.assertEqual((out / rel).read_text(encoding="utf-8"), text)
        for rel, text in (("render.mjs", "import x from '../lib/x.mjs';\n"),
                          ("render.mjs", "import { run } from '../../blocks/b-one/lib.mjs';\n"),
                          ("scripts/a.js", "const run = require('../../blocks/b-one/lib.js');\n"),
                          ("scripts/a.cjs", "const run = require( '../../x.js' );\n"),
                          ("scripts/a.ts", "import run from '../../../blocks/b-one/lib';\n")):
            with self.subTest(text=text):
                self.must_stop(rel, text, "an import that reaches above the recipe folder")
        self.must_stop("scripts/a.mjs", "const text = readFileSync('../notes.txt');\n", "cannot tell where it starts from")
        self.must_stop("steps/02-more.md", "```js\nimport x from '../lib/x.mjs';\n```\n", "cannot tell where it starts from")
        self.must_stop("scripts/a.py", "x = 1\n# from '../../x'\nimport os\nY = os.path.join('..', 'x')\n", 'a quoted ".."')

    def test_what_it_cannot_follow_stops_it_at_any_depth(self):
        head = "from pathlib import Path\n" + HERE_PY
        cannot = "two or more folders from a path this script cannot follow"
        self.must_stop("scripts/a.py", head + "X = (Path(__file__).resolve().parent / NAME).parent.parent\n", cannot)
        self.must_stop("scripts/sub/b.py", head + 'A = os.path.join(HERE, "..", "x")\n'
                                                  "B = os.path.dirname(os.path.dirname(A))\n", cannot)
        self.must_stop("scripts/c.py", head + 'X = os.path.join(HERE, b"..", b"..", b"..", b"x")\n',
                       'a quoted ".." this script cannot follow')

    def test_a_path_worked_out_first_can_be_walked_up_inside_the_recipe(self):
        for wrapper in ("abspath", "normpath", "realpath"):
            with self.subTest(wrapper=wrapper):
                body = ('DATA = os.path.dirname(os.path.dirname(os.path.%s(os.path.join(HERE, "..", "data"))))\n'
                        % wrapper)
                code, got, _ = self.packs({"scripts/sub/deep.py": HERE_PY + body})
                self.assertEqual((code, got["ready"]), (0, True), got)

    def test_one_walk_up_is_one_stop(self):
        text = HERE_PY + ("TOP = os.path.dirname(\n    os.path.dirname(\n        os.path.dirname(HERE)))\n"
                          "A = os.path.join(TOP, 'x')\nB = os.path.abspath(TOP)\n")
        code, got, _ = self.packs({"scripts/a.py": text})
        self.assertEqual(code, 2, got)
        self.assertEqual([line.split(": ")[0] for line in got["stopped"]],
                         ["scripts/a.py:%d" % (HERE_PY.count("\n") + 1)], got["stopped"])

    def test_a_web_address_is_not_a_path(self):
        text = ("curl -s https://example.com/a/../b\nSee <https://example.com/x/../../y> and git+ssh://host/a/../b.\n"
                'open("http://example.com/../x")\n')
        code, got, out = self.packs({"run.sh": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.sh").read_text(encoding="utf-8"), text)
        for line in ("cat file://../../secret\n", "cat FILE://../../secret\n", "git clone https://example.com/x.git ../x\n",
                     "cd $(basename https://example.com/x)/..\n", "type C://../x\n"):
            with self.subTest(line=line):
                self.must_stop("run.sh", line, '".."')

    def test_the_folder_above_the_recipe_found_without_dots_stops_it(self):
        for rel, text in (("run.sh", 'TOP="$(dirname "$RECIPE_DIR")"\n'), ("run.sh", "TOP=${RECIPE_DIR%/*}\n"),
                          ("run.sh", 'TOP=$(dirname -- "${RECIPE_DIR}")\n'),
                          ("render.mjs", "const top = path.dirname(process.env.RECIPE_DIR);\n"),
                          ("scripts/x.py", 'import os\nTOP = os.path.dirname(os.environ["RECIPE_DIR"])\n'),
                          ("scripts/x.py", "import os\nTOP = os.path.dirname(os.getenv('RECIPE_DIR'))\n"),
                          ("run.ps1", "$top = [IO.Path]::GetDirectoryName($x); dirname $env:RECIPE_DIR\n"),
                          ("steps/02-more.md", 'Use `dirname "$RECIPE_DIR"`.\n')):
            with self.subTest(text=text):
                self.must_stop(rel, text, "the folder above the recipe folder")
        code, got, _ = self.packs({"run.sh": 'HERE="$(dirname "$0")"\necho "$(dirname "$RECIPE_DIR_NAME")"\n',
                                   "scripts/x.py": '# dirname "$RECIPE_DIR" is the folder above\n'})
        self.assertEqual((code, got["ready"]), (0, True), got)


# ---------------------------------------------------------------------------
# Python that walks up through a name, a loop or a helper
# ---------------------------------------------------------------------------

MAY_WALK = "may walk up out of the recipe folder"
ONE_STEP = "of Python take one step up a folder from a path this script cannot follow"
UP_DEF = "def up(p):\n    return os.path.dirname(p)\n"
PATH_PY = "from pathlib import Path\n"
RECIPE_PY = PATH_PY + "for top in [Path(__file__).resolve().parent.parent]:\n"  # a loop: `top` is not followed by name


def odd_steps(case, got):
    """The places the report names as a step up in a way the script does not follow."""
    notes = [note for note in got["notes"] if "may go up a folder in a way this script does not follow: " in note]
    case.assertLessEqual(len(notes), 1, got["notes"])
    places = notes[0].split("does not follow: ", 1)[1].split(". Read each one: ", 1)[0].split(", ") if notes else []
    case.assertTrue(not notes or notes[0].startswith("%d line(s) " % len(places)), notes)
    return places


class Climbs(Studio):
    def one_steps(self, got):
        """The places the report names as one step up from a path the script cannot follow."""
        notes = [note for note in got["notes"] if ONE_STEP in note]
        self.assertLessEqual(len(notes), 1, got["notes"])
        return re.findall(r"[A-Za-z0-9_./-]+\.py:[0-9]+", notes[0]) if notes else []

    odd_steps = odd_steps

    def test_another_name_for_dirname_is_still_dirname(self):
        cases = [
            "import os.path as p\nT = p.dirname(p.dirname(p.dirname(p.abspath(__file__))))\n",
            "from os.path import dirname as d, abspath as a\nT = d(d(d(a(__file__))))\n",
            HERE_PY + "from os import path as osp\nT = osp.dirname(osp.dirname(HERE))\n",
            HERE_PY + "dn = os.path.dirname\nT = dn(dn(HERE))\n",
            "import posixpath as pp\nT = pp.dirname(pp.dirname(pp.dirname(pp.abspath(__file__))))\n",
            "import ntpath as np\nT = np.dirname(np.dirname(np.dirname(np.abspath(__file__))))\n",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.must_stop("scripts/x.py", text, "above the recipe folder")
        inside = ("import os.path as p\nfrom os.path import dirname as d, abspath as a\n"
                  "RECIPE = p.dirname(p.dirname(p.abspath(__file__)))\nSCRIPTS = d(a(__file__))\n")
        code, got, out = self.packs({"scripts/x.py": inside})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"), inside)
        self.assertEqual(self.one_steps(got), [], "each path was followed from __file__, so none is counted")

    def test_a_join_under_another_name_is_changed_like_any_join(self):
        text = ("from os.path import dirname as d, join as j, abspath as a\nHERE = d(a(__file__))\n"
                'B = j(HERE, "..", "..", "..", "blocks", "b-spare")\n')
        code, got, out = self.packs({"scripts/x.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"),
                         text.replace('"..", "..", "..", "blocks"', '"..", "blocks"'))
        self.assertTrue((out / "blocks/b-spare/README.md").is_file(), "the join names b-spare, so it is copied")

    def test_a_climb_through_names_a_loop_or_a_list_stops_it(self):
        cases = {
            "two names take turns": HERE_PY + "a = HERE\nb = os.path.dirname(a)\na = os.path.dirname(b)\n",
            "two pathlib names take turns":
                PATH_PY + "p = Path(__file__).resolve()\nq = p.parent\np = q.parent\nq = p.parent\n",
            "a loop sets one name from the other":
                HERE_PY + "a = HERE\nfor _ in range(3):\n    b = os.path.dirname(a)\n    a = b\n",
            "a class holds the path": HERE_PY + "class K:\n    p = HERE\nfor _ in range(3):\n    K.p = os.path.dirname(K.p)\n",
            "an object holds the path":
                HERE_PY + "class K:\n    def __init__(self):\n        self.p = HERE\n    def step(self):\n"
                          "        self.p = os.path.dirname(self.p)\nk = K()\nk.step()\nk.step()\n",
            "a list holds the path":
                PATH_PY + "L = [Path(__file__).resolve()]\nfor _ in range(4):\n    L.append(L[-1].parent)\n",
            "a tuple holds the path": HERE_PY + "t = (HERE,)\nfor _ in range(3):\n    t = (os.path.dirname(t[0]),)\n",
            "a dict holds the path": HERE_PY + "d = {'p': HERE}\nfor _ in range(3):\n    d['p'] = os.path.dirname(d['p'])\n",
            "split gives the folder above": HERE_PY + "head, tail = os.path.split(HERE)\nabove, name = os.path.split(head)\n",
            "a name of the function around it":
                HERE_PY + "def outer():\n    p = HERE\n    def step():\n        nonlocal p\n        q = os.path.dirname(p)\n"
                          "        p = q\n    step()\n    step()\n    return p\n",
            "a name of the whole file":
                HERE_PY + "P = HERE\ndef step():\n    global P\n    Q = os.path.dirname(P)\n    P = Q\nstep()\nstep()\n",
            "a name set inside an expression":
                HERE_PY + "ups = [(p := os.path.dirname(HERE)), (q := os.path.dirname(p))]\n",
            "one line sets two names": HERE_PY + "a = b = HERE\nfor _ in range(3):\n    c = os.path.dirname(b)\n    a = b = c\n",
            "a name with a type note":
                HERE_PY + "p: str = HERE\nfor _ in range(3):\n    q: str = os.path.dirname(p)\n    p = q\n",
            "a list made in one line": HERE_PY + "T = [os.path.dirname(p) for p in [os.path.dirname(HERE)]]\n",
            "a list made in one line from a parameter":
                HERE_PY + "def ups(paths):\n    return [os.path.dirname(p) for p in paths]\nT = ups(ups([HERE]))\n",
            "a class body sets what a method reads":
                HERE_PY + "class K:\n    p = os.path.dirname(HERE)\n    def up(self):\n        return os.path.dirname(self.p)\n",
            "a class body has another name like it":
                HERE_PY + "P = os.path.dirname(HERE)\nclass K:\n    P = 'x'\n    def up(self):\n        return os.path.dirname(P)\n",
            "an inner def has another name like it":
                HERE_PY + "P = os.path.dirname(HERE)\ndef outer():\n    def inner():\n        P = 'x'\n        return P\n"
                          "    return os.path.dirname(P)\n",
            "a name from another file": "import os\nfrom settings import WORK\na = os.path.dirname(WORK)\nb = os.path.dirname(a)\n",
            "a joined part that starts a new path":
                HERE_PY + "p = HERE\nfor n in [os.path.dirname(HERE)]:\n    p = os.path.join(HERE, n)\nT = os.path.dirname(p)\n",
            "the same folder with another last part":
                PATH_PY + "p = Path(__file__).resolve()\nfor _ in range(3):\n    q = p.with_name('x')\n    p = q.parent\n",
            "joinpath": RECIPE_PY + "    a = top.joinpath('out')\n    b = a.parent\n    c = b.parent\n",
            "either side of an if":
                HERE_PY + "p = 'x' if os.name else os.path.dirname(HERE)\nT = os.path.dirname(p)\n",
        }
        for what, text in cases.items():
            with self.subTest(what=what):
                self.must_stop("scripts/x.py", text, MAY_WALK)

    def test_a_climb_inside_a_helper_stops_it(self):
        cases = {
            "a def": HERE_PY + UP_DEF + "T = up(up(HERE))\n",
            "a lambda": HERE_PY + "up = lambda p: os.path.dirname(p)\nT = up(up(HERE))\n",
            "a helper that calls itself":
                HERE_PY + "def find(p):\n    return p if os.path.exists(os.path.join(p, 'INDEX.md')) "
                          "else find(os.path.dirname(p))\nT = find(HERE)\n",
            "a method": HERE_PY + "class K:\n    def up(self, p):\n        return os.path.dirname(p)\nk = K()\nT = k.up(k.up(HERE))\n",
            "a property":
                HERE_PY + "class K:\n    def __init__(self, p):\n        self.p = p\n    @property\n    def up(self):\n"
                          "        return K(os.path.dirname(self.p))\nT = K(HERE).up.up.p\n",
            "a default value": HERE_PY + "def top(p=os.path.dirname(HERE)):\n    return os.path.dirname(p)\nT = top()\n",
            "a keyword": HERE_PY + "def up(*, start):\n    return os.path.dirname(start)\nT = up(start=up(start=HERE))\n",
            "a generator":
                HERE_PY + "def ups(p):\n    yield os.path.dirname(p)\nfor a in ups(HERE):\n    for b in ups(a):\n        pass\n",
            "a keyword of any name": HERE_PY + "def up(**more):\n    return os.path.dirname(more['p'])\nT = up(p=up(p=HERE))\n",
            "a parameter that takes no keyword":
                HERE_PY + "def up(p, /, times=1):\n    return os.path.dirname(p)\nT = up(up(HERE))\n",
            "any number of arguments":
                HERE_PY + "def up(*paths):\n    return [os.path.dirname(p) for p in paths]\nT = up(os.path.dirname(HERE), 'x')\n",
            "the default of a keyword":
                HERE_PY + "def top(*, p=os.path.dirname(HERE)):\n    return os.path.dirname(p)\nT = top()\n",
            "a parameter that is set again":
                HERE_PY + "def top(p):\n    p = os.path.dirname(HERE)\n    return os.path.dirname(p)\nT = top('x')\n",
            "a class method":
                HERE_PY + "class K:\n    @classmethod\n    def up(cls, p):\n        return os.path.dirname(p)\nT = K.up(K.up(HERE))\n",
            "a method that climbs from its own object":
                HERE_PY + "class P(str):\n    def up(self):\n        return P(os.path.dirname(self))\nT = P(HERE).up().up()\n",
            "a class that is made from a path":
                HERE_PY + "class K(str):\n    def __new__(cls, p):\n        return os.path.dirname(p)\nT = K(os.path.dirname(HERE))\n",
            "a class that gives back the folder above":
                HERE_PY + "class K(str):\n    def __new__(cls, p):\n        return os.path.dirname(p)\nT = K(K(HERE))\n",
            "a with block":
                HERE_PY + "import contextlib\n@contextlib.contextmanager\ndef up(p):\n    yield os.path.dirname(p)\n"
                          "with up(HERE) as a:\n    with up(a) as b:\n        pass\n",
        }
        for what, text in cases.items():
            with self.subTest(what=what):
                self.must_stop("scripts/x.py", text, MAY_WALK)
        self.must_stop("scripts/x.py", HERE_PY + "dn = getattr(os.path, 'dirname')\nT = dn(dn(dn(HERE)))\n",
                       "picked by its name in a string")
        match = (HERE_PY + "def f(x):\n    match x:\n        case [first, *rest]:\n"
                           "            return os.path.dirname(first)\nT = f([os.path.dirname(HERE)])\n")
        self.must_stop("scripts/x.py", match, MAY_WALK if sys.version_info >= (3, 10) else "cannot read")

    def test_a_helper_kept_under_another_name_is_still_followed(self):
        cases = {
            "another name": HERE_PY + UP_DEF + "f = up\nT = f(f(HERE))\n",
            "a list of helpers": HERE_PY + UP_DEF + "p = HERE\nfor step in [up, up]:\n    p = step(p)\n",
            "a dict of helpers": HERE_PY + UP_DEF + "DO = {'up': up}\nT = DO['up'](DO['up'](HERE))\n",
            "dirname with some of its values filled in":
                HERE_PY + "from functools import partial\nup = partial(os.path.dirname)\nT = up(up(HERE))\n",
            "a helper that another helper gives back":
                HERE_PY + "def make():\n" + UP_DEF.replace("\n", "\n    ").rstrip(" ").replace("def up", "    def up", 1)
                + "    return up\nu = make()\nT = u(u(HERE))\n",
            "an object that is called":
                HERE_PY + "class Up:\n    def __call__(self, p):\n        return os.path.dirname(p)\nup = Up()\nT = up(up(HERE))\n",
            "a helper handed to another helper":
                HERE_PY + UP_DEF + "def apply(f, x):\n    return f(x)\nT = apply(up, apply(up, HERE))\n",
            "a method kept under a name":
                HERE_PY + "class K:\n    def up(self, p):\n        return os.path.dirname(p)\nf = K().up\nT = f(f(HERE))\n",
            "dirname handed to map": HERE_PY + "T = list(map(os.path.dirname, map(os.path.dirname, [HERE])))\n",
            "a helper handed to map": HERE_PY + UP_DEF + "T = list(map(up, map(up, [HERE])))\n",
            "a def that is set again to a helper": HERE_PY + UP_DEF + "def keep(p):\n    return p\nkeep = up\nT = keep(keep(HERE))\n",
            "dirname handed over by keyword":
                HERE_PY + "import jobs\nT = jobs.run(job=os.path.dirname, path=os.path.dirname(HERE))\n",
            "dirname handed to reduce":
                HERE_PY + "from functools import reduce\nT = reduce(os.path.dirname, range(3), HERE)\n",
            "a lambda handed to reduce":
                HERE_PY + "from functools import reduce\nT = reduce(lambda p, _: os.path.dirname(p), range(3), HERE)\n",
        }
        for what, text in cases.items():
            with self.subTest(what=what):
                self.must_stop("scripts/x.py", text, MAY_WALK)

    def test_dirname_kept_as_a_value_stops_it(self):
        for text in (HERE_PY + "DO = {'up': os.path.dirname}\nT = DO['up'](HERE)\n",
                     HERE_PY + "STEPS = [os.path.dirname] * 3\n",
                     HERE_PY + "d = os.path.dirname\nd = str\nT = d(HERE)\n"):
            with self.subTest(text=text):
                self.must_stop("scripts/x.py", text, "`dirname` kept as a value")
        handed = ("import os, sys\nfiles = sorted(sys.argv[1:], key=os.path.dirname)\n"
                  "above = list(map(os.path.dirname, files))\nlast = max(files, key=lambda f: os.path.dirname(f))\n"
                  "os.makedirs(os.path.dirname(last), exist_ok=True)\n")
        code, got, out = self.packs({"scripts/x.py": handed})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"), handed)

    def test_a_helper_is_judged_by_what_each_call_passes_in(self):
        text = (HERE_PY + "import sys\n" + UP_DEF
                + 'A = up(os.path.join(HERE, "a", "b.txt"))\nB = up(sys.argv[1])\nC = up(HERE)\n')
        code, got, out = self.packs({"scripts/x.py": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"), text)
        self.must_stop("scripts/x.py", text + "D = up(C)\n", MAY_WALK)

    def test_one_step_up_from_a_path_it_cannot_follow_is_let_through_and_counted(self):
        files = {
            "scripts/a.py": "import argparse, os\n"
                            "args = argparse.ArgumentParser().parse_args()\n"
                            "os.makedirs(os.path.dirname(args.out), exist_ok=True)  # one step\n"
                            "q = other.parent  # one step\n",
            "scripts/b.py": "import os, sys\n"
                            "def resolve(root, rel):\n    return os.path.join(root, rel)\n"
                            "def rel(root, path):\n    return os.path.relpath(path, root)\n"
                            "def write(root, relpath):\n"
                            "    target = resolve(root, relpath)\n"
                            "    parent = os.path.dirname(target)  # one step\n"
                            "    os.makedirs(resolve(root, rel(root, parent)), exist_ok=True)\n"
                            "write(sys.argv[1], sys.argv[2])\n",
            "scripts/c.py": "import os, sys\nfrom multiprocessing import Pool\n"
                            "def render_one(job):\n"
                            "    out = os.path.dirname(job)  # one step\n"
                            "    os.makedirs(out, exist_ok=True)\n    return out\n"
                            "done = Pool(2).map(render_one, sys.argv[1:])\n",
            "scripts/d.py": "import os, sys\n"
                            "def one(a):\n"
                            "    p = os.path.dirname(a)  # one step\n"
                            "    return p\n"
                            "def two(b):\n"
                            "    a = os.path.dirname(b)  # one step\n"
                            "    return a\n"
                            "x = one(sys.argv[1])\ny = two(sys.argv[2])\n",
            "scripts/e.py": HERE_PY
                            + "with open(os.path.join(HERE, 'list.txt')) as f:\n"
                              "    for line in f.read().split():\n"
                              "        os.makedirs(os.path.dirname(line), exist_ok=True)  # one step\n"
                              "name = os.path.basename(HERE)\n"
                              "d = os.path.dirname(name)  # one step\n",
            "scripts/f.py": "import os, sys\n"
                            "for folder, folders, files in os.walk(sys.argv[1]):\n"
                            "    for name in files:\n"
                            "        up = os.path.dirname(os.path.join(folder, name))  # one step\n"
                            "head, tail = os.path.split(sys.argv[2])  # one step\n"
                            "kept = Path(*Path(sys.argv[3]).parts[:-1])  # one step\n",
            "scripts/g.py": HERE_PY + 'DATA = os.path.join(os.path.dirname(HERE), "data")\n',
        }
        code, got, out = self.packs(files)
        self.assertEqual((code, got["ready"]), (0, True), got)
        for rel, text in files.items():
            self.assertEqual((out / rel).read_text(encoding="utf-8"), text)
        want = sorted("%s:%d" % (rel, n) for rel, text in files.items()
                      for n, line in enumerate(text.splitlines(), 1) if "# one step" in line)
        self.assertEqual(sorted(self.one_steps(got)), want)
        note = [n for n in got["notes"] if ONE_STEP in n][0]
        self.assertTrue(note.startswith("%d line(s) " % len(want)), note)
        self.assertIn("unless one of those paths can be the recipe folder itself", note)
        _, got, _ = self.packs({})
        self.assertEqual(self.one_steps(got), [], "the stand-in recipe follows every path from __file__")

    def test_a_step_up_from_below_the_recipe_folder_is_no_climb(self):
        up = "os.path.dirname"
        files = {
            "scripts/a.py": RECIPE_PY + "    out = Path(top, 'out', 'a.png')\n    q = out.parent  # one step\n",
            "scripts/b.py": RECIPE_PY + "    out = top / 'out'\n    q = out.parent  # one step\n",
            "scripts/c.py": HERE_PY + "out = " + up + "(HERE) + '/out/a.png'\nq = " + up + "(out)  # one step\n",
            "scripts/d.py": HERE_PY + "out = f'{" + up + "(HERE)}/out/a.png'\nq = " + up + "(out)  # one step\n",
            # a last name is not a folder
            "scripts/e.py": HERE_PY + "name = os.path.split(" + up + "(HERE))[-1]\nq = " + up + "(name)  # one step\n",
            "scripts/f.py": HERE_PY + "head, tail = os.path.split(HERE)  # one step\nq = " + up + "(tail)  # one step\n",
            "scripts/g.py": HERE_PY + "for folder, folders, files in os.walk(" + up + "(HERE)):\n"
                            "    for name in folders + files:\n        q = " + up + "(name)  # one step\n",
            # a path that starts somewhere else is never the recipe folder
            "scripts/h.py": "import os\np = '~/.cache/tool'\nfor _ in range(9):\n    q = " + up + "(p)  # one step\n    p = q\n",
            # a test is no step, and one function's name is not another's
            "scripts/i.py": PATH_PY + "import sys\nok = Path(sys.argv[2]) in Path(sys.argv[1]).resolve().parents\n",
            "scripts/j.py": HERE_PY + "q = " + up + "(HERE)\ndef f(paths):\n"
                            "    some = [(q := os.path.join(p, 'a')) for p in paths]\n    return " + up + "(q)  # one step\nf([HERE])\n",
            "scripts/k.py": HERE_PY + "p = " + up + "(HERE)\ndef f():\n    try:\n        pass\n    except OSError as p:\n"
                            "        print(" + up + "(p.filename))  # one step\n",
        }
        code, got, out = self.packs(files)
        self.assertEqual((code, got["ready"]), (0, True), got)
        want = sorted("%s:%d" % (rel, n) for rel, text in files.items()
                      for n, line in enumerate(text.splitlines(), 1) if "# one step" in line)
        self.assertEqual(sorted(self.one_steps(got)), want)
        for rel, text in files.items():
            self.assertEqual((out / rel).read_text(encoding="utf-8"), text)

    def test_the_parts_of_a_path_are_counted_like_its_parents(self):
        top, two = "above the recipe folder", "walks up two or more folders"
        cut = "the text or the parts of a path are cut here"
        here = PATH_PY + "import os, sys\nHERE = Path(__file__).resolve().parent\n"
        for line, why in (("T = Path(*HERE.parts[:-3])\n", top), ("T = '/'.join(HERE.parts[:-2])\n", top),
                          ("T = Path(*HERE.parts[0:-3], 'tools')\n", top),
                          ("T = Path(*Path(__file__).resolve().parts[:-4]) / 'blocks' / 'b-one'\n", top),
                          ("R = Path(*HERE.parts[:-1])\nT = R.parent\n", MAY_WALK),
                          ("T = Path(*Path(sys.argv[1]).parts[:-2])\n", two), ("p = q.parts[:-1]\nr = Path(*p).parent\n", MAY_WALK),
                          ("i = HERE.parts.index('x')\n", cut), ("T = HERE.parts[:n]\n", cut), ("T = HERE.parts[:3]\n", cut),
                          ("T = HERE.parts[1:-3]\n", cut), ("T = HERE.parts[:-3:1]\n", cut), ("p = HERE.parts\nT = p[:-3]\n", cut), ("p = list(HERE.parts)\nT = p[:-3]\n", cut),
                          ("for part in HERE.parts:\n    pass\n", cut)):
            with self.subTest(line=line):
                self.must_stop("scripts/x.py", here + line, why)
        fine = here + ("a = HERE.parts[-1]\nb = HERE.parts[0]\nc = HERE.parts[-2:]\nd = 'x' in HERE.parts\ne = len(HERE.parts)\n"
                       "f = Path(*HERE.parts[:-1])\ng = Path(sys.argv[1]).parts[1]\nh = [x for x in out.parts]\nfor x in out.parts:\n    pass\n"
                       "i = '/'.join(out.parts[:2])\nj = out.parts\nk = j[:2]\nl = reply.content.parts\nfor x in l[:1]:\n    pass\n")
        code, got, out = self.packs({"scripts/x.py": fine})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"), fine)
        self.assertEqual((self.one_steps(got), self.odd_steps(got)), ([], []))

    def test_the_text_of_a_path_that_is_cut_stops_it(self):
        for line in ("T = HERE[:-8]\n", "T = HERE[:-7]\n", "T = os.path.join(HERE, name)[:-12]\n", "T = os.path.join(HERE, 'voice.mp4')[:-9]\n",
                     "T = HERE[:-len('/scripts')]\n", "T = HERE.split('/v1.0/')[0]\n",
                     "T = HERE.replace('/recipes/' + name + '/scripts', '/blocks')\n", "T = HERE.replace('recipes/r-demo', sub)\n",
                     "T = HERE.replace('/recipes/' + name + '/scripts', '/blocks/b-one')\n", "T = HERE.replace(f'recipes/{name}', 'blocks')\n",
                     "T = HERE.replace('/r-demo/', '/r-two/')\n", "T = HERE.replace('/r-3d-logo', '' + name)\n", "T = HERE.replace('recipes', 'blocks')\n",
                     "T = HERE[:HERE.rindex(os.sep)]\n", "HERE = HERE[:HERE.rindex(os.sep)]\n", "T = str(HERE)[0:-9]\n",
                     "T = HERE.split('/')\n", "T = HERE.rsplit(os.sep, 2)[0]\n", "T = HERE.partition('recipes')[0]\n", "T = HERE.rpartition('/')[0]\n",
                     "T = HERE.removesuffix('/scripts')\n", "T = HERE.replace('/scripts', '')\n",
                     "from pathlib import Path\nT = Path(__file__).as_posix().rsplit('/', 3)[0]\n", "T = f'{HERE}'.split('/recipes/')[0]\n", "T = f'{HERE}/x'[:-20]\n",
                     "T = '/'.join(HERE.split('/')[:-1])\n", "T = HERE.split('/recipes/')[0]\n", "import re\nT = re.sub('(/[^/]+){3}$', '', HERE)\n",
                     "import re\nT = re.split('/', HERE)\n", "for q in ('a',):\n    HERE = q\nHERE = os.path.dirname(HERE)\nT = HERE.split('/')\n"):
            with self.subTest(line=line):
                self.must_stop("scripts/x.py", HERE_PY + line,
                               "the text or the parts of a path are cut here; this script cannot follow where that leads. "
                               "To change the end of a file's name, use os.path.splitext(...) or .with_suffix(...)")
        fine = HERE_PY + ("a = HERE[-7:]\nb = HERE.replace(os.sep, '/')\nc = HERE.replace('scripts', 'steps').replace('//', '/').replace('/', '_').replace('scripts', sub)\nd = name[:-4]\n"
                          "e = name.split('/')\nf = name.replace('.png', '')\nimport re\ng = re.sub('x', '', name)\nh = HERE[0]\n"
                          "for part in os.path.relpath(out, HERE).split(os.sep):\n    pass\ni = out.split(os.sep)[-1]\n"
                          "F = os.path.join(HERE, 'voice.mp4')\nj = F.rsplit('.', 1)[0]\nk = F[:-4]\nl = F[:-len('.mp4')]\nm = F.replace('.mp4', '')\n"
                          "n = F.removesuffix('.mp4')\no = re.sub(r'\\.mp4$', '.wav', F)\nq = F.split('/')[-1]\nr = F.rsplit('/', 1)[1]\ns = str(F)[:60]\n"
                          "u = os.path.basename(F).split('.')[0]\nfrom pathlib import Path\nv = Path(__file__).name.rsplit('.', 1)[0]\nw = f'{F}'.partition('.mp4')[0]\n"
                          "x = os.path.join(HERE, name)[:-5]\ny = name.split('/')[1:]\nz = out.rsplit('/', 1)[0] + out.rpartition('/')[0]\n"
                          "aa = os.path.join(HERE, 'work/in', 'a.png').replace('work/in', 'out')\nab = F.replace('voice', 'r-1')\nac = F.replace('for-1', 'b')\n"
                          "ad = F.replace('my-recipes', 'x')\nae = F.replace('recipes-old', 'x')\naf = F.replace('/scripts/lib', '/' + name)\n")
        code, got, out = self.packs({"scripts/x.py": fine})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "scripts/x.py").read_text(encoding="utf-8"), fine)
        self.assertEqual((self.one_steps(got), self.odd_steps(got)), ([], []))

    def test_every_folder_above_a_path_stops_it_and_a_test_does_not(self):
        here = PATH_PY + "HERE = Path(__file__).resolve().parent\n"
        for line in ("def root(start=HERE):\n    for q in [start, *start.parents]:\n        return q\n", "for q in Path.cwd().parents:\n    pass\n",
                     "tops = list(out.parents)\n", "p = out.parents\nT = p[3]\n", "T = next(q for q in out.parents if q.name)\n"):
            with self.subTest(line=line):
                self.must_stop("scripts/x.py", here + line, "code that walks through every folder above a path")
        self.must_stop("scripts/x.py", here + "for q in HERE.parents:\n    pass\n", "walks through every folder above its own file")
        code, got, _ = self.packs({"scripts/x.py": here + "a = HERE in out.parents\nb = out not in HERE.parents\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual(self.one_steps(got), [])

    def test_a_python_file_with_another_name_is_read_as_python(self):
        climb = "from pathlib import Path\nHERE = Path(__file__).resolve().parent\nRECIPE = HERE.parent\nSHELF = RECIPE.parent\n"
        fine = HERE_PY + 'B = os.path.join(HERE, "..", "..", "..", "blocks", "b-one")\n'
        for rel, first in (("bin/render", "#!/usr/bin/env python3\n"), ("bin/render", "#!/usr/bin/python3.12 -u\n"), ("scripts/run.txt", "#!python\n"),
                           ("bin/render", "#!/usr/bin/env -S uv run --script\n"), ("bin/render", "#!/usr/bin/env pypy3\n"), ("scripts/t.pyw", "")):
            with self.subTest(rel=rel, first=first):
                self.must_stop(rel, first + climb, "above the recipe folder")
                code, got, out = self.packs({rel: first + fine})
                self.assertEqual((code, got["ready"]), (0, True), got)
                self.assertEqual((out / rel).read_text(encoding="utf-8"), first + fine.replace('"..", "..", "..", "blocks"', '"..", "blocks"'))
        self.must_stop("bin/render", "#!/usr/bin/env python3\ndef broken(:\nq = p.parent\n", "in a Python file that Python")
        self.must_stop("bin/render", "#!/usr/bin/env python3\ndef broken(:\nq = p.parts[:-3]\n", "in a Python file that Python")
        code, got, _ = self.packs({"bin/render": "#!/bin/sh\n# python: HERE.parent\n" + 'echo "$(dirname "$1")"\n'})
        self.assertEqual((code, got["ready"], self.odd_steps(got)), (0, True, ["bin/render:3"]), got)

    def test_names_set_from_each_other_too_many_times_stop_it(self):
        def chain(size, order):
            lines = ["a%d = keep(a%d)" % (n, n + 1) for n in range(size)]
            return HERE_PY + "\n".join(order(lines + ["a%d = os.path.dirname(HERE)" % size])) + "\n"
        self.must_stop("scripts/x.py", chain(260, list), "set from each other too many times")
        for size, order in ((260, lambda lines: lines[::-1]), (150, list)):
            with self.subTest(size=size):
                code, got, _ = self.packs({"scripts/x.py": chain(size, order)})
                self.assertEqual((code, got["ready"]), (0, True), got)

    def test_a_step_up_in_a_py_file_that_python_cannot_read_stops_it(self):
        for text in ("def broken(:\nT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))\n",
                     "def broken(:\nb = os.path.dirname(a)\n", "def broken(:\nq = p.parent\n",
                     "def broken(:\nfor q in p.parents:\n    pass\n"):
            with self.subTest(text=text):
                self.must_stop("scripts/x.py", text, "cannot read, so this script cannot follow it")
        code, got, _ = self.packs({"scripts/x.py": "def broken(:\nprint('no step up here')\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)

    def test_after_a_star_import_no_name_is_trusted_and_the_steps_still_count(self):
        star = "from os.path import *\nH = dirname(abspath(__file__))\n"
        self.must_stop("scripts/x.py", star + "T = dirname(dirname(H))\n", "walks up two or more folders")
        self.must_stop("scripts/x.py", star + "b = dirname(H)\nH = dirname(b)\n", MAY_WALK)
        self.must_stop("scripts/x.py", star + "T = join(H, '..', '..', '..', 'blocks')\n", 'a quoted ".."')
        self.must_stop("scripts/x.py", star + "DO = {'up': dirname}\n", "`dirname` kept as a value")
        code, got, out = self.packs({"scripts/x.py": star + "name = basename(H)\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual(self.one_steps(got), ["scripts/x.py:2"], "it is not followed, so it is counted")


# ---------------------------------------------------------------------------
# More shapes of text
# ---------------------------------------------------------------------------

class TextShapes(Studio):
    def test_a_dot_dot_glued_to_a_command_or_an_option_stops_it(self):
        cases = [
            ("run.bat", "@echo off\r\ncd..\r\n", "after something this script cannot follow"),
            ("run.bat", "chdir..\r\n", "after something this script cannot follow"),
            ("run.bat", "CD..\\x\r\n", "after something this script cannot follow"),
            ("run.cmd", "pushd..\r\n", "after something this script cannot follow"),
            ("run.ps1", "cd..\r\nGet-Content x.txt\r\n", "after something this script cannot follow"),
            ("run.sh", "cd..\n", "after something this script cannot follow"),
            ("run.sh", "tar -xzC.. -f a.tgz\n", "glued to an option"),
            ("run.sh", "tar -xC.. -f a.tar\n", "glued to an option"),
            ("run.sh", "echo x >../out.txt\n", "cannot tell where it starts from"),
            ("run.bat", "dir..\r\n", "glued to a command"),
            ("run.bat", "DIR..\r\n", "glued to a command"),
            ("run.bat", "type..\\x.txt\r\n", "glued to a command"),
        ]
        for rel, text, why in cases:
            with self.subTest(text=text):
                self.must_stop(rel, text, why)
        safe = {"run.bat": "echo wait... and abcd.. and mkdir... x\r\nrem cd...\r\n", "run.sh": "echo abcd.. scd.. -ab...\n"}
        code, got, out = self.packs(safe)
        self.assertEqual((code, got["ready"]), (0, True), got)
        for rel, text in safe.items():
            self.assertEqual((out / rel).read_bytes(), text.encode("utf-8"))

    def test_a_text_file_that_is_not_utf8_stops_it(self):
        latin = b"#!/bin/bash\n# caf\xe9\ncd ../..\n"
        wide = "cd ..\\..\r\n".encode("utf-16-le")
        self.must_stop("run.sh", latin, "is not UTF-8 text")
        self.must_stop("run.ps1", b"\xff\xfe" + wide, "starts with a UTF-16 or UTF-32 mark")
        self.must_stop("run.ps1", wide, "holds a NUL character, or it is text that is not UTF-8")
        self.must_stop("RUN.PS1", wide, "holds a NUL character, or it is text that is not UTF-8")
        self.must_stop("notes", b"\xfe\xff" + "cd ../..".encode("utf-16-be"), "starts with a UTF-16 or UTF-32 mark")
        picture = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe"
        code, got, out = self.packs({"art/x.png": picture})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "art/x.png").read_bytes(), picture, "a picture is not text, so it is copied as it is")
        code, got, out = self.packs({"run.sh": latin}, "--leave-out", "run.sh")
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertFalse((out / "run.sh").exists())
        code, got, out = self.packs({"run.sh": latin}, "--keep-as-is", "run.sh")
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.sh").read_bytes(), latin)
        code, got = run_json("--check", out, "--keep-as-is", "run.sh")
        self.assertEqual((code, got["problems"]), (0, []), got)
        code, got = run_json("--check", out)
        self.assertEqual(code, 1, got)
        self.assertTrue(any(line.startswith("run.sh is not UTF-8 text") for line in got["problems"]), got["problems"])

    def test_the_top_of_this_repository_in_the_code_of_a_page_stops_it(self):
        fence = "`" * 3
        cases = [
            "Run `cd $RECIPE_DIR/../.. && python3 tools/build_index.py` now.\n",
            "Run this:\n\n    cd $RECIPE_DIR/../.. && python3 tools/build_index.py\n\nThen go on.\n",
            "Run this:\n\n\tls $RECIPE_DIR/../..\n",
            "<pre>cd $RECIPE_DIR/../.. && ls tools</pre>\n",
            "Run:\n\n" + fence + "bash\necho one\n    " + fence + "\ncd $RECIPE_DIR/../.. && ls tools\n" + fence + "\n",
            "Then cd $RECIPE_DIR/../.. and look.\n",
            "Then look in $RECIPE_DIR/../.. && go on.\n",
            "Then ls -la $RECIPE_DIR/../.. and look.\n",
            "Then list $RECIPE_DIR/../.. > list.txt\n",
            "Set X=$RECIPE_DIR/../.. and go on.\n",
            "Run this:\n\n\tRead $RECIPE_DIR/../.. first.\n",
            fence + "\n~~~\nRead `$RECIPE_DIR/../..`.\n" + fence + "\n",
            fence + "\necho one\n    " + fence + "\nRead `$RECIPE_DIR/../..`.\n" + fence + "\n",
            "Use `python3 x.py\n--top $RECIPE_DIR/../..` to run it.\n",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.must_stop("steps/02-more.md", text, "the top of this repository")
        self.must_stop("steps/02-more.md", "<code>ls $RECIPE_DIR/../..</code>\n", "above the recipe folder")
        words = "The top of the studio is <recipe>/../.. for this page.\nRead nothing outside `$RECIPE_DIR/../..`.\n"
        quoted = "Read nothing outside `\"$RECIPE_DIR/../..\"`. Use `a` in $RECIPE_DIR/../.. and `b`.\n"
        code, got, out = self.packs({"steps/02-more.md": quoted + "Run `python3 <recipe folder>/../../blocks/b-one/run.py`.\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"),
                         quoted.replace("/../..", "") + "Run `python3 <recipe folder>/blocks/b-one/run.py`.\n")
        code, got, out = self.packs({"steps/02-more.md": words})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), words.replace("/../..", ""))
        note = [n for n in got["notes"] if n.startswith("In the words of a page, ")]
        self.assertEqual(len(note), 1, got["notes"])
        self.assertTrue(note[0].startswith("In the words of a page, 3 path(s) "), note[0])
        for where in ("steps/01-make.md:6", "steps/02-more.md:1", "steps/02-more.md:2"):
            self.assertIn(where, note[0])

    def test_a_fence_that_is_never_closed_is_code_to_the_end_of_the_page(self):
        fence = "`" * 3
        page = "Run this:\n\n" + fence + "bash\necho one\n"
        path = "\nRead nothing outside `$RECIPE_DIR/../..`.\n"
        self.must_stop("steps/02-more.md", page + path, "steps/02-more.md:6: a path to the top of this repository")
        closed = page + fence + "\n" + path
        code, got, out = self.packs({"steps/02-more.md": closed})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), closed.replace("/../..", ""))

    def test_a_whole_folder_or_a_built_name_is_named_in_the_report(self):
        def picked(files):
            code, got, _ = self.packs(files)
            self.assertEqual((code, got["ready"]), (0, True), got)
            notes = [n for n in got["notes"] if n.startswith("A variable or a pattern picks the block or effect at ")]
            self.assertLessEqual(len(notes), 1, got["notes"])
            return re.findall(r"[A-Za-z0-9_./-]+:[0-9]+", notes[0]) if notes else []

        self.assertEqual(picked({"run.sh": 'B="$RECIPE_DIR/../../blocks"\nfor n in one two; do python3 "$B/b-$n/run.py"; done\n'}),
                         ["run.sh:1", "run.sh:2"])
        self.assertEqual(picked({"run.sh": 'BLOCKS_DIR="$RECIPE_DIR/../../blocks"\npython3 "$BLOCKS_DIR/$WHICH/run.py"\n'}),
                         ["run.sh:2"])
        self.assertEqual(picked({"run.sh": "cp -r ../../blocks /tmp/all\n"}), ["run.sh:1"])
        self.assertEqual(picked({"run.sh": 'cat "$EFFECTS_DIR/$WHICH/effect.json"\n'}), ["run.sh:1"])
        self.assertEqual(picked({"run.sh": 'echo "look #1" "$BLOCKS_DIR/$WHICH"\n'}), ["run.sh:1"], "that # starts no comment")
        self.assertEqual(picked({"render.mjs": "const run = 'b-' + name;\n"}), ["render.mjs:1"])
        usual = ('BLOCKS_DIR="$RECIPE_DIR/../../blocks"   # the blocks (b-*)\nEFFECTS_DIR="$RECIPE_DIR/../../effects"\n'
                 '# found at ../../blocks/ in this repository\npython3 "$BLOCKS_DIR/b-one/run.py"\n')
        usual += 'PYTHONPATH="$RECIPE_DIR/../../effects" python3 x.py\n'
        self.assertEqual(picked({"run.sh": usual, "scripts/x.py": "# the blocks (b-*) are found by name\nX = 1\n",
                                 "Makefile": "# the blocks (b-*) are found by name\nall:\n\techo ok\n"}), [],
                         "the usual lines name the whole folder, and a comment runs nothing")

    def test_a_note_names_six_places_and_counts_the_rest(self):
        for count, end in ((6, "run.sh:6"), (7, "run.sh:6 and 1 more")):
            with self.subTest(count=count):
                _, got, _ = self.packs({"run.sh": "cp -r ../../blocks /tmp/all\n" * count})
                note = [n for n in got["notes"] if n.startswith("A variable or a pattern picks the block or effect at ")]
                self.assertEqual(note[0].split(" at ", 1)[1].split(", or the path there ")[0],
                                 ", ".join("run.sh:%d" % n for n in range(1, 6)) + ", " + end)

    def test_an_import_in_a_web_page_is_read_like_one_in_javascript(self):
        self.must_stop("page.html", "<script type=\"module\">import { x } from '../../blocks/b-one/lib.mjs';</script>\n",
                       "an import that reaches above the recipe folder")
        page = "<script type=\"module\">import { x } from '../lib/x.mjs';</script>\n"
        inside = {"web/page" + suffix: page for suffix in (".html", ".htm", ".xhtml", ".vue", ".svelte", ".astro")}
        code, got, out = self.packs(dict(inside, **{"lib/x.mjs": "export const x = 1;\n"}))
        self.assertEqual((code, got["ready"]), (0, True), got)
        for rel in inside:
            self.assertEqual((out / rel).read_text(encoding="utf-8"), page, rel)

    def test_a_dot_dot_in_a_search_and_replace_pattern_stops_it(self):
        for line in ("sed -i 's|../../blocks|vendor|' x.txt\n", "perl -pi -e 's#../../effects#fx#' x.txt\n",
                     "echo x | sed 'y|../../blocks|abcdefghijkl|'\n"):
            with self.subTest(line=line):
                self.must_stop("run.sh", line, "inside a search-and-replace pattern")

    def test_only_an_address_on_another_computer_is_a_web_address(self):
        for line in ("export DATABASE_URL=sqlite:///../../secrets.db\n", "pip install git+file:///../../tools\n"):
            with self.subTest(line=line):
                self.must_stop("run.sh", line, '".."')
        text = "pip install git+https://example.com/a/../b\naws s3 cp s3://bucket/a/../b .\nrsync rsync://host/a/../b .\n"
        code, got, out = self.packs({"run.sh": text})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.sh").read_text(encoding="utf-8"), text)

    def test_a_default_for_the_recipe_folder_is_another_variable(self):
        self.must_stop("run.sh", 'python3 "${OTHER:-$RECIPE_DIR}/../../blocks/b-one/run.py"\n',
                       "after something this script cannot follow")

    def test_python_inside_a_shell_script_is_read_as_text(self):
        for path, why in ((".parents[1]", "walks up two or more folders"), (".parents[ 2 ]", "walks up two or more folders"),
                          (".parents [n]", "without a plain number")):
            with self.subTest(path=path):
                text = "python3 - <<'EOF'\nfrom pathlib import Path\nprint(Path('a/b/c')%s)\nEOF\n"
                self.must_stop("run.sh", text % path, why)
        code, got, _ = self.packs({"run.sh": "python3 - <<'EOF'\nfrom pathlib import Path\nprint(Path('a/b').parents[0])\nEOF\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)

    def test_a_step_up_it_does_not_follow_is_named_in_the_report(self):
        fence = "Run:\n\n```%s\n%s```\n"
        named = (("run.sh", 'T="$(dirname "$(dirname "$X")")"\n'), ("run.sh", 'd=$(dirname "$d")\n'), ("run.sh", "T=${X%/*/*}\n"), ("run.sh", "T=${0%/*/*}\n"),
                 ("run.sh", "ls | xargs -n1 dirname\n"), ("run.sh", "mkdir -p out\ndirname \"$X\"\n"), ("run.sh", "mkdir -p out; dirname \"$X\"\n"), ("run.sh", 'mkdir -p out && cd "$(dirname "$X")"\n'), ("run.sh", "p=$(python3 -c 'print(q.parent)')\n"), ("run.zsh", "T=${0:A:h:h}\n"), ("run.zsh", "T=$X:h\n"),
                 ("Makefile", "T := $(dir $(HERE))\n"), ("run.ps1", "$t = Split-Path -Parent $x\r\n"), ("run.ps1", "$t = (Get-Item $x).Parent\r\n"),
                 ("run.ps1", "$t = [IO.Path]::GetDirectoryName($x)\r\n"), ("run.ps1", "$t = [IO.Directory]::GetParent($x)\r\n"),
                 ("run.bat", 'for %%I in ("%X%") do set "T=%%~dpI"\r\n'), ("run.bat", "set T=%~dp1\r\n"),
                 ("a.js", "const T = path.dirname(d);\n"), ("a.js", "const U = 'https://a.b/c', T = path.dirname(d);\n"), ("a.js", "const { dirname: up } = path;\n"), ("a.js", "const T = path.parse(d).dir;\n"),
                 ("a.js", "const T = __dirname.split(path.sep).slice(0, -3).join(path.sep);\n"), ("a.rb", "T = File.dirname(x)\n"), ("a.go", "t := filepath.Dir(x)\n"),
                 ("nb.ipynb", '{"source": ["p = Path.cwd().parent\\n"]}\n'),
                 ("steps/02-more.md", fence % ("python", "shelf = here.parent\n")), ("steps/02-more.md", fence % ("python", "top = here.parts[:-2]\n")),
                 ("steps/02-more.md", fence % ("bash", 'cd "$(dirname "$PWD")"\n')),
                 ("steps/02-more.md", 'Run `cd "$(dirname "$PWD")"` first.\n'), ("steps/02-more.md", "Go up:\n\n    top = here.parent\n"),
                 ("scripts/x.py", "import sys\nRUN = [sys.executable, '-c', 'import os; d=os.path.dirname; print(d(d(p)))']\n"),
                 ("scripts/x.py", "import os\nT = p.split(os.sep)[:-2]\n"), ("scripts/x.py", "import os\nT = p.rsplit(os.path.sep, 2)[0]\n"),
                 ("scripts/x.py", "T = p.parts[:n]\n"), ("scripts/x.py", "import sys\nparts = Path(sys.argv[0]).parts\nT = Path(*parts[:-4])\n"),
                 ("steps/02-more.md", fence % ("python", "top = Path('x') \\\n    .resolve() \\\n    .parent\n")),
                 ("steps/02-more.md", fence % ("python", "top = (Path('x')\n    .parent / 'blocks')\n")), ("steps/02-more.md", fence % ("python", "top = (Path('x')\n    .parent)\n")),
                 ("steps/02-more.md", fence % ("python", "top = (Path('x')\r\n    .parents[0])\r\n")), ("steps/02-more.md", fence % ("python", "top = Path('x') \\\r\n    .parent\r\n")),
                 ("steps/02-more.md", fence % ("python", "top = Path('x') \\\n    .parent  # one up\n")),
                 ("steps/02-more.md", fence % ("python", "top = (Path('x')\n    .parent if up else Path('y'))\n")), ("steps/02-more.md", fence % ("python", "top = (Path('x')\n    .parent or Path('y'))\n")),
                 ("scripts/x.py", "T = '/'.join(p.split('/')[:-n])\n"),
                 ("scripts/x.py", "T = p.split('/recipes/')[0]\n"), ("scripts/x.py", "T = '/'.join(p.split('/')[:-3])\n"),
                 ("scripts/x.py", "RUN = f'cd \"$(dirname \"{out}\")\" && ls'\n"), ("scripts/x.py", "RUN = f\"node -e 'const p = require(1).dirname(d)' {n}\"\n"),
                 ("scripts/x.py", "RUN = \'\'\'ls\ncd \"$(dirname \"$D\")\" \'\'\'\n"),
                 ("run.sh", "T=${1%/*}\n"), ("run.sh", "T=${BASH_SOURCE[0]%/*/*}\n"), ("run.sh", "T=${BASH_SOURCE%/*/*}\n"),
                 ("run.sh", "T=${BASH_SOURCE[0]%%recipes/*}\n"), ("run.sh", "T=${0%recipes/*}\n"), ("run.sh", "T=`dirname \\`pwd\\``\n"), ("run.sh", "T=`dirname $X`\n"),
                 ("run.sh", 'mkdir -p "$(dirname "$(dirname "$X")")/shared"\n'), ("a.mjs", "mkdir(dirname(out)).then(() => copyFile(join(dirname(HERE), 'x'), out));\n"),
                 ("a.mjs", "mkdir('work').then(() => copyFile(join(dirname(HERE), 'x'), out));\n"),
                 ("run.ps1", "New-Item -Path ([IO.Directory]::GetParent($x).Parent.FullName + '/y')\r\n"),
                 ("run.sh", 'mkdir -p "${X%/*/*}/shared"\n'), ("run.sh", "mkdir -p `dirname \\`dirname $X\\``\n"),
                 ("run.sh", "T=${HERE%%recipes/*}\n"), ("run.sh", 'T="$(dirname $(dirname $0))"\n'),
                 ("a.mjs", "import { dirname as up } from 'node:path';\n"), ("a.js", "const { join, dirname: up } = require('path');\n"),
                 ("a.js", "const { dir } = path.parse(d);\n"), ("a.js", "const T = __dirname.replace(/recipes.*/, '');\n"),
                 ("a.js", "const T = __dirname.slice(0, -20);\n"), ("a.js", "const T = d.split('/').slice(0, -3).join('/');\n"),
                 ("a.js", "const T = d.split('/recipes/')[0];\n"), ("a.php", "$t = dirname(__FILE__, 3);\n"),
                 ("Makefile", "T := $(dir $(patsubst %/,%,$(HERE)))\n"))
        for rel, text in named:
            with self.subTest(rel=rel, text=text):
                code, got, out = self.packs({rel: text})
                self.assertEqual((code, got["ready"]), (0, True), got)
                self.assertEqual((out / rel).read_bytes(), text.encode("utf-8"))
                at = max(n for n, line in enumerate(text.split("\n"), 1) if line.strip("`"))
                self.assertEqual(odd_steps(self, got), ["%s:%d" % (rel, at)])
        fine = {"run.sh": 'HERE="$(cd "$(dirname "$0")" && pwd)"\nA=$(dirname -- "${BASH_SOURCE[0]}")\nB=$(dirname "$(realpath "$0")")\nC=${0%/*}\n'
                          'D=$(dirname $BASH_SOURCE)\nE=$(dirname "$(readlink -f "$0")")\ndirname=x  # dirname "$d"\nff="crop=$W:h=9:x=${X}:hue"\nF=${X%.png}\n'
                          'mkdir -p "$(dirname "$OUT")"\nmkdir -p `dirname $A`\nmkdir -p "${A%/*}"\nG=${X%/}\nH=${BASH_SOURCE[0]%/*}\nI=${BASH_SOURCE%/*}\nJ=${0%.sh}\nK=${0%/}\n',
                "Makefile": "HERE := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))\nSAME := $(dir $(lastword $(MAKEFILE_LIST)))\n", "look.css": ".parent { color: red; }\n.card.parent { color: blue; }\n",
                "run.zsh": "HERE=${0:A:h}\n", "run.ps1": "$h = Split-Path -Parent $MyInvocation.MyCommand.Path\r\n$n = Split-Path $x -Leaf\r\nNew-Item -ItemType Directory -Force (Split-Path -Parent $out) | Out-Null\r\n",
                "run.bat": "cd /d %~dp0\r\nfor %%I in (*) do echo %%~dpnxI %%~nI\r\nmkdir %~dp1\\a\r\nmkdir %~dp2\\b\r\n",
                "a.mjs": "import { dirname, join } from 'node:path';\nconst HERE = dirname(fileURLToPath(import.meta.url));\nconst B = path.dirname(__filename);\n"
                         "node.parent.add(node.parts);\nfor (const part of rel.split(path.sep)) {}\nconst __dirname = HERE;\nconst D = path.resolve(__dirname);\n"
                         "const E = import.meta.dirname;\nconst F = path.dirname(new URL(import.meta.url).pathname);\nmkdirSync(path.dirname(out), { recursive: true });\n"
                         "// path.dirname(x) is the folder\n/* or\n * path.dirname(y)\n */\n",
                "a.rb": "H = File.dirname(__FILE__)\n", "data.json": '{"dirname": "x"}\n',
                "steps/02-more.md": "The dirname of a file, or its .parent, is the folder above it. In code that is `dirname`.\n"
                                    "\n```python\nparts = reply.content.parts\nos.makedirs(os.path.dirname(out), exist_ok=True)\n```\n\n```css\n.parent { color: red; }\n.parent, .card { margin: 0; }\n"
                                    ".parent img { margin: 0; }\n.parent-box { margin: 0; }\n.parent[data-x] { margin: 0; }\n.parent\n{ margin: 0; }\n.parent #x { margin: 0; }\n```\n",
                "assets/a.svg": "<svg xmlns=\"http://www.w3.org/2000/svg\"><style>\n.parent path { fill: red; }\n</style></svg>\n",
                "scripts/x.py": '"""Take os.path.dirname(x) here."""\n# and x.parent there\nKEY = "dirname"\nparts = p.parts\nwords = reply.content.parts\n'
                                "if parts[:2] == ('a', 'b') or parts[-1] == 'c' or name[:2] == 'x' or parts[1:] or parts[:-1] == words:\n    pass\n"
                                "CMD = 'mkdir -p \"$(dirname \"%s\")\"' % out\n"}
        code, got, out = self.packs(fine)
        self.assertEqual((code, got["ready"], odd_steps(self, got)), (0, True, []), got["notes"] if "notes" in got else got)
        for rel, text in fine.items():
            self.assertEqual((out / rel).read_bytes(), text.encode("utf-8"), rel)
        both = 'd=$(dirname "$d")\necho\nd=$(dirname "$d"); e=$(dirname "$d")\n'
        _, got, _ = self.packs({"b.sh": both, "a.sh": both})
        self.assertEqual(odd_steps(self, got), ["a.sh:1", "a.sh:3", "b.sh:1", "b.sh:3"], "each line once, and every one is named")

    def test_the_top_of_a_git_repository_stops_it(self):
        why = "the top of whatever git repository the files are in"
        for rel, text in (("run.sh", "ROOT=$(git rev-parse --show-toplevel)\n"), ("run.sh", "cd ./$(git rev-parse --show-cdup)\n"),
                          ("steps/02-more.md", "```bash\ncd \"$(git rev-parse --show-toplevel)\"\n```\n"),
                          ("scripts/x.py", "TOP = run(['git', 'rev-parse', '--show-toplevel'])\n")):
            with self.subTest(text=text):
                self.must_stop(rel, text, why)
        code, got, _ = self.packs({"run.sh": "# not: git rev-parse --show-toplevel\necho --show-toplevel-x\n",
                                   "scripts/x.py": "# not: git rev-parse --show-toplevel\nx = 1\n"})
        self.assertEqual((code, got["ready"], odd_steps(self, got)), (0, True, []), got)
        code, got, _ = self.packs({"steps/02-more.md": "Never use --show-toplevel.\n\nDo not run `git rev-parse --show-toplevel` here.\n"})
        self.assertEqual((code, got["ready"], odd_steps(self, got)), (0, True, ["steps/02-more.md:1", "steps/02-more.md:3"]), "words can send a bot there or warn about it")

    def test_a_path_to_blocks_starts_with_a_dot_so_no_tool_takes_it_for_a_package(self):
        run, old, bare, dot = "b-one/run.py", "../../blocks/", "blocks/", "./blocks/"
        page = "Run:\n\n```js\nrequire.resolve('%s')\n```\n"
        cases = (("a.js", "const p = require.resolve('%s');\n", dot), ("a.mjs", "const p = import.meta.resolve(\"%s\");\n", dot), ("a.cjs", "load(`%s`);\n", dot),
                 ("a.ts", "new Worker('%s');\n", dot), ("page.html", '<script type="importmap">{"imports": {"x": "%s"}}</script>\n', dot),
                 ("page.html", "<img src=%s>\n", dot), ("tsconfig.json", '{"extends": "%s"}\n', dot), ("package.json", '{"x": "file:%s"}\n', dot),
                 ("steps/02-more.md", page, dot), ("steps/02-more.md", page.replace("require.resolve", "require"), dot),
                 ("steps/02-more.md", "Run `python3 %s` now.\n", dot), ("steps/02-more.md", "Read `%s` now.\n", dot), ("run.sh", 'python3 "%s"\n', dot),
                 ("run.sh", "npm install %s\n", dot), ("run.sh", "node -e \"console.log(require.resolve('%s'))\"\n", dot),
                 ("x.yaml", 'run: "%s"\n', dot), ("scripts/x.py", "RUN = ['node', '-e', \"require('%s')\"]\n", dot),
                 ("run.sh", 'python3 "$RECIPE_DIR/%s"\n', bare), ("scripts/x.py", "RUN = f'{RECIPE_DIR}/%s'\n", bare))
        for rel, text, new in cases:
            with self.subTest(rel=rel, text=text):
                code, got, out = self.packs({rel: text % (old + run)})
                self.assertEqual((code, got["ready"]), (0, True), got)
                self.assertEqual((out / rel).read_text(encoding="utf-8"), text % (new + run))
                self.assertIn("b-one", got["uses"]["blocks"])
        manifest = dict(MANIFEST, note="../../blocks/b-one/run.py")
        code, got, out = self.packs({"manifest.json": json.dumps(manifest)})
        self.assertEqual(json.loads((out / "manifest.json").read_text(encoding="utf-8"))["note"], "blocks/b-one/run.py", "CFW refuses a . in a path there")
        self.must_stop("a.mjs", "const m = await import(`../../blocks/b-one/${n}.mjs`);\n", "an import that reaches above the recipe folder")

    def test_a_link_from_a_page_in_a_folder_is_changed_to_the_copied_block(self):
        page = "Read [the spare](../../../blocks/b-spare/README.md) and [../../../effects/e-spare/](../../../effects/e-spare/).\n"
        code, got, out = self.packs({"steps/02-more.md": page, "a/b/c.md": "See [it](../../../../blocks/b-two/README.md#x).\n", "scripts/x.py": "x = 1\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), page.replace("../../../", "../"))
        self.assertTrue((out / "steps" / "../blocks/b-spare/README.md").is_file() and (out / "steps" / "../effects/e-spare").is_dir())
        self.assertEqual((out / "a/b/c.md").read_text(encoding="utf-8"), "See [it](../../blocks/b-two/README.md#x).\n")
        self.assertIn("b-spare", got["uses"]["blocks"])
        self.assertIn("e-spare", got["uses"]["effects"])
        left = "See [a](../../../docs/DESIGN.md), [b](../../../blocks/README.md) and [c](../../../../blocks/b-one/README.md).\n"
        code, got, out = self.packs({"steps/02-more.md": left})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "steps/02-more.md").read_text(encoding="utf-8"), left)
        self.assertTrue(any(n.startswith("5 link(s) to pages of this repository") for n in got["notes"]), got["notes"])
        self.must_stop("steps/02-more.md", "Run ../../../blocks/b-one/run.py now.\n", "points above the recipe folder")
        code, got, _ = self.packs({"steps/02-more.md": "See [a](../../../blocks/b-gone/README.md).\n"})
        self.assertEqual(code, 2, "a block that is not here stops it, however it is named")

    def test_two_steps_up_in_powershell_stop_it(self):
        self.must_stop("run.ps1", "$top = (Get-Item $PSScriptRoot).Parent.Parent.FullName\r\n", "walks up two or more folders")
        once = "$up = (Get-Item $PSScriptRoot).Parent.FullName\r\n"
        code, got, out = self.packs({"run.ps1": once})
        self.assertEqual((code, got["ready"]), (0, True), got)
        self.assertEqual((out / "run.ps1").read_bytes(), once.encode("utf-8"))


# ---------------------------------------------------------------------------
# Text that looks like a key
# ---------------------------------------------------------------------------

def made_of(*parts):
    """A value put together when the test runs, so that no key-shaped text sits in this file."""
    return "".join(parts)


KEY_SHAPES = [
    ("cfw_render_key", made_of("cfw_", "render_", "a" * 16)),
    ("cfw_key", made_of("cfw", "_", "b" * 16)),
    ("anthropic_key", made_of("sk-", "ant-", "c" * 20)),
    ("secret_key", made_of("sk", "-", "d" * 20)),
    ("stripe_key", made_of("sk_", "live", "_", "e" * 16)),
    ("stripe_key", made_of("sk_", "test", "_", "e" * 16)),
    ("aws_access_key", made_of("AK", "IA", "F" * 16)),
    ("aws_access_key", made_of("AS", "IA", "0" * 16)),
    ("github_token", made_of("gh", "p_", "g" * 30)),
    ("github_token", made_of("github", "_pat_", "h" * 40)),
    ("slack_token", made_of("xox", "b-", "1" * 10)),
    ("google_api_key", made_of("AI", "za", "i" * 35)),
    ("private_key", made_of("-----BEGIN RSA ", "PRIVATE KEY-----")),
    ("url_password", made_of("https://user", ":", "secret", "@example.com/x")),
    ("url_password", made_of("x://u", ":", "\U0001f600" * 3, "@h")),  # CFW counts each of these as two
    ("brand_key_name", made_of("CFW_", "BRAND_KEY")),
    ("jwt", made_of("eyJ", "j" * 10, ".", "eyJ", "k" * 10, ".", "l" * 10)),
]
NOT_KEYS = [
    'os.environ["HEYGEN_KEY"]', "token = get_token()", made_of("di", "sk-", "encryption-settings-", "x" * 12),
    made_of("cfw", "_", "b" * 15), made_of("AK", "IA", "F" * 15), made_of("sk_", "live", "_", "e" * 15),
    "https://example.com/a:b@c", "http://localhost:8080/x@y", made_of("x://u", ":", "\U0001f600" * 2, "p@h"),
    made_of("https://user", ":", "secre", "@example.com"), made_of("eyJ", "j" * 9, ".", "eyJ", "k" * 10, ".", "l" * 10),
    made_of("eyJ", "j" * 10, ".", "eyJ", "k" * 10, ".", "l" * 9), made_of("-----BEGIN ", "PUBLIC KEY-----"),
    made_of("gh", "p_", "g" * 29), made_of("xox", "b-", "1" * 9), made_of("AI", "za", "i" * 34), "CFW_BRAND_ID",
]


class Keys(Studio):
    def test_a_file_with_text_that_looks_like_a_key_stops_it_and_the_key_is_not_printed(self):
        for kind, value in KEY_SHAPES:
            with self.subTest(kind=kind, shape=value[:6]):
                code, got, out = self.packs({"notes.txt": "one\r\ntwo\rthree\nfour %s\n" % value})
                self.assertEqual(code, 2, got)
                self.assertFalse(out.exists(), "it stopped, but it wrote the folder")
                mine = [line for line in got["stopped"] if line.startswith("notes.txt: line 4 ")]
                self.assertEqual(len(mine), 1, got["stopped"])
                self.assertIn("CFW_BRAND_KEY" if kind == "brand_key_name" else "(%s)" % kind, mine[0])
                self.assertIn("--leave-out PATH", got["hint"])
                if kind != "brand_key_name":
                    self.assertNotIn(value, json.dumps(got, ensure_ascii=False), "the report must never hold the key")

    def test_the_plain_report_does_not_print_the_key_either(self):
        value = KEY_SHAPES[4][1]
        write(self.recipe / "notes.txt", "x = %s\n" % value)
        code, out, err = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1", "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("notes.txt: line 1 holds what looks like a key or a password (stripe_key)", err)
        self.assertNotIn(value, out + err)

    def test_text_that_only_names_a_key_is_fine(self):
        code, got, _ = self.packs({"notes.txt": "\n".join(NOT_KEYS) + "\n"})
        self.assertEqual((code, got["ready"]), (0, True), got)
        for value in NOT_KEYS:
            with self.subTest(value=value[:12]):
                self.assertIsNone(pack_recipe.scan_for_keys(value))

    def test_a_key_is_found_however_the_file_is_written(self):
        value = KEY_SHAPES[6][1]
        ways = {
            "UTF-16, low byte first": ("note: " + value).encode("utf-16-le"),
            "UTF-16 with a byte order mark": b"\xff\xfe" + value.encode("utf-16-le"),
            "UTF-16, high byte first": ("note: " + value).encode("utf-16-be"),
            "UTF-16 with a byte order mark, high byte first": b"\xfe\xff" + value.encode("utf-16-be"),
            "UTF-16 that starts one byte late": b"x" + ("note: " + value).encode("utf-16-le"),
            "UTF-32": ("note: " + value).encode("utf-32-le"),
            "after a byte that is not text": b"\xff\xfe\xfd " + value.encode("ascii"),
            "after a byte order mark": b"\xef\xbb\xbf" + value.encode("ascii"),
            "in a file with a zero byte": b"PNG\x00" + value.encode("ascii"),
        }
        for how, data in ways.items():
            with self.subTest(how=how):
                self.assertEqual(pack_recipe.scan_bytes_for_keys(data), ("aws_access_key", 1))
                code, got, out = self.packs({"assets/card.bin": data})
                self.assertEqual(code, 2, got)
                self.assertTrue(any(line.startswith("assets/card.bin: line 1 ") for line in got["stopped"]), got["stopped"])
        self.assertIsNone(pack_recipe.scan_bytes_for_keys(b"\x00\x01\x02 no key here \xff"))
        self.assertIsNone(pack_recipe.scan_bytes_for_keys(b""))

    def test_utf16_text_is_read_as_utf16_and_not_only_with_its_zero_bytes_taken_out(self):
        # U+2F2F is the two bytes "//" in UTF-16. With the zero bytes taken out, the password is cut in two.
        start, host = made_of("https://user", ":", "pa", "\u2f2f", "ssword", "@"), "example.com"
        other = "\u4e2d\u6587" * 150  # so few zero bytes that only the mark says it is UTF-16
        ways = {
            "low byte first": (start + host).encode("utf-16-le"),
            "high byte first": (start + host).encode("utf-16-be"),
            "one byte late, high byte first": b"x" + start.encode("utf-16-be"),
            "one byte late, low byte first": b"x" + start.encode("utf-16-le"),
            "a mark and mostly other letters, low byte first": b"\xff\xfe" + (other + start + host).encode("utf-16-le"),
            "a mark and mostly other letters, high byte first": b"\xfe\xff" + (other + start + host).encode("utf-16-be"),
        }
        for how, data in ways.items():
            with self.subTest(how=how):
                self.assertEqual(pack_recipe.scan_bytes_for_keys(data), ("url_password", 1))
        self.assertIsNone(pack_recipe.scan_bytes_for_keys((other + start + host).encode("utf-16-le")),
                          "no mark and too few zero bytes: CFW does not read this as UTF-16 either")

    def test_a_key_in_a_copied_block_stops_it_too(self):
        code, got = self.pack()
        self.assertEqual(code, 0)
        write(self.root / "blocks/b-one/notes.txt", "k = %s\n" % KEY_SHAPES[10][1])
        lines = self.stops(out=self.top / "again")
        self.assertTrue(any(line.startswith("blocks/b-one/notes.txt: line 1 ") and "(slack_token)" in line
                            for line in lines), lines)

    def test_check_finds_a_key_put_in_after_packing(self):
        self.pack()
        write(self.out / "notes.txt", "a\nb\nk = %s\n" % KEY_SHAPES[11][1])
        code, got = run_json("--check", self.out)
        self.assertEqual((code, got["ready"]), (1, False))
        self.assertEqual([p for p in got["problems"] if p.startswith("notes.txt: line 3 ")][0].count("(google_api_key)"), 1)
        self.assertNotIn(KEY_SHAPES[11][1], json.dumps(got))

    def test_the_patterns_are_cfws_in_cfws_order(self):
        self.assertEqual([kind for kind, _ in pack_recipe.KEY_PATTERNS],
                         ["cfw_render_key", "cfw_key", "anthropic_key", "secret_key", "stripe_key", "aws_access_key",
                          "github_token", "github_token", "slack_token", "google_api_key", "private_key",
                          "url_password", "brand_key_name"])
        both = made_of("cfw_", "render_", "a" * 16)  # two patterns fit: the first one names it, as in CFW
        self.assertEqual(pack_recipe.scan_for_keys("x\n" + both), ("cfw_render_key", 2))
        self.assertEqual(pack_recipe.scan_for_keys(made_of("sk-", "ant-", "c" * 20)), ("anthropic_key", 1))
        self.assertIsNone(pack_recipe.scan_for_keys(made_of("https://user:pass", "\u00a0", "word@example.com")),
                          "a space of any kind ends the password, as in CFW")
        self.assertIsNone(pack_recipe.scan_for_keys(made_of("https://user:pass", "\ufeff", "word@example.com")))
        self.assertEqual(pack_recipe.scan_for_keys(made_of("https://user:pass", "\x1f", "word@example.com")),
                         ("url_password", 1), "U+001F is a space to Python and not to CFW")


# ---------------------------------------------------------------------------
# Where it writes, what it follows and what it prints
# ---------------------------------------------------------------------------

def link(target, at):
    """Make a link, or skip the test on a system that cannot."""
    try:
        os.symlink(target, at, target_is_directory=Path(target).is_dir())
    except (OSError, NotImplementedError, AttributeError):
        raise unittest.SkipTest("this system cannot make links here")


class Careful(Studio):
    def test_a_folder_is_known_by_the_disk_not_by_how_it_is_spelled(self):
        below = pack_recipe._below
        self.assertEqual(below(self.root / "not" / "there" / "yet", self.root), ["not", "there", "yet"])
        self.assertEqual(below(self.root, self.root), [])
        self.assertIsNone(below(self.top / "elsewhere", self.root))
        mine = self.top / "mine"
        for rel in tree_of(self.recipe):
            write(mine / rel, (self.recipe / rel).read_bytes())

        tried = 0
        for other in (Path(str(self.top).upper()), Path("/System/Volumes/Data" + str(self.top))):
            try:  # asked of the disk here, not of the script under test
                one_folder = str(other) != str(self.top) and os.path.samefile(str(other), str(self.top))
            except OSError:
                one_folder = False
            if not one_folder:
                continue  # this disk does not have that second spelling
            tried += 1
            with self.subTest(other=str(other)):
                self.assertIn("inside this repository", self.stops(out=other / "studio" / "written-inside")[0])
                self.assertFalse((self.root / "written-inside").exists())
                self.assertIn("inside each other", self.stops(recipe=mine, out=other / "mine" / "sub")[0])
                self.assertFalse((mine / "sub").exists())
        if not tried:
            self.skipTest("on this disk a folder has one spelling only")

    def test_out_may_not_be_a_link(self):
        real = self.top / "real"
        real.mkdir()
        link(real, self.top / "to-real")
        link(self.top / "nowhere", self.top / "to-nowhere")
        for name in ("to-real", "to-nowhere"):
            with self.subTest(out=name):
                code, got = self.pack(out=self.top / name)
                self.assertEqual(code, 2)
                self.assertIn("--out is a link", got["stopped"][0])
        self.assertEqual(os.listdir(real), [], "it wrote through the link")
        self.assertFalse((self.top / "nowhere").exists(), "it made the folder the link points at")

    def test_a_block_or_effect_folder_that_is_a_link_is_not_followed(self):
        outside = self.top / "outside"
        write(outside / "credentials", "secret\n")
        write(outside / "README.md", "Not a block of this repository.\n")
        link(outside, self.root / "blocks" / "b-link")
        link(outside, self.root / "effects" / "e-link")
        self.assertIn("blocks/b-link is a link", self.stops("--block", "b-link")[0])
        self.assertIn("effects/e-link is a link", self.stops("--effect", "e-link")[0])
        write(self.recipe / "steps/02-more.md", "Then `../../blocks/b-link/README.md` and e-link.\n")
        self.assertIn("blocks/b-link is a link", self.stops()[0])
        (self.recipe / "steps/02-more.md").unlink()

        code, got = self.pack("--all-effects")
        self.assertEqual(code, 0)
        self.assertEqual(got["uses"]["effects"], ["e-glow", "e-spare"], "a link is not one of the effects")
        self.assertFalse([f["path"] for f in got["files"] if "credentials" in f["path"] or "-link" in f["path"]])

    def test_a_recipe_folder_that_is_a_link_is_not_packed_or_checked(self):
        link(self.recipe, self.top / "to-recipe")
        self.assertIn("to-recipe is a link", self.stops(recipe=self.top / "to-recipe")[0])
        code, _ = self.pack()
        self.assertEqual(code, 0)
        link(self.out, self.top / "to-packed")
        code, got = run_json("--check", self.top / "to-packed")
        self.assertEqual(code, 2)
        self.assertIn("to-packed is a link", got["stopped"][0])

    def test_a_block_that_names_a_linked_block_beside_it_stops_it(self):
        outside = self.top / "outside"
        write(outside / "lib.sh", "echo outside\n")
        link(outside, self.root / "blocks" / "b-link")
        write(self.root / "blocks/b-two/run.sh", '. "$(dirname "$0")/../b-link/lib.sh"\n')
        self.assertIn("blocks/b-link is a link", self.stops()[0])

    def test_a_block_that_names_a_block_that_is_not_here_is_said(self):
        write(self.root / "blocks/b-two/run.sh", '. "$(dirname "$0")/../b-roll/lib.sh"\n')
        code, got = self.pack()
        self.assertEqual((code, got["uses"]["blocks"]), (0, ["b-one", "b-two"]))
        self.assertTrue(any(note.startswith("blocks/b-two names b-roll, which is not a block of this repository")
                            for note in got["notes"]), got["notes"])

    def test_the_licence_of_this_repository_is_copied_or_it_says_why_not(self):
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / "STUDIO-LICENSE").read_bytes(), (self.root / "LICENSE").read_bytes())
        self.assertFalse(any("LICENSE" in note for note in got["notes"]), got["notes"])

        (self.root / "LICENSE").rename(self.top / "the-real-licence")
        code, got = self.pack(out=self.top / "no-licence")
        self.assertEqual(code, 0)
        self.assertFalse((self.top / "no-licence" / "STUDIO-LICENSE").exists())
        self.assertTrue(any(note.startswith("This repository has no LICENSE file") for note in got["notes"]), got["notes"])

        link(self.top / "the-real-licence", self.root / "LICENSE")
        self.assertIn("LICENSE in this repository is a link", self.stops(out=self.top / "linked-licence")[0])

    def test_a_folder_of_blocks_that_is_a_link_stops_it(self):
        real = self.top / "real-blocks"
        (self.root / "blocks").rename(real)
        link(real, self.root / "blocks")
        self.assertIn("blocks/ in this repository is a link", self.stops()[0])

    def test_a_shared_effects_folder_or_file_that_is_a_link_stops_it(self):
        outside = self.top / "outside"
        write(outside / "credentials", "secret\n")
        write(outside / "requirements.txt", "a-private-package\n")
        for name, target in (("fx", outside), ("presets", outside), ("requirements.txt", outside / "requirements.txt")):
            with self.subTest(name=name):
                top = self.top / ("linked-" + name)
                root, recipe = make_studio(top)
                (root / "effects" / name).rename(top / "the-real-one")
                link(target, root / "effects" / name)
                code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1",
                                     "--out", top / "packed", "--commit", COMMIT)
                self.assertEqual(code, 2, got)
                self.assertIn("effects/%s is a link" % name, got["stopped"][0])
                self.assertFalse((top / "packed").exists(), "it stopped, but it wrote the folder")

    def test_a_path_to_leave_out_or_keep_is_spelled_as_it_is_on_the_disk(self):
        for flag, value in (("--leave-out", "SCRIPTS/MAKE.PY"), ("--keep-as-is", "Scripts/make.py"),
                            ("--leave-out", "blocks/B-ONE"), ("--leave-out", "Tool.py")):
            with self.subTest(value=value):
                lines = self.stops(flag, value)
                self.assertIn("there is no such path", lines[0])
                self.assertIn("letter case", lines[0])
        code, got = self.pack("--leave-out", "scripts/make.py")
        self.assertEqual(code, 0)
        self.assertIn("scripts/make.py", got["leftOut"])
        self.assertFalse((self.out / "scripts/make.py").exists())

    def test_a_block_that_reaches_a_block_beside_it_brings_it_along(self):
        write(self.root / "blocks/b-third/README.md", "Third.\n")
        write(self.root / "blocks/b-two/run.sh", '. "$(dirname "$0")/../b-spare/lib.sh"\n')
        write(self.root / "blocks/b-two/more.py", 'X = os.path.join(HERE, "..", "b-third", "x.py")\n')
        write(self.root / "blocks/b-third/fx.py", 'FX = os.path.join(HERE, "..", "..", "effects", "fx")\n')
        (self.recipe / "tool.py").unlink()
        write(self.recipe / "steps/01-make.md", "Run `python3 ../../blocks/b-one/run.py`.\n")
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual(got["uses"]["blocks"], ["b-one", "b-spare", "b-third", "b-two"])
        self.assertTrue((self.out / "effects/fx").is_dir(), "a copied block reaches the shared effects code")

    def test_a_screen_that_cannot_show_a_name_gets_codes_not_a_crash(self):
        write(self.recipe / "notes/caf\u00e9-\u65e5\u672c.txt", "x\n")
        for n, flags in enumerate(((), ("--json",))):
            with self.subTest(flags=flags):
                raw = io.BytesIO()
                screen = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
                out = self.top / ("screen%d" % n)
                with contextlib.redirect_stdout(screen):
                    code = pack_recipe.main([str(self.recipe), "--root", str(self.root), "--name", "my-demo",
                                             "--version", "1", "--out", str(out), "--commit", COMMIT, *flags])
                screen.flush()
                shown = raw.getvalue().decode("cp1252")
                self.assertEqual(code, 0)
                self.assertIn("\\u65e5\\u672c.txt", shown)
                self.assertTrue(shown.rstrip().endswith("}" if flags else "CFW has the last word."), "the report is whole")
                self.assertTrue(any(name.endswith(".txt") for name in os.listdir(out / "notes")))

    @unittest.skipUnless(POSIX, "Windows does not allow this file name")
    def test_a_name_that_would_move_the_cursor_is_printed_as_a_code(self):
        write(self.recipe / "a\x1b[2Jb.txt", "x\n")
        code, out, err = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1", "--out", self.out)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("\x1b", err)
        self.assertIn("a\\u001b[2Jb.txt", err)

    def test_half_of_a_character_pair_in_the_manifest_is_not_a_crash(self):
        for n, indent in enumerate((None, 2)):
            with self.subTest(indent=indent):
                write(self.recipe / "manifest.json", json.dumps(dict(MANIFEST, label="A\ud800B"), indent=indent))
                out = self.top / ("pair%d" % n)
                code, got = self.pack(out=out)
                self.assertIn(code, (0, 1), got)
                saved = (out / "manifest.json").read_text(encoding="utf-8")
                self.assertEqual(json.loads(saved), dict(MANIFEST, recipe="my-demo", recipeVersion="1", label="A\ud800B"))

    def test_a_one_line_manifest_stays_one_line(self):
        deep = "[" * 60 + "1" + "]" * 60
        text = json.dumps(MANIFEST)[:-1] + ', "deep": ' + deep + "}"
        write(self.recipe / "manifest.json", text)
        code, got = self.pack()
        self.assertEqual((code, got["problems"]), (0, []))
        saved = (self.out / "manifest.json").read_text(encoding="utf-8")
        self.assertEqual(saved, text.replace('"r-demo"', '"my-demo"').replace('"2026.1.1"', '"1"'),
                         "only the name and the version change: nothing is written out again")

    def test_a_manifest_with_a_byte_order_mark_stops_it_in_plain_words(self):
        write(self.recipe / "manifest.json", b"\xef\xbb\xbf" + json.dumps(MANIFEST).encode("utf-8"))
        lines = self.stops()
        self.assertIn("manifest.json cannot be read as JSON: it starts with a byte order mark", lines[0])
        self.assertNotIn("utf-8-sig", lines[0])

    def test_a_number_too_long_to_read_is_said_in_plain_words(self):
        write(self.recipe / "manifest.json", json.dumps(MANIFEST).replace('"manifestFormat": 1', '"manifestFormat": ' + "9" * 6000))
        lines = self.stops()
        self.assertIn("cannot be read as JSON", lines[0])
        self.assertIn("more than 4000 digits", lines[0])
        self.assertNotIn("set_int_max_str_digits", lines[0])

    def test_check_keeps_nothing_under_blocks_or_effects(self):
        code, _ = self.pack()
        self.assertEqual(code, 0)
        for rel in ("blocks/b-one/run.py", "effects/fx"):
            with self.subTest(rel=rel):
                code, got = run_json("--check", self.out, "--keep-as-is", rel)
                self.assertEqual(code, 2)
                self.assertIn("--check reads no paths under blocks/ or effects/", got["stopped"][0])

    def test_check_takes_the_same_keep_as_is_as_pack(self):
        write(self.recipe / "run.sh", '#!/bin/sh\ncat "$(dirname "$0")/../../../x"\n')
        self.assertIn("run.sh:2:", self.stops()[0])
        code, got = self.pack("--keep-as-is", "run.sh")
        self.assertEqual((code, got["keptAsIs"]), (0, ["run.sh"]))
        self.assertTrue(any("--keep-as-is" in note and "run.sh" in note for note in got["notes"]), got["notes"])
        code, got = run_json("--check", self.out)
        self.assertEqual(code, 1, "--check was not told the file is kept as it is")
        self.assertTrue(any(p.startswith("run.sh:2:") for p in got["problems"]), got["problems"])
        code, got = run_json("--check", self.out, "--keep-as-is", "run.sh")
        self.assertEqual((code, got["ready"], got["keptAsIs"]), (0, True, ["run.sh"]))
        code, got = run_json("--check", self.out, "--keep-as-is", "RUN.SH")
        self.assertEqual(code, 2)
        self.assertIn("there is no such path in the packed folder", got["stopped"][0])


# ---------------------------------------------------------------------------
# Checking a packed folder again
# ---------------------------------------------------------------------------

class CheckingAgain(Studio):
    def setUp(self):
        super().setUp()
        code, self.packed = self.pack()
        self.assertEqual(code, 0)

    def check(self):
        return run_json("--check", self.out)

    def test_it_prints_the_same_list_as_pack_did(self):
        before = tree_of(self.out)
        code, got = self.check()
        self.assertEqual((code, got["ready"]), (0, True))
        for key in ("files", "sizes", "totalBytes", "uses", "recipe", "recipeVersion", "postKind"):
            self.assertEqual(got[key], self.packed[key], key)
        self.assertEqual(tree_of(self.out), before, "--check changed the folder")

    def test_a_changed_file_gets_a_new_hash(self):
        write(self.out / "LEARNINGS.md", "1: first version.\n")
        _, got = self.check()
        hashes = {f["path"]: f["sha256"] for f in got["files"]}
        self.assertEqual(hashes["LEARNINGS.md"], hashlib.sha256(b"1: first version.\n").hexdigest())
        self.assertFalse(any("LEARNINGS.md" in note for note in got["notes"]))
        self.assertTrue(any("LEARNINGS.md" in note for note in self.packed["notes"]))

    def test_it_finds_what_cfw_would_refuse(self):
        cases = [
            (lambda: write(self.out / "steps/01-make.md", "Run `../../blocks/b-one/run.py`.\n"), "still point at"),
            (lambda: write(self.out / "scripts/more.py", "X = Path(base).parent.parent\n"), "scripts/more.py:1:"),
            (lambda: write(self.out / ".env", "x\n"), ".env: CFW never stores"),
            (lambda: write(self.out / "big.bin", b"\x01" * (2 * 1024 * 1024 + 1)), "2 MiB"),
            (lambda: (self.out / "SKILL.md").unlink(), "SKILL.md is missing"),
            (lambda: (self.out / "steps/01-make.md").unlink(), "is not in the folder"),
            (lambda: write(self.out / "steps/01-make.md", b"\xff\xfe"), "is not UTF-8 text"),
            (lambda: write(self.out / "manifest.json", json.dumps(MANIFEST)), "is not a brand recipe name"),
            (lambda: write(self.out / "manifest.json", json.dumps(dict(MANIFEST, recipe="my-demo"))), "whole number"),
            (lambda: write(self.out / "manifest.json", "{"), "cannot be read as JSON"),
            (lambda: (self.out / "manifest.json").unlink(), "manifest.json is missing"),
        ]
        for n, (change, why) in enumerate(cases):
            with self.subTest(why=why):
                self.setUp() if n else None  # a fresh packed folder for each change
                change()
                code, got = self.check()
                self.assertEqual((code, got["ready"]), (1, False))
                self.assertTrue(any(why in p for p in got["problems"]), got["problems"])

    def test_what_tools_leave_behind_is_not_listed(self):
        write(self.out / "__pycache__/x.pyc", "x")
        write(self.out / ".DS_Store", "x")
        write(self.out / ".git/config", "x")
        code, got = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(got["files"], self.packed["files"])
        self.assertEqual(got["leftOut"], [".DS_Store", ".git/", "__pycache__/"])

    def test_check_takes_the_folder_only(self):
        code, got = run_json("--check", self.out, "--name", "my-demo")
        self.assertEqual((code, got["stopped"]), (2, ["--check takes the packed folder, and --keep-as-is if you packed with it"]))
        for flag in (("--leave-out", "SKILL.md"), ("--block", "b-one"), ("--all-effects",), ("--commit", COMMIT)):
            with self.subTest(flag=flag[0]):
                self.assertEqual(run_json("--check", self.out, *flag)[0], 2, "a flag that --check would not use")
        code, got = run_json("--check", self.top / "nowhere")
        self.assertEqual(code, 2)


# ---------------------------------------------------------------------------
# The recipes in this repository
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Small things a bot relies on
# ---------------------------------------------------------------------------

class Details(Studio):
    def text_report(self, *more):
        code, out, err = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1",
                             "--out", self.top / "as-text", "--commit", COMMIT, *more)
        return code, out, err

    def test_the_plain_report_has_the_same_numbers_as_the_json_one(self):
        _, got = self.pack()
        code, out, _ = self.text_report()
        self.assertEqual(code, 0)
        self.assertEqual(got["folder"], str(self.out))
        self.assertIn("Packed: %s" % (self.top / "as-text"), out)
        self.assertIn("Files: %d of 500 allowed. Size: " % len(PACKED), out)
        self.assertIn("Blocks (2): b-one, b-two", out)
        self.assertIn("Effects (1): e-glow", out)
        self.assertIn("  b-one: named in steps/01-make.md", out)
        self.assertIn("  b-two: named in blocks/b-one", out)
        self.assertIn("  e-glow: named in steps/01-make.md", out)
        self.assertGreater(got["pathsChanged"], 0)
        self.assertIn("Paths changed to point inside the folder: %d." % got["pathsChanged"], out)
        for entry in got["files"]:
            self.assertIn("  %s %8d %d %s\n" % (entry["sha256"], got["sizes"][entry["path"]], entry["mode"], entry["path"]), out)
        self.assertTrue(got["notes"])
        for note in got["notes"]:
            self.assertIn("\n- %s\n" % note, out)
        self.assertIn("with the patterns CFW had on", out)

    def test_pack_and_check_both_say_what_reading_cannot_show(self):
        _, packed = self.pack()
        _, checked = run_json("--check", self.out)
        for got in (packed, checked):
            note = [n for n in got["notes"] if n.startswith("This script read the files and ran none of them.")]
            self.assertEqual(len(note), 1, got["notes"])
            self.assertIn("Try the draft with a test order before you lock it in", note[0])

    def test_the_plain_report_lists_each_reason_cfw_would_refuse(self):
        bad = json.loads(json.dumps(MANIFEST))
        bad["steps"][0]["runsOn"] = "server"
        bad["deliverable"]["kind"] = "document"
        write(self.recipe / "manifest.json", json.dumps(bad, indent=2))
        _, got = self.pack()
        code, out, _ = self.text_report()
        self.assertEqual((code, len(got["problems"])), (1, 2))
        self.assertIn("NOT READY. CFW would refuse this (2):", out)
        for problem in got["problems"]:
            self.assertIn("\n- %s\n" % problem, out)

    def test_it_names_every_paid_provider_of_the_recipe(self):
        paid = json.loads(json.dumps(MANIFEST))
        paid["needs"]["providers"] = ["kie", "fal", "heygen"]
        paid["steps"][0]["uses"] = {"tools": ["python3"], "providers": [["kie", "fal"], ["heygen"]],
                                    "optionalProviders": ["eleven"]}
        write(self.recipe / "manifest.json", json.dumps(paid, indent=2))
        code, got = self.pack()
        self.assertEqual((code, got["problems"]), (0, []))
        self.assertEqual(got["providers"], ["eleven", "fal", "heygen", "kie"])
        _, out, _ = self.text_report()
        self.assertIn("This recipe names: eleven, fal, heygen, kie.", out)
        write(self.recipe / "manifest.json", json.dumps(MANIFEST, indent=2))
        _, got = self.pack(out=self.top / "none")
        self.assertEqual(got["providers"], [])
        _, out, _ = run(self.recipe, "--root", self.root, "--name", "my-demo", "--version", "1",
                        "--out", self.top / "none-text")
        self.assertIn("This recipe names: none.", out)

    def test_nothing_is_said_about_a_manifest_that_cannot_be_judged(self):
        paid = json.loads(json.dumps(MANIFEST))
        paid["needs"]["providers"], paid["label"] = ["heygen"], 7
        write(self.recipe / "manifest.json", json.dumps(paid, indent=2))
        code, got = self.pack()
        self.assertEqual((code, got["ready"], len(got["problems"])), (1, False, 1), got["problems"])
        self.assertEqual((got["recipe"], got["recipeVersion"], got["postKind"], got["providers"]), (None, None, None, None))
        _, out, _ = self.text_report()
        self.assertIn("\n  recipe: not known   recipeVersion: not known\n  postKind: not known: the manifest must be fixed first\n", out)
        self.assertIn("This recipe names: not known, the manifest must be fixed first.", out)

    def test_what_tools_leave_behind_is_not_packed(self):
        write(self.recipe / "scripts/old.pyo", b"\x00stale")
        write(self.recipe / "scripts/old.pyc", b"\x00stale")
        write(self.recipe / "node_modules/left/index.js", "module.exports = 1;\n")
        write(self.recipe / "web/node_modules/left/index.js", "module.exports = 1;\n")
        write(self.recipe / "web/.venv/pyvenv.cfg", "home = /usr\n")
        code, got = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual(sorted(f["path"] for f in got["files"]), PACKED)
        for left in ("scripts/old.pyo", "scripts/old.pyc", "node_modules/", "web/node_modules/", "web/.venv/"):
            self.assertIn(left, got["leftOut"])

    def test_a_folder_with_far_too_many_files_stops_it_early(self):
        self.assertEqual(pack_recipe.MAX_WALK, 5000)
        for n in range(4):
            write(self.recipe / "many" / ("%d.txt" % n), "x\n")
        with mock.patch.object(pack_recipe, "MAX_WALK", len(tree_of(self.recipe)) - 2):
            self.assertIn("That does not look like a recipe folder", self.stops()[0])
        with mock.patch.object(pack_recipe, "MAX_WALK", len(tree_of(self.recipe)) - 1):  # test/ is left out
            code, _ = self.pack()
        self.assertEqual(code, 0)

    def test_the_file_count_limit_is_exactly_cfws(self):
        def check(count):
            names = ["SKILL.md", "manifest.json", "steps/01-make.md"] + ["f%d.txt" % n for n in range(count - 3)]
            data = {"manifest.json": json.dumps(dict(MANIFEST, recipe="my-demo", recipeVersion="1")).encode()}
            return pack_recipe.check_files([(name, 1) for name in names], lambda rel: data.get(rel, b"x"))

        self.assertEqual(check(500)[:2], ([], []))
        self.assertEqual(check(501)[0], ["501 files. CFW takes at most 500"])

    @unittest.skipUnless(POSIX, "Windows has no executable bit")
    def test_a_file_anyone_may_run_is_packed_as_one_that_runs(self):
        for mode, packed in ((0o755, 493), (0o744, 493), (0o700, 493), (0o654, 493), (0o645, 493), (0o644, 420),
                             (0o600, 420), (0o666, 420)):
            with self.subTest(mode=oct(mode)):
                self.assertEqual(pack_recipe.file_mode(self.touch(mode)), packed)
        write(self.recipe / "scripts/run.sh", "#!/bin/sh\n", 0o744)
        _, got = self.pack()
        self.assertEqual({f["path"]: f["mode"] for f in got["files"]}["scripts/run.sh"], 493)
        self.assertTrue(os.access(self.out / "scripts/run.sh", os.X_OK))
        self.assertEqual((self.out / "scripts/run.sh").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.out / "SKILL.md").stat().st_mode & 0o777, 0o644)

    def touch(self, mode):
        path = self.top / ("mode-%o" % mode)
        write(path, "x", mode)
        return path

    def test_a_file_with_a_zero_byte_is_not_read_as_text(self):
        data = b"plain words\x00 ../../blocks/b-spare/x and ../../nowhere\n"
        self.assertIsNone(pack_recipe.as_text(data))
        self.assertIsNone(pack_recipe.as_text(b"\xff not text"))
        self.assertEqual(pack_recipe.as_text("caf\u00e9".encode("utf-8")), "caf\u00e9")
        write(self.recipe / "assets/blob.dat", data)
        code, got = self.pack()
        self.assertEqual(code, 0, got)
        self.assertEqual((self.out / "assets/blob.dat").read_bytes(), data)

    def test_an_effect_the_manifest_lists_is_copied_or_it_stops(self):
        listed = dict(MANIFEST, effects=["e-spare"])
        write(self.recipe / "manifest.json", json.dumps(listed, indent=2))
        code, got = self.pack()
        self.assertEqual((code, got["uses"]["effects"]), (0, ["e-glow", "e-spare"]))
        self.assertTrue((self.out / "effects/e-spare/effect.json").is_file())
        write(self.recipe / "manifest.json", json.dumps(dict(MANIFEST, effects=["e-nope"]), indent=2))
        self.assertIn("manifest.json names the effect e-nope, which is not in this repository",
                      self.stops(out=self.top / "again"))

    def test_a_kept_file_still_brings_the_blocks_and_effects_it_names(self):
        write(self.recipe / "steps/01-make.md", "Make it.\n")
        (self.recipe / "tool.py").unlink()
        write(self.recipe / "run.sh", 'python3 "$BLOCKS_DIR/b-spare/run.py" e-spare\npython3 "$EFFECTS_DIR/x"\n')
        code, got = self.pack("--keep-as-is", "run.sh")
        self.assertEqual(code, 0, got)
        self.assertIn("b-spare", got["uses"]["blocks"])
        self.assertEqual(got["uses"]["effects"], ["e-spare"])
        self.assertTrue((self.out / "effects/fx/__init__.py").is_file())
        write(self.recipe / "run.sh", 'python3 "$BLOCKS_DIR/b-nope/run.py"\n')
        self.assertIn("run.sh names the block b-nope, which is not in this repository",
                      self.stops("--keep-as-is", "run.sh", out=self.top / "again"))
        write(self.recipe / "run.sh", 'python3 "${BLOCKS_DIR}/b-nope/run.py"\n')
        self.assertIn("run.sh names the block b-nope, which is not in this repository", self.stops(out=self.top / "more"))

    def test_a_file_that_only_names_the_effects_folder_gets_the_shared_code(self):
        write(self.recipe / "steps/01-make.md", 'Run `PYTHONPATH="$EFFECTS_DIR" python3 -m fx`.\n')
        (self.recipe / "tool.py").unlink()
        code, got = self.pack()
        self.assertEqual((code, got["uses"]["effects"]), (0, []))
        self.assertTrue((self.out / "effects/fx/__init__.py").is_file())
        self.assertTrue(any(note.startswith("Effect models are not copied") for note in got["notes"]))

    def test_effects_without_the_shared_code_stop_it(self):
        for path in sorted((self.root / "effects/fx").rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        (self.root / "effects/fx").rmdir()
        self.assertIn("this repository has no effects/fx folder, which the effects need", self.stops())

    def test_a_path_to_leave_out_may_end_with_a_slash(self):
        code, got = self.pack("--leave-out", "scripts/", "--leave-out", "blocks/b-two/")
        self.assertEqual(code, 0, got)
        self.assertNotIn("scripts/make.py", [f["path"] for f in got["files"]])
        self.assertIn("scripts/", got["leftOut"])
        self.assertIn("blocks/b-two/", got["leftOut"])

    def test_a_block_left_out_stays_out_when_another_block_names_it(self):
        code, got = self.pack("--leave-out", "blocks/b-two")
        self.assertEqual(code, 0, got)
        self.assertEqual(got["uses"]["blocks"], ["b-one"])
        self.assertFalse((self.out / "blocks/b-two").exists())
        self.assertEqual(got["leftOut"].count("blocks/b-two/"), 1)

    def test_a_folder_that_already_holds_effects_is_not_packed_again(self):
        write(self.recipe / "effects/e-glow/effect.json", "{}\n")
        lines = self.stops()
        self.assertIn("already holds effects/", lines[0])
        self.assertIn("--check", lines[0])

    def test_a_disk_error_is_a_stop_and_never_ready(self):
        for use_json in (False, True):
            with mock.patch.object(pack_recipe, "pack", side_effect=OSError("disk full")):
                code, out, err = run(self.recipe, "--name", "my-demo", "--version", "1", "--out", self.out,
                                     *(["--json"] if use_json else []))
            self.assertEqual(code, 2)
            self.assertIn("stopped on a file error: disk full", err)
            self.assertNotIn("READY", out + err.replace("NOT READY", ""))

    def test_check_takes_no_out_folder(self):
        self.pack()
        code, got = run_json("--check", self.out, "--out", self.top / "other")
        self.assertEqual(code, 2)
        self.assertIn("--check takes the packed folder", got["stopped"][0])
        self.assertFalse((self.top / "other").exists())

    def test_it_says_where_the_old_name_is_still_written(self):
        write(self.recipe / "notes/long.txt", "r-demo-two and xr-demo are other names\n")
        code, got = self.pack()
        note = [n for n in got["notes"] if n.startswith("The old name r-demo is still written in ")]
        self.assertEqual(len(note), 1, got["notes"])
        self.assertIn("still written in SKILL.md. ", note[0])
        self.assertIn("my-demo", note[0])
        many = {"n%d.txt" % n: "see r-demo\n" for n in range(8)}
        for rel, text in many.items():
            write(self.recipe / rel, text)
        _, got = self.pack(out=self.top / "again")
        note = [n for n in got["notes"] if n.startswith("The old name r-demo")][0]
        self.assertIn("SKILL.md, " + ", ".join(sorted(many)) + ". ", note, "every file is named, as AGENTS.md says")
        write(self.recipe / "notes/mine.txt", "my-demo is its name\n")
        write(self.recipe / "manifest.json", json.dumps(dict(MANIFEST, recipe="my-demo"), indent=2))
        _, got = self.pack(out=self.top / "same-name")
        note = [n for n in got["notes"] if n.startswith("The old name")]
        self.assertEqual(len(note), 1, "a manifest.json that already has the new name hides no old name")
        self.assertIn("The old name r-demo is still written in SKILL.md, ", note[0])
        write(self.recipe / "manifest.json", json.dumps(dict(MANIFEST, recipe="r-first"), indent=2))
        write(self.recipe / "notes/other.txt", "r-first, and not r-first-two\n")
        _, got = self.pack(out=self.top / "two-names")
        note = [n for n in got["notes"] if n.startswith("The old name")]
        self.assertEqual([n.split(" is still")[0] for n in note], ["The old name r-first", "The old name r-demo"])
        self.assertIn("still written in notes/other.txt. ", note[0])

    def test_it_says_that_cfw_does_not_read_recipe_yaml(self):
        _, got = self.pack()
        self.assertFalse([n for n in got["notes"] if n.startswith("recipe.yaml")])
        write(self.recipe / "recipe.yaml", "id: x\n")
        _, got = self.pack(out=self.top / "again")
        self.assertEqual(len([n for n in got["notes"] if n.startswith("recipe.yaml is in the pack")]), 1, got["notes"])
        _, got = self.pack("--leave-out", "recipe.yaml", out=self.top / "left")
        self.assertFalse([n for n in got["notes"] if n.startswith("recipe.yaml")])

    def test_a_copy_names_the_template_it_came_from_only_when_that_is_known(self):
        def copy_named(name, where):
            for rel in tree_of(self.recipe):
                write(where / rel, (self.recipe / rel).read_bytes())
            write(where / "manifest.json", json.dumps(dict(MANIFEST, recipe=name), indent=2))
            return where

        write(self.root / "recipes/_template/manifest.json", json.dumps(dict(MANIFEST, recipe="r-your-recipe")))
        write(self.root / "recipes/_template/SKILL.md", "---\nname: r-your-recipe\n---\n")
        code, got = self.pack(recipe=copy_named("r-your-recipe", self.top / "starter"), out=self.top / "o1")
        self.assertEqual((code, got["cameFrom"]), (0, {"kind": "template", "name": "recipes/_template", "commit": COMMIT}))
        code, got = self.pack(recipe=copy_named("r-nowhere", self.top / "unknown"), out=self.top / "o2")
        self.assertEqual((code, got["cameFrom"]), (0, None))
        self.assertTrue(any(note.startswith("cameFrom is not known") for note in got["notes"]))
        code, got = self.pack("--from", "r-nowhere", recipe=self.top / "unknown", out=self.top / "o3")
        self.assertEqual(got["cameFrom"]["name"], "r-nowhere", "a name the bot gives is used as it is")
        code, got = self.pack(recipe=self.root / "recipes/_template", out=self.top / "o4")
        self.assertEqual(got["cameFrom"]["name"], "recipes/_template")
        write(copy_named("my-demo", self.top / "renamed") / "notes/a.txt", "from r-your-recipe\n")
        code, got = self.pack("--from", "recipes/_template", recipe=self.top / "renamed", out=self.top / "o6")
        self.assertEqual(sum(note.startswith("The old name r-your-recipe is still written in notes/a.txt. ") for note in got["notes"]), 1,
                         "the starter's own name is looked for, also when manifest.json has the new one")
        (self.root / "recipes/_template/manifest.json").write_text("not json", encoding="utf-8")
        code, got = self.pack(recipe=self.top / "starter", out=self.top / "o5")
        self.assertEqual((code, got["cameFrom"]), (0, None))

    def test_a_provider_only_a_step_names_is_still_named(self):
        paid = json.loads(json.dumps(MANIFEST))
        paid["needs"]["providers"] = ["kie"]
        paid["steps"][0]["uses"] = {"tools": ["python3"], "providers": [["kie", "fal"]]}
        write(self.recipe / "manifest.json", json.dumps(paid, indent=2))
        code, got = self.pack()
        self.assertEqual(code, 1, got)
        self.assertTrue(any("'fal', which is not listed in needs.providers" in p for p in got["problems"]), got["problems"])
        self.assertEqual(got["providers"], ["fal", "kie"])

    def test_a_block_only_the_manifest_names_is_copied_or_it_stops(self):
        old = json.loads(json.dumps(MANIFEST))
        old["steps"][0]["uses"] = ["b-spare"]
        write(self.recipe / "manifest.json", json.dumps(old, indent=2))
        code, got = self.pack()
        self.assertEqual(code, 1, got)
        self.assertTrue(any("steps[0].uses" in p and "must be an object" in p for p in got["problems"]), got["problems"])
        self.assertIn("b-spare", got["uses"]["blocks"])
        self.assertTrue((self.out / "blocks/b-spare/README.md").is_file())
        old["steps"][0]["uses"] = ["b-nope"]
        write(self.recipe / "manifest.json", json.dumps(old, indent=2))
        self.assertIn("manifest.json names the block b-nope, which is not in this repository",
                      self.stops(out=self.top / "again"))

    def test_a_shared_effects_file_or_folder_that_is_a_link_stops_it(self):
        outside = self.top / "outside"
        write(outside / "secret.json", "{}\n")
        (self.root / "effects/requirements.txt").unlink()
        link(outside / "secret.json", self.root / "effects/requirements.txt")
        self.assertIn("effects/requirements.txt is a link. This script copies no links", self.stops())
        (self.root / "effects/requirements.txt").unlink()
        write(self.root / "effects/requirements.txt", "pillow\n")
        (self.root / "effects/presets/soft.json").unlink()
        (self.root / "effects/presets").rmdir()
        link(outside, self.root / "effects/presets")
        self.assertIn("effects/presets is a link. This script copies no links", self.stops())


class KnownRecipes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()

    def pack(self, recipe, name="my-starter"):
        out = self.top / recipe.name
        code, got = run_json(recipe, "--name", name, "--version", "1", "--out", out, "--commit", COMMIT)
        return code, got, out

    def test_the_copy_me_recipe_packs_ready(self):
        code, got, out = self.pack(ROOT / "recipes" / "_template")
        self.assertEqual((code, got["ready"], got["problems"]), (0, True, []))
        self.assertEqual(got["cameFrom"], {"kind": "template", "name": "recipes/_template", "commit": COMMIT})
        self.assertEqual(got["uses"], {"blocks": ["b-qa-gate"], "effects": []})
        self.assertEqual({f["path"]: f["sha256"] for f in got["files"]}, tree_of(out))
        self.assertTrue((out / "blocks/b-qa-gate/check.py").is_file())
        self.assertFalse((out / "blocks/b-qa-gate/test").exists(), "test folders are not part of a saved recipe")
        self.assertIn('BLOCKS_DIR="$RECIPE_DIR/blocks"', (out / "steps/_shared.md").read_text(encoding="utf-8"))
        code, again = run_json("--check", out)
        self.assertEqual((code, again["files"]), (0, got["files"]))

    def test_a_real_recipe_packs_ready(self):
        code, got, out = self.pack(ROOT / "recipes" / "r-carousel", "my-carousel")
        self.assertEqual((code, got["ready"], got["cameFrom"]["name"]), (0, True, "r-carousel"))
        self.assertEqual(json.loads((out / "manifest.json").read_text(encoding="utf-8"))["recipe"], "my-carousel")

    def test_every_recipe_packs_or_stops_with_a_reason(self):
        recipes = sorted(p for p in (ROOT / "recipes").glob("r-*") if p.is_dir())
        self.assertTrue(recipes)
        for recipe in recipes:
            with self.subTest(recipe=recipe.name):
                code, got, out = self.pack(recipe)
                self.assertIn(code, (0, 1, 2))
                if code == 2:  # it met a path it does not know: it says where, and writes nothing
                    self.assertTrue(got["stopped"] and all(got["stopped"]))
                    self.assertFalse(out.exists())
                    continue
                self.assertEqual(got["ready"], code == 0)
                self.assertEqual(bool(got["problems"]), code == 1)
                self.assertLessEqual(len(got["files"]), 500)
                self.assertLessEqual(got["totalBytes"], 15 * 1024 * 1024)
                self.assertEqual({f["path"]: f["sha256"] for f in got["files"]}, tree_of(out))
                named = set()
                for rel in tree_of(recipe):
                    if "test" in Path(rel).parts or "tests" in Path(rel).parts:
                        continue
                    text = pack_recipe.as_text((recipe / rel).read_bytes())
                    named |= set(pack_recipe.BLOCK_REF.findall(text or ""))
                self.assertLessEqual(named, set(got["uses"]["blocks"]), "a block the recipe names was not copied")
                for kind, prefix in (("blocks", "b-"), ("effects", "e-")):
                    for name in got["uses"][kind]:
                        self.assertTrue(any((out / kind / name).iterdir()), f"{kind}/{name} is empty")
                for rel in tree_of(out):
                    if rel.split("/")[0] in ("blocks", "effects"):
                        continue
                    text = pack_recipe.as_text((out / rel).read_bytes()) or ""
                    self.assertIsNone(re.search(r"\.\./\.\./(blocks|effects)(?![A-Za-z0-9_-])", text),
                                      f"{rel} still points above the packed folder")


# ---------------------------------------------------------------------------
# CFW's rules, as this script reads them
# ---------------------------------------------------------------------------

class Rules(unittest.TestCase):
    def problems(self, **changes):
        manifest = json.loads(json.dumps(MANIFEST))
        for key, value in changes.items():
            target = manifest
            *parents, last = key.split("__")
            for part in parents:
                target = target[int(part) if part.isdigit() else part]
            target[int(last) if last.isdigit() else last] = value
        return pack_recipe.manifest_problems(manifest)

    def test_a_good_manifest_has_no_problems(self):
        self.assertEqual(self.problems(), [])
        template = json.loads((ROOT / "recipes/_template/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(pack_recipe.manifest_problems(template), [])
        self.assertEqual(self.problems(steps__0__weight=70.0), [], "70.0 is a whole number to CFW")

    def test_what_cfw_refuses_in_a_manifest(self):
        cases = {
            "a server step": dict(steps__0__runsOn="server"),
            "an output that is not an image or a video": dict(deliverable__kind="document"),
            "a tool that needs.tools does not list": dict(steps__0__uses={"tools": ["ffmpeg"]}),
            "a hidden NUL character": dict(label="a\x00b"),
            "a number too big for CFW": dict(steps__0__weight=2 ** 60),
            "a number with a fraction": dict(deliverable__width=1080.5),
            "true where a number goes": dict(deliverable__width=True),
            "a system with no name": dict(needs__os=[""]),
            "the same system twice": dict(needs__os=["macos", "macos"]),
            "an engine CFW does not know": dict(needs__engines=["gpt"]),
            "an input id that is not snake_case": dict(inputs__0__id="Topic"),
            "a step file that is not .md": dict(steps__0__instructions="steps/01-make.txt"),
            "a step file above the folder": dict(steps__0__instructions="../x.md"),
            "a wrong format number": dict(manifestFormat=2),
            "null in an optional field": dict(steps__0__saves=None),
            "a step that asks for an unknown input": dict(steps__0__canAsk=["nope"]),
            "a provider no step needs": dict(needs__providers=["kie"]),
        }
        for what, change in cases.items():
            with self.subTest(what=what):
                self.assertTrue(self.problems(**change))

    def test_a_kind_cfw_cannot_save_is_said_with_what_is_missing(self):
        lines = self.problems(deliverable={"kind": "document"})
        self.assertEqual(len(lines), 4, lines)
        self.assertIn("manifest.json deliverable.kind: is 'document'. A brand's own recipe makes an image or a video", lines)
        for kind, said in (("image", 3), ("", 4), (5, 4), (None, 4)):
            with self.subTest(kind=kind):
                self.assertEqual(len(self.problems(deliverable={"kind": kind})), said)
        self.assertEqual(len(self.problems(deliverable={})), 4)

    def test_a_manifest_that_is_not_an_object_is_a_problem_not_a_crash(self):
        for value in ([], "x", 5, None, {}, True):
            with self.subTest(value=value):
                self.assertTrue(pack_recipe.manifest_problems(value))

    def test_json_is_read_the_way_cfw_reads_it(self):
        self.assertEqual(pack_recipe.load_json('{"a": 1}'), {"a": 1})
        for text in ("NaN", '{"a": Infinity}', "-Infinity", "{", "\ufeff{}"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    pack_recipe.load_json(text)

    def test_the_limits_are_cfws(self):
        self.assertEqual((pack_recipe.MAX_FILE_BYTES, pack_recipe.MAX_FILES, pack_recipe.MAX_TREE_BYTES),
                         (2097152, 500, 15728640))
        self.assertEqual((pack_recipe.MAX_PATH_CHARS, pack_recipe.MODE_PLAIN, pack_recipe.MODE_EXEC), (300, 420, 493))
        self.assertEqual(pack_recipe.SAFE_WHOLE, 2 ** 53 - 1)
        self.assertEqual(len(pack_recipe.FORBIDDEN_NAMES), 44)

    def test_the_path_rule(self):
        good = ["manifest.json", "steps/01-make.md", "a/b/c.d", "x" * 300, "\u00e9" * 300, "\U0001f600" * 150,
                "sp ace.md", "dot.", "a:b"]
        bad = ["", "/abs.md", "a//b", "a/./b", "a/../b", "..", ".", "a\\b", "x" * 301, "\U0001f600" * 151, "a\tb",
               "a\x00b", "a\x7fb", ".git/config", "a/.git", "brand-overrides/x.md", "x/", "/x"]
        for path in good:
            with self.subTest(path=path[:20]):
                self.assertIsNone(pack_recipe.path_problem(path))
        for path in bad:
            with self.subTest(path=path[:20]):
                self.assertTrue(pack_recipe.path_problem(path))

    def test_the_names_cfw_never_stores(self):
        never = [".env", ".env.local", ".ENV", "a.pem", "A.PEM", "k.key", "x.p12", "id_rsa", "id_rsa.pub",
                 "id_ed25519.bak", ".npmrc", "credentials.json", "credentials-prod.json", ".mcp.json",
                 "notes/CLAUDE.md", "x/y/agents.md", "GEMINI.md", ".cursorrules", "pip.conf",
                 "Microsoft.PowerShell_profile.ps1", ".claude/x.md", ".Codex/x", ".github/workflows/ci.yml",
                 ".ssh/known_hosts", ".aws/config", ".vscode/settings.json", "a/.git/b", "Brand-Overrides/x",
                 "a:b", "dot.", "trail ", "dir./x", "\uff43\uff4c\uff41\uff55\uff44\uff45.md", "cla\u00adude.md",
                 "CLAUDE\u200b.md", "a\ufeffb"]
        stored = ["README.md", "SKILL.md", "manifest.json", "env", ".environment", "akey", "x.keys", "my.pem.txt",
                  "id_rsa2".replace("id_rsa", "my_id_rsa"), "notcredentials.json", "claude.md.txt", "LICENSE",
                  "steps/01-make.md", "a\u2028b.pem"]
        for path in never:
            with self.subTest(path=path):
                self.assertTrue(pack_recipe.forbidden_path(path))
        for path in stored:
            with self.subTest(path=path):
                self.assertFalse(pack_recipe.forbidden_path(path))

    def test_two_paths_that_are_one_name_to_some_computers(self):
        for paths in (["A.md", "a.md"], ["dir/x.md", "Dir/y.md"], ["a", "a/b"], ["\u00e9.md", "e\u0301.md"],
                      ["stra\u00dfe", "STRASSE"], ["x.md", "x.md"]):
            with self.subTest(paths=paths):
                self.assertTrue(pack_recipe.alias_problems(paths))
        self.assertEqual(pack_recipe.alias_problems(["a.md", "b.md", "dir/a.md", "dir/b.md"]), [])

    def test_only_the_name_and_version_lines_change_in_a_manifest(self):
        text = (ROOT / "recipes/_template/manifest.json").read_text(encoding="utf-8")
        new = pack_recipe.set_name_and_version(text, "my-starter", "3")
        changed = [after for before, after in zip(text.split("\n"), new.split("\n")) if before != after]
        self.assertEqual(changed, ['  "recipe": "my-starter",', '  "recipeVersion": "3",'])
        self.assertEqual(len(text.split("\n")), len(new.split("\n")))
        odd = ('{\n    "manifestFormat": 1,\n    "recipe" : "r-demo",   \n    "recipeVersion":"2026.1.1",\n'
               '    "label": "Caf\\u00e9 demo",\n    "steps": [ {"id": "make"} ]\n}\n')
        self.assertEqual(pack_recipe.set_name_and_version(odd, "my-starter", "3"),
                         odd.replace('"r-demo"', '"my-starter"').replace('"2026.1.1"', '"3"'),
                         "a manifest written another way keeps its own spacing and its own escapes")
        one_line = pack_recipe.set_name_and_version(json.dumps(MANIFEST), "my-starter", "3")
        self.assertEqual(json.loads(one_line), dict(MANIFEST, recipe="my-starter", recipeVersion="3"))

    def test_a_path_is_counted_the_way_the_save_tools_count(self):
        self.assertIn("301 characters;", pack_recipe.path_problem("x" * 301))
        self.assertIsNone(pack_recipe.path_problem("\U0001f600" * 150))
        self.assertIn("302 characters the way CFW counts them", pack_recipe.path_problem("\U0001f600" * 151))
        self.assertIn("301 characters the way CFW counts them", pack_recipe.path_problem("x" * 299 + "\U0001f600"))
        self.assertIsNone(pack_recipe.path_problem("\uffff" * 300), "U+FFFF is one to CFW; the next one up is two")
        self.assertTrue(pack_recipe.path_problem("\U00010000" * 151))

    def test_a_manifest_nested_past_64_levels_is_refused(self):
        def nested(lists, inner):
            for _ in range(lists):
                inner = [inner]
            return inner

        def boxed(boxes, inner):
            for _ in range(boxes):
                inner = {"k": inner}
            return inner

        # The manifest is level 0 and `extra` is level 1, so the value inside n lists is on level n + 1.
        for fine in (nested(63, 1), nested(63, []), boxed(63, "x"), boxed(63, {}), nested(40, boxed(23, None))):
            self.assertEqual(self.problems(extra=fine), [])
        for deep in (nested(64, 1), nested(64, []), boxed(64, "x"), boxed(64, {}), nested(40, boxed(24, None)),
                     nested(3000, 1)):
            got = self.problems(extra=deep)
            self.assertEqual(got, ["manifest.json values: one sits more than 64 levels down. CFW refuses that"])
        self.assertEqual(pack_recipe.MAX_JSON_DEPTH, 64)

    def test_a_number_cfw_cannot_read_is_refused_wherever_it_is(self):
        for big in (float("inf"), float("-inf"), 10 ** 400, -(10 ** 400), pack_recipe.load_json("1e999"),
                    pack_recipe.load_json("[1e999]")[0]):
            self.assertEqual(self.problems(extra={"a": [big]}),
                             ["manifest.json values: one is a number too big for CFW to read"])
        for fine in (1.5e308, -1.5e308, 2 ** 1023, 0.1, True, 10 ** 300):
            self.assertEqual(self.problems(extra={"a": [fine]}), [])

    def test_a_manifest_file_it_cannot_read_is_said_in_plain_words(self):
        with self.assertRaisesRegex(ValueError, "byte order mark"):
            pack_recipe.load_json("\ufeff" + json.dumps(MANIFEST))
        with self.assertRaisesRegex(ValueError, "nested too deep to read"):
            pack_recipe.load_json("[" * 100000 + "]" * 100000)
        for levels in (501, 502, 3000):  # the same words on every Python, however deep it can read itself
            with self.assertRaisesRegex(ValueError, "nested too deep to read"):
                pack_recipe.load_json("[" * (levels + 1) + "]" * (levels + 1))
        deep = []
        for _ in range(500):
            deep = [deep]
        self.assertEqual(pack_recipe.load_json("[" * 501 + "]" * 501), deep)
        self.assertEqual(pack_recipe.MAX_READ_DEPTH, 500)
        for text, value in (("null", None), ("[null]", [None]), ("0", 0), ('""', ""), ("false", False)):
            self.assertEqual(pack_recipe.load_json(text), value)

    def test_a_list_that_is_not_there_is_called_missing(self):
        got = self.problems(needs={"engines": ["codex"], "tools": 5, "providers": []})
        self.assertIn("manifest.json needs.os: is missing. It must be a list", got)
        self.assertIn("manifest.json needs.tools: must be a list", got)

    def test_the_name_and_version_are_set_and_no_other_character_changes(self):
        def same_but(text):
            new = pack_recipe.set_name_and_version(text, "my-starter", "3")
            self.assertEqual(json.loads(new)["recipe"], "my-starter")
            self.assertEqual(json.loads(new)["recipeVersion"], "3")
            return new

        one_line = '{"manifestFormat": 1, "recipe": "r-demo", "recipeVersion": "2026.1.1", "x": 1.0, "y": 1e3, "z": "\\u00e9\\/"}'
        self.assertEqual(same_but(one_line), one_line.replace('"r-demo"', '"my-starter"').replace('"2026.1.1"', '"3"'))
        number = '{\n  "recipe": "r-demo",\n  "recipeVersion": 20260101,\n  "f": 2.50\n}\n'
        self.assertEqual(same_but(number), number.replace('"r-demo"', '"my-starter"').replace("20260101", '"3"'))
        nested = ('{\n  "came": {\n    "recipe": "r-old",\n    "recipeVersion": "9"\n  },\n'
                  '  "recipe": "r-demo",\n  "recipeVersion": "1.0"\n}\n')
        self.assertEqual(same_but(nested), nested.replace('"r-demo"', '"my-starter"').replace('"1.0"', '"3"'),
                         "a key with the same name one level down is another key")
        wide = '{\n        "recipe": "r-demo",\n        "recipeVersion": "1.0"\n}\n'
        self.assertEqual(same_but(wide), wide.replace('"r-demo"', '"my-starter"').replace('"1.0"', '"3"'))
        first_line = '{ "recipe": "r-demo",\n  "recipeVersion"\n  :\n  "1.0" }'
        self.assertEqual(same_but(first_line), first_line.replace('"r-demo"', '"my-starter"').replace('"1.0"', '"3"'))
        twice = '{"recipe": "r-a", "label": "x", "recipe": "r-b", "recipeVersion": "1", "label": "y"}'
        self.assertEqual(same_but(twice), '{"recipe": "my-starter", "label": "x", "recipe": "my-starter", '
                                          '"recipeVersion": "3", "label": "y"}')
        escaped = '{"rec\\u0069pe": "r-demo", "recipeVersion": "1"}'
        self.assertEqual(same_but(escaped), '{"rec\\u0069pe": "my-starter", "recipeVersion": "3"}')
        half_pair = '{"recipe": "r-demo", "recipeVersion": "1", "label": "\\ud800"}'
        self.assertEqual(same_but(half_pair), '{"recipe": "my-starter", "recipeVersion": "3", "label": "\\ud800"}')

    def test_a_name_or_version_that_is_not_there_is_a_stop_and_is_not_added(self):
        cases = [('{\n  "label": "x"\n}\n', 'no "recipe" and no "recipeVersion"'),
                 ('{"recipeVersion": "1", "label": "x"}', 'no "recipe" at its top'),
                 ('{"recipe": "r-demo", "label": "x"}', 'no "recipeVersion" at its top'),
                 ('{"label": {"recipe": "r-demo", "recipeVersion": "1"}}', 'no "recipe" and no "recipeVersion"'),
                 ("{}", 'no "recipe" and no "recipeVersion"'), (" { } ", 'no "recipe" and no "recipeVersion"')]
        for text, why in cases:
            with self.subTest(text=text):
                with self.assertRaises(pack_recipe.Stop) as stop:
                    pack_recipe.set_name_and_version(text, "my-starter", "3")
                self.assertIn("manifest.json has " + why, stop.exception.lines[0])
                self.assertIn("changes nothing else", stop.exception.lines[0])

    def test_a_manifest_it_cannot_set_right_is_a_stop_and_not_a_wrong_file(self):
        with mock.patch.object(pack_recipe, "_top_values", return_value=[("recipe", 0, 1), ("recipeVersion", 0, 1)]):
            with self.assertRaises(pack_recipe.Stop) as stop:
                pack_recipe.set_name_and_version('{"recipe": "r-demo", "recipeVersion": "1"}', "my-starter", "3")
        self.assertIn("could not set the name and the version", stop.exception.lines[0])

    def test_the_same_rules_as_the_index_script(self):
        self.assertEqual(pack_recipe.BLOCK_REF.pattern, build_index.BLOCK_REF.pattern)
        self.assertEqual(pack_recipe.EFFECT_NAME.pattern, build_index.EFFECT_NAME.pattern)


class Commit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.sha = "b" * 40

    def test_it_reads_the_commit_from_gits_own_files(self):
        loose = self.top / "loose"
        write(loose / ".git/HEAD", "ref: refs/heads/main\n")
        write(loose / ".git/refs/heads/main", self.sha + "\n")
        packed = self.top / "packed"
        write(packed / ".git/HEAD", "ref: refs/heads/main\n")
        write(packed / ".git/packed-refs", "# pack-refs with: peeled fully-peeled sorted \n%s refs/heads/main\n" % self.sha)
        detached = self.top / "detached"
        write(detached / ".git/HEAD", self.sha + "\n")
        main = self.top / "main"
        write(main / ".git/refs/heads/task", self.sha + "\n")
        write(main / ".git/worktrees/wt/HEAD", "ref: refs/heads/task\n")
        write(main / ".git/worktrees/wt/commondir", "../..\n")
        worktree = self.top / "wt"
        write(worktree / ".git", "gitdir: %s\n" % (main / ".git" / "worktrees" / "wt"))
        for root in (loose, packed, detached, worktree):
            with self.subTest(root=root.name):
                self.assertEqual(pack_recipe.studio_commit(root), self.sha)

    def test_it_says_nothing_when_it_cannot_tell(self):
        none = self.top / "none"
        none.mkdir()
        missing = self.top / "missing"
        write(missing / ".git/HEAD", "ref: refs/heads/main\n")
        odd = self.top / "odd"
        write(odd / ".git/HEAD", "ref: ../../somewhere\n")
        short = self.top / "short"
        write(short / ".git/HEAD", "ref: refs/heads/main\n")
        write(short / ".git/refs/heads/main", "abc\n")
        for root in (none, missing, odd, short):
            with self.subTest(root=root.name):
                self.assertIsNone(pack_recipe.studio_commit(root))

    def test_a_commit_it_read_itself_comes_with_a_warning(self):
        root, recipe = make_studio(self.top)
        write(root / ".git/HEAD", self.sha + "\n")
        code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1", "--out", self.top / "out")
        self.assertEqual((code, got["cameFrom"]), (0, {"kind": "template", "name": "r-demo", "commit": self.sha}))
        self.assertTrue(any(note.startswith("The commit is this checkout's HEAD.") for note in got["notes"]), got["notes"])
        code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1", "--out", self.top / "again",
                             "--commit", COMMIT)
        self.assertEqual((code, got["cameFrom"]["commit"]), (0, COMMIT))
        self.assertFalse(any("checkout's HEAD" in note for note in got["notes"]), "you gave the commit, so no warning")

    def test_a_pack_with_no_known_commit_says_so(self):
        root, recipe = make_studio(self.top)
        code, got = run_json(recipe, "--root", root, "--name", "my-demo", "--version", "1", "--out", self.top / "out")
        self.assertEqual((code, got["cameFrom"]), (0, None))
        self.assertTrue(any("cameFrom is not known" in note for note in got["notes"]))


# ---------------------------------------------------------------------------
# What the script may do
# ---------------------------------------------------------------------------

class Safety(unittest.TestCase):
    def setUp(self):
        self.source = SCRIPT.read_text(encoding="utf-8")
        self.tree = ast.parse(self.source, feature_version=(3, 9))

    def test_it_runs_nothing_and_uses_no_network(self):
        # ast and tokenize parse a .py file and never run it. io holds text in memory. warnings only quiets
        # what the parser says about a recipe's own code.
        allowed = {"argparse", "ast", "hashlib", "io", "json", "math", "os", "re", "stat", "sys", "tokenize",
                   "unicodedata", "warnings", "pathlib"}
        imported, bare, dotted = set(), set(), set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                bare.add(node.func.id)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                dotted.add(node.func.attr)
        self.assertLessEqual(imported, allowed, "a new import: say why it is safe, then add it here")
        self.assertFalse(bare & {"eval", "exec", "compile", "__import__", "breakpoint", "input"})
        self.assertFalse(dotted & {"eval", "exec", "run_path", "run_module", "import_module"})
        banned = {"system", "popen", "startfile", "kill", "fork", "urlopen", "connect", "remove", "unlink", "rmdir",
                  "removedirs", "rmtree", "rename", "write_text", "write_bytes", "truncate"}
        self.assertFalse(dotted & banned)
        self.assertFalse([name for name in dotted if name.startswith(("exec", "spawn"))])

    def test_it_only_reads_files_or_makes_new_ones(self):
        modes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                self.assertEqual(len(node.args), 2, "open() needs its mode spelled out")
                self.assertIsInstance(node.args[1], ast.Constant)
                modes.append(node.args[1].value)
        self.assertEqual(sorted(set(modes)), ["rb", "xb"], "rb reads; xb makes a new file and never overwrites one")

    def test_it_holds_no_private_path_and_is_plain_ascii(self):
        for marker in ("/Users/", "/home/", "C:\\Users"):
            self.assertNotIn(marker, self.source)
        self.source.encode("ascii")

    def test_the_help_names_every_exit_code(self):
        for line in ("Exit 0: ready.", "Exit 1:", "Exit 2:", "It does not guess."):
            self.assertIn(line, pack_recipe.__doc__)


# ---------------------------------------------------------------------------
# What the pages say about it
# ---------------------------------------------------------------------------

class Pages(unittest.TestCase):
    def test_agents_md_puts_the_brand_bot_first_and_names_what_it_needs(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        bot = text.index("## If you are a brand's bot")
        repo = text.index("## If you are changing this repository")
        self.assertLess(bot, repo, "the brand's bot comes first")
        self.assertLess(repo, text.index("## Facts rule"))
        self.assertLess(text.index("## Facts rule"), text.index("## Hard rules"))
        section = text[bot:repo]
        for needed in ("INDEX.md", "recipes/_template/", "tools/pack_recipe.py", "--check", "list_my_recipes",
                       "check_recipe_save", "upload_recipe_files", "save_recipe_draft", "lock_in_recipe",
                       "remove_recipe", "https://app.cfw.social/assets/bot-studio.md", "Facts rule"):
            with self.subTest(needed=needed):
                self.assertIn(needed, section)
        self.assertIn("changeSummary", section, "save_recipe_draft needs it, and the pack report does not print it")
        self.assertIn("tools/build_index.py", text[repo:])

    def test_every_flag_a_page_shows_is_a_real_flag(self):
        source = SCRIPT.read_text(encoding="utf-8")
        seen = set()
        for page in ("AGENTS.md", "INDEX.md", "README.md", "recipes/README.md", "recipes/_template/SKILL.md"):
            for line in (ROOT / page).read_text(encoding="utf-8").splitlines():
                if "pack_recipe.py" in line:
                    seen |= set(re.findall(r"(?<![A-Za-z0-9-])--[a-z][a-z-]*", line))
        self.assertLessEqual({"--name", "--version", "--out", "--check"}, seen, "the pages show the main flags")
        for flag in sorted(seen):
            with self.subTest(flag=flag):
                self.assertIn('ap.add_argument("%s"' % flag, source)

    def test_the_example_in_the_help_is_a_command_that_works(self):
        example = [ln.strip() for ln in pack_recipe.__doc__.splitlines() if ln.strip().startswith("python3 tools/")]
        self.assertEqual(len(example), 2)
        words = example[0].split()[2:]
        self.assertEqual(words[0], "recipes/r-carousel")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp).resolve() / "my-carousel"
            words[words.index("--out") + 1] = str(out)
            code, _, err = run(ROOT / words[0], *words[1:], "--commit", COMMIT)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(example[1].split()[2:-1], ["--check"])
            code, _, err = run("--check", out)
            self.assertEqual((code, err), (0, ""))


if __name__ == "__main__":
    unittest.main()
