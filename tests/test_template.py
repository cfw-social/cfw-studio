"""The "copy me" recipe folder stays a recipe in today's file format. Standard library only.

Run from anywhere:  python3 tests/test_template.py
Also collected by pytest (see pytest.ini).
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "recipes" / "_template"
BLOCK_REF = re.compile(r"\.\./\.\./blocks/(b-[A-Za-z0-9_-]+)")
FACTS_PREFIX = "Facts rule: caption, on-screen and voiceover text"
SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
TOOL = re.compile(r"^[a-z0-9][a-z0-9._-]*(>=[0-9][0-9.]*)?$")


def manifest():
    return json.loads((TEMPLATE / "manifest.json").read_text(encoding="utf-8"))


def facts_lines(path):
    return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith(FACTS_PREFIX)]


def read(rel):
    return (TEMPLATE / rel).read_text(encoding="utf-8")


def section(text, heading):
    """The lines under one `## heading` of a page."""
    found = re.search(r"(?ms)^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), text)
    return found.group(1) if found else ""


def first(pattern, text):
    """The first group of the first match, or "" so that a missing line fails a test and does not break it."""
    found = re.search(pattern, text)
    return found.group(1) if found else ""


def code_blocks(text, lang):
    """The fenced blocks of one language in a page, in order."""
    return re.findall(r"(?ms)^```%s\n(.*?)^```$" % lang, text)


def pack(*argv):
    """Run tools/pack_recipe.py in this process: (exit code, its JSON report)."""
    spec = importlib.util.spec_from_file_location("pack_recipe", ROOT / "tools" / "pack_recipe.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = script.main([str(a) for a in argv] + ["--json"])
    return code, json.loads(out.getvalue())


class Watched(dict):
    """A check from the spec that notes each name whose value is asked for."""

    def __init__(self, check):
        super().__init__(check)
        self.asked = set()

    def __getitem__(self, name):
        self.asked.add(name)
        return super().__getitem__(name)

    def get(self, name, default=None):
        self.asked.add(name)
        return super().get(name, default)


class TemplateRecipe(unittest.TestCase):
    def test_it_holds_todays_files(self):
        for name in ("SKILL.md", "manifest.json", "acceptance.json", "steps/_shared.md"):
            with self.subTest(file=name):
                self.assertTrue((TEMPLATE / name).is_file(), f"{name} is missing")

    def test_skill_has_a_name_and_a_description(self):
        text = (TEMPLATE / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), "SKILL.md must open with front matter")
        head = text.split("---\n", 2)[1]
        self.assertRegex(head, r"(?m)^name: r-your-recipe$")
        self.assertRegex(head, r"(?m)^description: \S")

    def test_manifest_is_in_todays_shape(self):
        m = manifest()
        self.assertEqual(m["manifestFormat"], 1)
        self.assertRegex(m["recipe"], r"^[a-z0-9][a-z0-9-]*$")
        self.assertTrue(m["recipeVersion"] and m["label"])
        d = m["deliverable"]
        self.assertIn(d["kind"], ("image", "video"), "a brand's own recipe makes an image or a video")
        self.assertRegex(d["aspect"], r"^[1-9][0-9]*:[1-9][0-9]*$")
        for side in ("width", "height"):
            self.assertIsInstance(d[side], int)
            self.assertGreater(d[side], 0)
        needs = m["needs"]
        self.assertTrue(needs["os"], "list the systems the recipe was run on")
        self.assertTrue(needs["engines"], "list at least one engine")
        self.assertTrue(set(needs["engines"]) <= {"codex", "claude-code", "api-key"})
        for tool in needs["tools"]:
            self.assertRegex(tool, TOOL)
        self.assertIsInstance(needs["providers"], list)

    def test_inputs_and_steps_point_at_each_other(self):
        m = manifest()
        input_ids = [i["id"] for i in m["inputs"]]
        step_ids = [s["id"] for s in m["steps"]]
        self.assertEqual(len(input_ids), len(set(input_ids)), "input ids must be unique")
        self.assertEqual(len(step_ids), len(set(step_ids)), "step ids must be unique")
        self.assertTrue(step_ids, "a recipe needs at least one step")
        for i in m["inputs"]:
            with self.subTest(input=i["id"]):
                self.assertRegex(i["id"], SNAKE)
                self.assertTrue(i["label"] and i["kinds"])
                self.assertIsInstance(i["required"], bool)
                self.assertLessEqual(i["count"]["min"], i["count"]["max"])
                if i["neededAt"] != "start":
                    self.assertIn(i["neededAt"]["step"], step_ids)
        tools = set(m["needs"]["tools"])
        for s in m["steps"]:
            with self.subTest(step=s["id"]):
                self.assertRegex(s["id"], SNAKE)
                self.assertEqual(s["runsOn"], "computer", "a brand's own recipe may not keep a server step")
                self.assertEqual(s["when"], "always")
                self.assertIsInstance(s["weight"], int)
                self.assertTrue(set(s["uses"]["tools"]) <= tools, "a tool a step uses must be in needs.tools")
                for ref in s.get("canAsk", []):
                    self.assertIn(ref, input_ids)
                for group in (s.get("saves", []), s.get("checks", [])):
                    ids = [x["id"] for x in group]
                    self.assertEqual(len(ids), len(set(ids)))

    def test_every_step_file_is_there(self):
        for s in manifest()["steps"]:
            with self.subTest(step=s["id"]):
                rel = s["instructions"]
                self.assertTrue(rel.endswith(".md") and not rel.startswith("/") and ".." not in rel.split("/"))
                self.assertTrue((TEMPLATE / rel).is_file(), f"{rel} is missing")

    def test_facts_rule_is_the_one_in_agents(self):
        agents = facts_lines(ROOT / "AGENTS.md")
        self.assertEqual(len(agents), 1)
        shared = TEMPLATE / "steps" / "_shared.md"
        self.assertEqual(facts_lines(shared), agents, "Facts rule line differs from AGENTS.md or is missing")
        self.assertIn(agents[0] + "\n", shared.read_text(encoding="utf-8"))
        self.assertIn("\nWhere a step cannot ask the person, leave the line out; if the piece cannot work without the fact, "
                      "stop and name the missing fact.\n", shared.read_text(encoding="utf-8"), "the line the real recipes keep with it")
        writing_step = (TEMPLATE / manifest()["steps"][0]["instructions"]).read_text(encoding="utf-8")
        self.assertIn("Apply the Facts rule in `steps/_shared.md` to every line written here.", writing_step)

    def test_block_paths_exist(self):
        named = set()
        for f in TEMPLATE.rglob("*"):
            if f.is_file():  # a file that is not text, such as one a Finder window leaves, names no block
                named.update(BLOCK_REF.findall(f.read_text(encoding="utf-8", errors="replace")))
        self.assertIn("b-qa-gate", named, "the template shows how a recipe points at a block")
        for name in sorted(named):
            with self.subTest(block=name):
                self.assertTrue((ROOT / "blocks" / name).is_dir(), f"{name} does not exist")

    def test_the_check_step_and_the_spec_name_the_same_looks(self):
        spec = json.loads((TEMPLATE / "acceptance.json").read_text(encoding="utf-8"))
        ids = [c["id"] for c in spec["checks"]]
        self.assertEqual(len(ids), len(set(ids)), "check ids must be unique")
        looks = {c["id"] for c in spec["checks"] if c["type"] == "perceptual"}
        self.assertTrue(looks, "the spec needs at least one look")
        d = manifest()["deliverable"]
        dims = [c for c in spec["checks"] if c["type"] == "dims"]
        self.assertEqual([(c["w"], c["h"]) for c in dims], [(d["width"], d["height"])])
        step = (TEMPLATE / "steps" / "02-check.md").read_text(encoding="utf-8")
        sample = re.search(r"```json\n(.*?)```", step, flags=re.S)
        self.assertIsNotNone(sample, "the check step shows a sample answers file")
        self.assertEqual(set(json.loads(sample.group(1))), looks)

    def test_recipe_yaml_says_it_is_the_later_format(self):
        top = read("recipe.yaml").splitlines()[0]
        self.assertTrue(top.startswith("#"))
        self.assertIn("later format", top)
        self.assertIn("nothing reads this file yet", top)
        notes = [ln for ln in read("recipe.yaml").splitlines() if ln.startswith("#")]
        self.assertIn("# This file does not describe that small recipe. It goes with blocks/_template/block.yaml.", notes)
        block = (ROOT / "blocks" / "_template" / "block.yaml").read_text(encoding="utf-8")
        self.assertIn("  - id: %s\n" % first(r"(?m)^id: (\S+)$", block), read("recipe.yaml"), "it lists the block form it goes with")
        skill = read("SKILL.md")
        self.assertIn("CFW does not read it, and it does not describe this small recipe.", skill)
        self.assertIn("`--leave-out recipe.yaml`", skill)

    def test_the_name_is_the_same_in_every_file_that_holds_it(self):
        name = manifest()["recipe"]
        skill = read("SKILL.md")
        held = {
            "SKILL.md, the name line": first(r"(?m)^name: (\S+)$", skill.split("---\n", 2)[1]),
            "SKILL.md, the title": first(r"(?m)^# (\S+)$", skill),
            "acceptance.json": json.loads(read("acceptance.json"))["recipe"],
            "steps/_shared.md, the title": first(r"\A# (\S+): shared rules\n", read("steps/_shared.md")),
            "recipe.yaml": first(r"(?m)^id: (\S+)$", read("recipe.yaml")),
        }
        for where, value in held.items():
            with self.subTest(where=where):
                self.assertEqual(value, name)
        holders = sorted(f.relative_to(TEMPLATE).as_posix() for f in TEMPLATE.rglob("*")
                         if f.is_file() and name in f.read_text(encoding="utf-8", errors="replace"))
        listed = ["SKILL.md", "acceptance.json", "manifest.json", "recipe.yaml", "steps/_shared.md"]
        self.assertEqual(holders, listed, "a file that holds the name is one the page lists")
        told = section(skill, "Where the recipe name is written")
        self.assertIn("The name `%s` is in five files." % name, told)
        self.assertEqual(sorted(re.findall(r"(?m)^- `([^`]+)`: ", told)), listed)
        self.assertIn("sets the name in `manifest.json` only", told)
        self.assertIn("take this part out of your copy", told)
        left = skill.replace("name: %s\n" % name, "", 1).replace("\n# %s\n" % name, "", 1).replace(told, "", 1)
        self.assertNotIn(name, left, "the page lists each place in SKILL.md that holds the name")

    def test_each_step_file_says_what_its_manifest_entry_says(self):
        m = manifest()
        input_ids = {i["id"] for i in m["inputs"]}
        on_disk = sorted("steps/" + f.name for f in (TEMPLATE / "steps").glob("*.md") if f.name != "_shared.md")
        self.assertEqual(sorted(s["instructions"] for s in m["steps"]), on_disk,
                         "each step file is named by one step, and steps/_shared.md by none")
        saved = set()
        for s in m["steps"]:
            text = read(s["instructions"])
            with self.subTest(step=s["id"]):
                self.assertEqual(set(re.findall(r"saves/([a-z][a-z0-9_]*)\.", text)), {x["id"] for x in s.get("saves", [])},
                                 "the saves the file writes are the saves the manifest lists")
                prior = set(re.findall(r"prior/([a-z][a-z0-9_]*)\.", text))
                if saved:
                    self.assertTrue(prior, "a later step reads what an earlier step saved")
                self.assertLessEqual(prior, saved, "it reads only what an earlier step saved")
                reads = set(re.findall(r"inputs/([a-z][a-z0-9_]*)/", text))
                if s.get("canAsk"):
                    self.assertTrue(reads, "a step that may ask for an input reads one")
                self.assertLessEqual(reads, input_ids, "it reads only the inputs the manifest lists")
                self.assertEqual(re.findall(r"(?m)^- `([a-z][a-z0-9_]*)`:", section(text, "Checks")),
                                 [c["id"] for c in s.get("checks", [])], "the checks are the ones the manifest lists")
                may_ask = set(re.findall(r"This step may ask for `([a-z][a-z0-9_]*)`", text))
                self.assertEqual(may_ask, set(s.get("canAsk", [])), "what it may ask for is what canAsk lists")
                if not may_ask:
                    self.assertIn("This step has no `canAsk`.", text)
            saved |= {x["id"] for x in s.get("saves", [])}
        shown = set(re.findall(r"inputs/([a-z][a-z0-9_]*)/", read("steps/_shared.md")))
        self.assertTrue(shown, "steps/_shared.md shows one input as its example")
        self.assertLessEqual(shown, input_ids)

    def test_every_step_label_is_the_title_of_its_page(self):
        for s in manifest()["steps"]:
            with self.subTest(step=s["id"]):
                title = first(r"(?m)^# (.*)$", read(s["instructions"]))
                self.assertTrue(title, "the page has a title")
                self.assertEqual(s["label"], title, "manifest.json and the page name the step in the same words")

    def test_every_step_page_says_how_many_times_the_bot_may_try_again(self):
        for s in manifest()["steps"]:
            with self.subTest(step=s["id"]):
                said = re.findall(r"`maxCheckRetries`[^.\n\d]*(\d+)", read(s["instructions"]))
                self.assertEqual(said, [str(s["maxCheckRetries"])], "the page gives the number of this step once")

    def test_skill_md_names_the_step_files_that_are_there(self):
        named = set(re.findall(r"`(steps/[A-Za-z0-9_.-]+\.md)`", read("SKILL.md")))
        for rel in sorted(named):
            with self.subTest(file=rel):
                self.assertTrue((TEMPLATE / rel).is_file(), f"SKILL.md names {rel}, which is not there")
        for s in manifest()["steps"]:
            with self.subTest(step=s["id"]):
                self.assertIn(s["instructions"], named, "SKILL.md says where each step is")
        self.assertIn("steps/_shared.md", named)

    def test_the_manifest_the_spec_and_the_pages_agree_on_what_is_made(self):
        m = manifest()
        d = m["deliverable"]
        share = gcd(d["width"], d["height"])
        self.assertEqual(d["aspect"], "%d:%d" % (d["width"] // share, d["height"] // share), "the aspect is the width to the height")
        spec = json.loads(read("acceptance.json"))
        crops = [c["crop"] for c in spec["checks"] if "crop" in c]
        self.assertTrue(crops, "the spec looks at the picture")
        self.assertEqual(set(crops), {"%d:%d:0:0" % (d["width"], d["height"])}, "each check here looks at the whole picture")
        for where, text in (("steps/02-check.md", read("steps/02-check.md")), ("acceptance.json, the note", spec["_note"])):
            with self.subTest(where=where):
                self.assertEqual(re.findall(r"--kind ([a-z]+)", text), [d["kind"]],
                                 "it says once which kind b-qa-gate checks, and that is the kind the recipe makes")
        self.assertEqual(sum(s["weight"] for s in m["steps"]), 100, "the starter's step weights add up to 100")
        line = first(r"(?m)^- `needs\.os`: (.*)$", read("SKILL.md"))
        said = re.findall(r"`([a-z]+)`", line.split("This template lists", 1)[-1].split("because", 1)[0])
        self.assertEqual(said, m["needs"]["os"], "SKILL.md names the systems the manifest lists, and no other")
        names = {"macos", "windows", "linux"}  # as CFW writes them when it looks for a bot to give an order to
        self.assertLessEqual(set(said), names)
        self.assertEqual(set(re.findall(r"`([a-z]+)`", line.split("CFW gives", 1)[0])), names)
        self.assertIn("CFW gives an order only to a bot whose system is on this list. A bot on any other system gets no order.", line)
        self.assertIn("To try it on another system, add that system in a new draft first.", line)
        self.assertIn("CFW gives an order only to a bot whose system (`macos`, `windows` or `linux`) is on that list",
                      (ROOT / "AGENTS.md").read_text(encoding="utf-8"))

    def test_the_samples_for_manifest_json_are_real(self):
        m = manifest()
        samples = re.findall(r"`(\{[^`]*\})`", section(read("SKILL.md"), "What to change in `manifest.json`"))
        self.assertEqual(sorted(k for text in samples for k in json.loads(text)), ["inputPresent", "step"])
        for text in samples:
            for kind, name in json.loads(text).items():
                with self.subTest(sample=text):
                    self.assertIn(name, [x["id"] for x in m["steps" if kind == "step" else "inputs"]])

    def test_a_copy_packs_ready_with_the_command_agents_md_gives(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        command = first(r"(?m)^   (python3 tools/pack_recipe\.py <your copy> .*)$", agents)
        self.assertEqual(re.findall(r"--[a-z-]+", command), ["--name", "--version", "--from", "--commit", "--out"],
                         "the page gives the flags this test packs with")
        self.assertIn("For a copy of the starter, write `recipes/_template`.", agents)
        name = manifest()["recipe"]
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp).resolve()
            shutil.copytree(TEMPLATE, top / "copy")
            code, got = pack(top / "copy", "--name", "my-first", "--version", "1", "--from", "recipes/_template",
                             "--commit", "a" * 40, "--out", top / "out")
            self.assertEqual((code, got["ready"], got["problems"]), (0, True, []), "CFW's rules, as the pack script has them")
            self.assertEqual((got["recipe"], got["recipeVersion"]), ("my-first", "1"))
            self.assertEqual(got["cameFrom"], {"kind": "template", "name": "recipes/_template", "commit": "a" * 40})
            self.assertEqual(got["uses"], {"blocks": ["b-qa-gate"], "effects": []})
            notes = "\n".join(got["notes"])
            # What SKILL.md tells the reader to expect from the report.
            self.assertIn("The old name %s is still written in SKILL.md, acceptance.json, recipe.yaml, steps/_shared.md." % name, notes)
            self.assertIn("recipe.yaml is in the pack.", notes)
            self.assertIn("Add a short LEARNINGS.md at the top", notes)
            self.assertIn("Add a short `LEARNINGS.md` at the top of your copy", read("SKILL.md"))
            code, again = pack("--check", top / "out")
            self.assertEqual((code, again["problems"], again["files"]), (0, [], got["files"]))
            # manifest.json is the first file the page says to change: the other files are still named.
            by_hand = top / "copy" / "manifest.json"
            by_hand.write_text(by_hand.read_text(encoding="utf-8").replace(name, "my-first"), encoding="utf-8")
            code, got = pack(top / "copy", "--name", "my-first", "--version", "1", "--from", "recipes/_template",
                             "--commit", "a" * 40, "--out", top / "out1")
            self.assertEqual((code, got["problems"]), (0, []))
            self.assertIn("The old name %s is still written in SKILL.md, acceptance.json, recipe.yaml, steps/_shared.md." % name,
                          "\n".join(got["notes"]))
            # The same copy, set right the way the page says: no note is left about the name or the later format.
            for rel in ("SKILL.md", "acceptance.json", "steps/_shared.md"):
                file = top / "copy" / rel
                file.write_text(file.read_text(encoding="utf-8").replace(name, "my-first"), encoding="utf-8")
            (top / "copy" / "LEARNINGS.md").write_text("1: the first version.\n", encoding="utf-8")
            code, got = pack(top / "copy", "--name", "my-first", "--version", "1", "--from", "recipes/_template",
                             "--commit", "a" * 40, "--out", top / "out2", "--leave-out", "recipe.yaml")
            self.assertEqual((code, got["problems"]), (0, []))
            notes = "\n".join(got["notes"])
            for gone in ("The old name", "recipe.yaml is in the pack", "LEARNINGS.md"):
                with self.subTest(gone=gone):
                    self.assertNotIn(gone, notes)
            self.assertNotIn("recipe.yaml", [f["path"] for f in got["files"]])

    def test_every_command_in_the_check_step_is_real(self):
        step = read("steps/02-check.md")
        shell = code_blocks(step, "bash")
        self.assertEqual(len(shell), 3, "the check step shows three commands")
        calls = re.findall(r'python3 "\$BLOCKS_DIR/([A-Za-z0-9_./-]+\.py)"((?:[^\n\\]|\\\n)*)', step)
        self.assertEqual(len(calls), 2, "the check step runs b-qa-gate twice")
        for script, args in calls:
            with self.subTest(script=script):
                source = ROOT / "blocks" / script
                self.assertTrue(source.is_file(), f"{script} is not in blocks/")
                takes = set(re.findall(r'add_argument\("(--[a-z-]+)"', source.read_text(encoding="utf-8")))
                flags = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", args))
                self.assertTrue(flags, "the command gives flags")
                self.assertLessEqual(flags, takes, "each flag is one the script takes")
        for var, home in (("RECIPE_DIR", TEMPLATE), ("BLOCKS_DIR", ROOT / "blocks")):
            named = set(re.findall(r"\$%s/([A-Za-z0-9_./-]*[A-Za-z0-9])" % var, step))
            self.assertTrue(named, f"the check step names a file under ${var}")
            for rel in sorted(named):
                with self.subTest(file=f"${var}/{rel}"):
                    self.assertTrue((home / rel).is_file(), "the file is not there")
        # A work file is written by a command, or by hand where the page says so, before any line reads it.
        written = set()
        for line in step.splitlines():
            by_hand = first(r"in `(work/[^`]+)`:$", line)
            out = re.findall(r"--out (work/[A-Za-z0-9_.-]*[A-Za-z0-9])", line)
            for path in re.findall(r"work/[A-Za-z0-9_.-]*[A-Za-z0-9]", line):
                if path != by_hand and path not in out:
                    with self.subTest(read=path):
                        self.assertIn(path, written, "an earlier line must write this file")
            written.update(out + [by_hand] if by_hand else out)
        self.assertEqual(len(written), 3, "the scorecard, the answers and the final scorecard")
        gate = (ROOT / "blocks" / "b-qa-gate" / "check.py").read_text(encoding="utf-8")
        names = first(r"(?m)^(EXIT_[A-Z_, ]+) = [0-9, ]+$", gate)
        values = first(r"(?m)^EXIT_[A-Z_, ]+ = ([0-9, ]+)$", gate)
        self.assertTrue(names and values, "check.py sets its exit codes on one line")
        code = dict(zip(names.split(", "), values.split(", ")))
        self.assertEqual(first(r"(?m)^ +([0-9|]+)\) ;;", shell[0]).split("|"), [code["EXIT_OK"], code["EXIT_LOOKS"]],
                         "the command goes on only when the gate passed or the looks are owed")
        self.assertIn("(%s: looks are owed" % code["EXIT_LOOKS"], shell[0])
        self.assertIn("Exit %s blocks: fix the image" % code["EXIT_FAIL"], step)
        self.assertIn("Exit %s means the command was wrong" % code["EXIT_USAGE"], step)
        samples = code_blocks(step, "json") + re.findall(r"`saves/qa_report\.json`: `(\{.*\})`", step)
        self.assertEqual(len(samples), 2, "the answers file and the report are both shown")
        for sample in samples:
            with self.subTest(sample=sample[:30]):
                try:
                    json.loads(sample)
                except ValueError as wrong:
                    self.fail("the JSON sample does not parse: %s" % wrong)
        scripts = re.findall(r"(?s)<<'PY'\n(.*?)\nPY\n", step)
        self.assertEqual(len(scripts), 1, "the check step shows one Python script")
        try:
            compile(scripts[0], "steps/02-check.md", "exec")
        except SyntaxError as wrong:
            self.fail("the Python sample does not parse: %s" % wrong)

    @unittest.skipUnless(all(shutil.which(tool) for tool in ("bash", "python3", "ffmpeg", "ffprobe")), "needs bash, python3, ffmpeg and ffprobe")
    def test_the_check_step_runs_as_its_page_says(self):
        step = read("steps/02-check.md")
        gate, record, save = code_blocks(step, "bash")
        answers = code_blocks(step, "json")[0]
        d = manifest()["deliverable"]
        env = dict(os.environ, RECIPE_DIR=str(TEMPLATE), BLOCKS_DIR=str(ROOT / "blocks"), PYTHONDONTWRITEBYTECODE="1")

        def folder(work, size):
            (work / "prior").mkdir(parents=True)
            made = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=%s" % size, "-frames:v", "1",
                                   "-update", "1", str(work / "prior" / "image.png")], capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stderr)
            return work

        def run(block, work):
            return subprocess.run(["bash", "-c", block], cwd=str(work), env=env, capture_output=True, text=True)

        with tempfile.TemporaryDirectory() as tmp:
            good = folder(Path(tmp).resolve() / "good", "%dx%d" % (d["width"], d["height"]))
            got = run(gate + 'exit "$rc"\n', good)
            self.assertEqual(str(got.returncode), first(r"\((\d+): looks are owed", gate), "a good image leaves only the looks owed\n" + got.stderr)
            (good / "work" / "answers.json").write_text(answers, encoding="utf-8")
            got = run(record, good)
            self.assertEqual(got.returncode, 0, "the answers the page shows are taken\n" + got.stderr)
            got = run(save, good)
            self.assertEqual(got.returncode, 0, got.stderr)
            report = json.loads((good / "saves" / "qa_report.json").read_text(encoding="utf-8"))
            self.assertEqual((report["verdict"], set(report["scores"])), ("PASS", set(json.loads(answers))))
            self.assertEqual(set(report), set(json.loads(first(r"`saves/qa_report\.json`: `(\{.*\})`", step))), "the report has the keys the page shows")
            self.assertEqual((good / "saves" / "final.png").read_bytes(), (good / "prior" / "image.png").read_bytes())
            said_no = {look: dict(answer, answer="no") for look, answer in json.loads(answers).items()}
            (good / "work" / "answers.json").write_text(json.dumps(said_no), encoding="utf-8")
            self.assertEqual(run(record, good).returncode, 1, "a `no` makes the image fail")
            got = run(gate.replace("--spec", "--no-such-flag"), good)
            self.assertEqual((got.returncode, "(exit 2)" in got.stderr), (1, True), "exit 2: the command was wrong\n" + got.stderr)
            small = folder(Path(tmp).resolve() / "small", "540x540")
            got = run(gate, small)
            self.assertEqual((got.returncode, "(exit 1)" in got.stderr), (1, True), "exit 1: an image of the wrong size is blocked\n" + got.stderr)

    def test_every_input_is_read_by_a_step_and_asked_for_where_it_is_needed(self):
        m = manifest()
        self.assertTrue(m["inputs"], "the starter shows one input")
        may_ask = {s["id"]: s.get("canAsk", []) for s in m["steps"]}
        for i in m["inputs"]:
            with self.subTest(input=i["id"]):
                readers = [s["id"] for s in m["steps"] if "inputs/%s/" % i["id"] in read(s["instructions"])]
                self.assertTrue(readers, "no step page reads this input")
                for step, asks in may_ask.items():
                    if i["id"] in asks:
                        self.assertIn(step, readers, "a step that may ask for an input reads it")
                if i["neededAt"] != "start":
                    self.assertIn(i["id"], may_ask.get(i["neededAt"]["step"], []), "the step that needs the input may ask for it")

    def test_file_types_and_sizes_are_the_same_on_every_page(self):
        m = manifest()
        d = m["deliverable"]
        types = {"image": ("png", "jpg", "jpeg", "webp"), "video": ("mp4", "mov"), "json": ("json",)}
        pages = "".join(read(s["instructions"]) for s in m["steps"])
        drawing = "".join(code_blocks(read("SKILL.md"), "text")[:1])
        self.assertEqual(["steps/%s-%s.md" % pair for pair in re.findall(r"(\d+) ([a-z_]+)", drawing)],
                         [s["instructions"] for s in m["steps"]], "the drawing in SKILL.md shows each step, in order")
        drawn = re.findall(r"\(([^)]*)\)", drawing)
        self.assertEqual(len(drawn), len(m["steps"]), "the drawing shows what each step saves")
        for s, files in zip(m["steps"], drawn):
            names = []
            for save in s["saves"]:
                with self.subTest(step=s["id"], save=save["id"]):
                    exts = sorted(set(re.findall(r"(?:saves|prior)/%s\.([a-z0-9]+)" % save["id"], pages)))
                    self.assertEqual(len(exts), 1, "the pages give this save one file type")
                    self.assertIn(exts[0], types[save["kind"]], "the file type fits the kind of the save")
                    if save["preview"]:
                        self.assertEqual(save["kind"], d["kind"], "a save that is shown is the kind the recipe makes")
                    names.append("%s.%s" % (save["id"], exts[0]))
            with self.subTest(step=s["id"]):
                self.assertEqual(files.split(", "), names, "the drawing names the files the step saves")
        size = "%d by %d" % (d["width"], d["height"])
        make = m["steps"][0]
        page = read(make["instructions"])
        for where, text in (("manifest.json, the check", " ".join(c["label"] for c in make["checks"])),
                            ("You must produce", section(page, "You must produce")), ("Checks", section(page, "Checks"))):
            with self.subTest(where=where):
                self.assertEqual(re.findall(r"\d+ by \d+", text), [size], "it gives the size the manifest gives")
        ids = " ".join(c["id"] for c in json.loads(read("acceptance.json"))["checks"])
        self.assertEqual(re.findall(r"(\d+)x(\d+)", ids), [(str(d["width"]), str(d["height"]))], "a check id that names a size names this one")

    def test_skill_md_keeps_the_lines_a_bot_relies_on(self):
        skill = read("SKILL.md")
        m = manifest()
        said = re.findall(r"`([a-z-]+)`", first(r"(?m)^- `needs\.engines`: .* at least one of (.*)$", skill))
        # The page lists every engine CFW takes. The manifest lists the ones this starter names.
        self.assertEqual(said, ["codex", "claude-code", "api-key"], "SKILL.md names the engines CFW takes")
        self.assertEqual(m["needs"]["engines"], [e for e in said if e in m["needs"]["engines"]], "the manifest lists only engines the page names")
        self.assertIn("- `recipe`: the folder name. A template here starts with `r-`. A brand's own recipe starts with `my-`.\n", skill)
        self.assertTrue(m["recipe"].startswith("r-"), "the starter is a template")
        self.assertIn("\nAdd a short `LEARNINGS.md` at the top of your copy: one line for each version, saying what changed and why. "
                      "Keep brand facts out of it. This template has none, so the pack report asks for one.\n", skill)
        self.assertFalse((TEMPLATE / "LEARNINGS.md").exists(), "the page says the starter has no LEARNINGS.md")
        blocks = set(re.findall(r"`(b-[a-z0-9-]+)`", skill))
        self.assertTrue(blocks, "SKILL.md names a block")
        for name in sorted(blocks):
            with self.subTest(block=name):
                self.assertTrue((ROOT / "blocks" / name).is_dir(), f"SKILL.md names {name}, which is not in blocks/")
        files = set(re.findall(r"`([A-Za-z0-9_./-]+\.(?:md|json|yaml|py))`", skill)) - {"LEARNINGS.md"}
        self.assertGreaterEqual(len(files), 8, "SKILL.md names its own files and the ones at the top")
        for rel in sorted(files):
            with self.subTest(file=rel):
                self.assertTrue((TEMPLATE / rel).is_file() or (ROOT / rel).is_file(), f"SKILL.md names {rel}, which is not there")

    def test_the_spec_asks_only_for_checks_b_qa_gate_knows(self):
        gate = (ROOT / "blocks" / "b-qa-gate" / "check.py").read_text(encoding="utf-8")
        kind = manifest()["deliverable"]["kind"]
        table = first(r'(?ms)^KINDS = \{\n(.*?)^\}', gate)
        known = set(re.findall(r'"([a-z_]+)": c_', first(r'(?s)"%s": \{(.*?)\}' % kind, table)))
        self.assertTrue(known, "check.py lists the checks it knows for this kind")
        if '"perceptual"' in gate:  # a look is not in the table: the script handles it apart
            known.add("perceptual")
        checks = json.loads(read("acceptance.json"))["checks"]
        self.assertTrue(checks, "the spec has checks")
        for c in checks:
            with self.subTest(check=c["id"]):
                self.assertIn(c["type"], known, "b-qa-gate does not know this type of check")

    def gate(self):
        """What blocks/b-qa-gate/check.py holds. Not an import: that would leave a __pycache__ folder in the block."""
        source = ROOT / "blocks" / "b-qa-gate" / "check.py"
        held = {"__name__": "check", "__file__": str(source)}
        exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), held)
        return held

    def test_the_spec_blocks_a_picture_that_is_almost_black_or_almost_flat(self):
        d, gate = manifest()["deliverable"], self.gate()
        size = json.dumps({"streams": [{"codec_type": "video", "width": d["width"], "height": d["height"]}]}).encode()
        checks = [c for c in json.loads(read("acceptance.json"))["checks"] if c["type"] != "perceptual"]
        for what, pixels, blocked in (("a picture", bytes(range(256)), []), ("black", bytes(256), ["frame_not_black", "not_a_flat_card"]),
                                      ("almost black", bytes([0, 12]) * 128, ["frame_not_black", "not_a_flat_card"]),
                                      ("almost flat", bytes([120, 140]) * 128, ["not_a_flat_card"])):
            with self.subTest(picture=what):
                tools = gate["Tools"]()
                tools.run = lambda tool, args, binary=False: (0, size if tool == "ffprobe" else pixels, "")
                rows = gate["run_checks"](gate["Ctx"](d["kind"], tools, "image.png", "."), checks, tools)
                got = {r["id"]: r["status"] for r in rows}
                self.assertEqual([c["id"] for c in checks if got[c["id"]] != "PASS"], blocked)

    def test_every_name_in_a_check_is_one_b_qa_gate_reads(self):
        d, gate = manifest()["deliverable"], self.gate()
        tools = gate["Tools"]()
        size = json.dumps({"streams": [{"codec_type": "video", "width": d["width"], "height": d["height"]}]}).encode()
        # ffprobe and ffmpeg get made-up answers, so this test runs without them.
        tools.run = lambda tool, args, binary=False: (0, size if tool == "ffprobe" else bytes(range(256)) * 3, "")

        def not_read(check):
            """The names in a check that the gate never asks for, and what it says about the check."""
            check = Watched(check)
            rows = gate["run_checks"](gate["Ctx"](d["kind"], tools, "image.png", "."), [check], tools)
            return sorted(set(check) - check.asked), rows[-1]["detail"]  # a missing tool adds a row in front

        checks = json.loads(read("acceptance.json"))["checks"]
        self.assertTrue(checks, "the spec has checks")
        for c in checks:
            with self.subTest(check=c.get("id")):
                names, said = not_read(c)
                self.assertEqual(names, [], "b-qa-gate does not read this name for this check. " + said)
                self.assertIn("made_up", not_read(dict(c, made_up=1))[0], "this test can still tell a name the gate does not read")

    def test_the_making_step_and_the_shared_rules_say_the_same(self):
        make, shared = read("steps/01-make.md"), read("steps/_shared.md")

        def brief_fields(text):
            return re.findall(r"`([a-z_]+)`", first(r"(?m)^.*`brief\.json`[^\n]*?: (.*)$", text))

        def input_files(text):
            return set(re.findall(r"inputs/[a-z][a-z0-9_]*/[A-Za-z0-9_.-]*[A-Za-z0-9]", text))

        self.assertEqual(brief_fields(shared), ["intent", "targets", "brand"], "steps/_shared.md names the fields of the brief")
        self.assertEqual(brief_fields(make), brief_fields(shared), "both pages name the same fields of the brief")
        self.assertTrue(input_files(make), "the making step reads an input file")
        self.assertEqual(input_files(make), input_files(shared), "both pages name the same input file")
        rows = re.findall(r"(?m)^\| `([a-z_]+)[/.]", section(shared, "The step workdir"))
        self.assertEqual(rows, ["inputs", "brief", "prior", "saves", "work", "needs_input"], "the names CFW's orders use")
        for s in manifest()["steps"]:
            with self.subTest(step=s["id"]):
                used = set(re.findall(r"`([a-z_]+)/[a-z_/]+\.[a-z]+`", read(s["instructions"]))) - {"steps"}
                self.assertTrue(used, "the step page names the files it reads and writes")
                self.assertLessEqual(used, set(rows), "each folder a step page names is one steps/_shared.md explains")
        self.assertIn("write `needs_input.json` as `steps/_shared.md` shows", make)
        sample = "".join(code_blocks(shared, "json")[:1])
        self.assertIn('"inputId"', sample, "steps/_shared.md shows the file the making step is told to write")


if __name__ == "__main__":
    unittest.main(verbosity=2)
