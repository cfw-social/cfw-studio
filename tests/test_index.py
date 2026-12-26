"""INDEX.md must match the folders. Standard library only.

Run from anywhere:  python3 tests/test_index.py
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
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "INDEX.md"
BLOCK_REF = re.compile(r"\.\./\.\./blocks/(b-[A-Za-z0-9_-]+)")  # the rule in test_repo_rules.py
RECIPE_LINES = ["Makes", "Output", "Inputs", "Blocks", "Effects", "Tools", "Paid providers", "Steps", "Read first"]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_index = load("build_index")


def names(area, prefix):
    return sorted(p.name for p in (ROOT / area).glob(prefix + "*") if p.is_dir())


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return build_index.main(argv)


def loud(argv):
    """(exit code, what it printed as errors)."""
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = build_index.main(argv)
    return code, err.getvalue()


NUMBER_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                "sixteen seventeen eighteen nineteen twenty").split()


def small_repo(root):
    """One recipe, one block and one effect, in the shapes the real folders use."""
    (root / "blocks" / "b-one").mkdir(parents=True)
    (root / "blocks" / "b-one" / "README.md").write_text("# b-one\n\nChecks one thing. Then more words.\n", encoding="utf-8")
    (root / "blocks" / "b-one" / "SKILL.md").write_text("# b-one\n", encoding="utf-8")
    fx = root / "effects" / "e-one"
    fx.mkdir(parents=True)
    (fx / "SKILL.md").write_text("# e-one\n", encoding="utf-8")
    (fx / "effect.yaml").write_text(
        'id: e-one\nkind: effect\nlabel: "One"\nsummary: "Does one thing."\nfx_name: one\n'
        "needs:\n  tools:\n    - python3\n  providers: []\n",
        encoding="utf-8",
    )
    r = root / "recipes" / "r-one"
    (r / "steps").mkdir(parents=True)
    (r / "SKILL.md").write_text("---\nname: r-one\ndescription: Make one picture. With care.\n---\n", encoding="utf-8")
    (r / "steps" / "01.md").write_text("Run `../../blocks/b-one/check.py`, then the e-one effect.\n", encoding="utf-8")
    manifest = {
        "manifestFormat": 1, "recipe": "r-one", "recipeVersion": "1", "label": "One",
        "deliverable": {"kind": "image", "aspect": "1:1", "width": 1080, "height": 1080},
        "needs": {"tools": ["python3"], "providers": []},
        "inputs": [{"id": "topic", "required": True}],
        "steps": [{"id": "make", "runsOn": "computer", "uses": {"tools": ["python3"]}, "instructions": "steps/01.md"}],
    }
    (r / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def two_of_each(root):
    """A second block and a second effect that no recipe uses yet."""
    (root / "blocks" / "b-two").mkdir()
    (root / "blocks" / "b-two" / "README.md").write_text("# b-two\n\nDoes two things.\n", encoding="utf-8")
    (root / "blocks" / "b-two" / "SKILL.md").write_text("# b-two\n", encoding="utf-8")
    two = root / "effects" / "e-two"
    two.mkdir()
    (two / "SKILL.md").write_text("# e-two\n", encoding="utf-8")
    (two / "effect.yaml").write_text('id: e-two\nlabel: "Two"\nsummary: "Does two things."\n', encoding="utf-8")


def effect_text(needs="needs:\n  tools:\n    - python3\n  providers: []\n", **keys):
    """An effect.yaml for e-one: its top lines, with any of them written another way, then what it needs."""
    lines = {"id": "e-one", "label": '"One"', "summary": '"Does one thing."'}
    lines.update(keys)
    return "".join("%s: %s\n" % pair for pair in lines.items()) + needs


GONE = object()  # a key to take out of a manifest


class YamlShapes(unittest.TestCase):
    """The small YAML reader gives the value a real YAML reader gives, or it stops."""

    def effect(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "effect.yaml"
            path.write_text(text, encoding="utf-8")
            return build_index.effect_fields(path)

    def front(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SKILL.md"
            path.write_text("---\n" + text + "---\n", encoding="utf-8")
            return build_index.front_matter(path)

    def stops(self, read, text):
        with self.assertRaises(build_index.IndexError_, msg=repr(text)):
            read(text)

    def test_a_no_break_space_is_text_and_not_a_blank(self):
        for odd in ("\u00a0", "\u3000", "\u2003"):
            with self.subTest(odd=odd):
                self.stops(self.effect, effect_text(kind=odd + "One"))  # it is not cut off: the reader stops
                for value in ("One" + odd, "One" + odd + "#two", "One" + odd + "# two"):
                    self.assertEqual(self.effect(effect_text(kind=value))["kind"], value)
                    self.assertEqual(self.front("description: " + value + "\n"), {"description": value})
                tools = self.effect(effect_text("needs:\n  tools:\n    - a" + odd + "#b\n"))["tools"]
                self.assertEqual(tools, ["a" + odd + "#b"])
                self.stops(self.effect, effect_text(kind="k\n  " + odd))  # YAML reads it as more of the value

    def test_a_file_that_is_one_map_in_braces_stops(self):
        for text in ("{description: One}\n", '{"description": "One"}\n'):
            with self.subTest(text=text), self.assertRaisesRegex(build_index.IndexError_, "a line this script does not know"):
                self.front(text)  # its description must not be passed over
        for text in ("{description: One}: x\n", "[description]: One\n"):
            with self.subTest(text=text):
                self.stops(self.front, text)
        with self.assertRaisesRegex(build_index.IndexError_, "a line this script does not know"):
            self.effect('{id: e-one, label: "One", summary: "Does one thing."}\n')

    def test_a_line_end_from_windows_is_still_a_line_end(self):
        self.assertEqual(self.effect(effect_text(kind="k").replace("\n", "\r\n"))["kind"], "k")


    def test_a_date_and_time_is_not_text(self):
        for value in ("2026-12-26", "2026-12-26 10:00:00 Z", "2026-12-26  10:00:00  Z", "2026-12-26 10:00:00.5 Z",
                      "2026-1-2 1:00:00 Z", "2026-12-26T10:00:00Z", "2026-12-26t10:00:00 Z", "2026-12-26\t10:00:00\tZ",
                      "2026-12-26 10:00:00 +05:30", "2026-12-26 10:00:00+5", "2026-12-26 10:00:00. Z"):
            with self.subTest(value=value):
                self.stops(self.effect, effect_text(kind=value))
                self.stops(self.effect, effect_text("needs:\n  tools:\n    - " + value + "\n"))
                self.stops(self.front, "description: " + value + "\n")
        words = "2026-12-26 10:00:00 Zulu"  # no date: YAML reads it as text
        self.assertEqual(self.effect(effect_text(kind=words))["kind"], words)

    def test_front_matter_that_is_all_moved_in_reads_the_same(self):
        self.assertEqual(self.front(" description: Real one.\n"), {"description": "Real one."})
        self.assertEqual(self.front("  name: r-one\n  description: Real one.\n"), {"description": "Real one."})
        self.assertEqual(self.front("  name: r-one\n  more:\n    - a\n"), {})
        self.stops(self.front, "  name: r-one\ndescription: Real one.\n")
        self.stops(self.front, "  name:\n description: Real one.\n")


    def test_a_list_with_a_quote_after_a_key_mark_or_a_tag_stops(self):
        rest = 'engine: standalone\nzzz:\n  x ": 1]\n'
        self.stops(self.effect, effect_text() + 'other: [? "a]\n' + rest)
        self.stops(self.effect, effect_text() + 'other: [!!str "a]\n' + rest)
        self.stops(self.effect, effect_text() + 'other: [&n "a]\n' + rest)
        self.stops(self.front, 'other: [!!str "a]\ndescription: One.\nzzz:\n  x ": 1]\n')
        self.reads('other: [a, b!, c&d, "e"]\n')

    def test_a_list_that_leaves_doubt_about_where_it_ends_stops(self):
        for more in ("other: [a,#b]\n", "other: [#fff]\n", 'other: ["a"#b]\n', 'other: {"a":#b}\n', "other: [a:'b, 'c]\n", 'other: [a:"b, "c]\n',
                     'other: ["a ]", c"d]\n', "other: [a, it's]\n", "other: [a, # ]\n", "other: [? a]\n", "other: [a, ?]\n", "other: [&n a]\n",
                     "other: [!!str a]\n", "other:\n  - {a: *n 'b'}\n"):
            with self.subTest(more=more):
                self.odd(more, "a list in [ ] or { } this script does not read: ", "Put each word in it in double quotes, or write one on each line, after `- `")
        for more in ("other: [a}\n", "other: {a: [b}]\n", "other: [a]]\n", "other: {a: 1}}\n"):
            with self.subTest(more=more):
                self.refuses(more)
        for more in ("other: [a:b, -c, 12:30, http://x.co/a]\n", 'other: [ "a, [" , \'b ]\' ]\n', 'other: {"k":\'v }\', a: "b", c: , d: [e, {f: g}]}\n', "more: &n b\nother: [*n, a]\n",
                     "other:\n  - [a, [b]] # c\n", "other: [   ]\n"):
            with self.subTest(more=more):
                self.reads(more)
        # YAML reads the note, or the quote, to the end of the list on a later line: the keys between are words in it
        wrong = ("extra: [a,#b]\nsummary: Not in YAML,\nc: d]\n", "extra: [a:'b, 'c]\nneeds:\n  tools:\n    - not-in-yaml\nmore: d']\n")
        for more in wrong:
            with self.subTest(more=more):
                self.stops(self.effect, 'id: e-one\nlabel: "One"\n' + more)
                self.stops(self.effect, effect_text("") + more)
        self.stops(self.front, "tags: [a:'b, 'c]\ndescription: Not in YAML.\nmore: d']\n")

    def odd(self, more, *says):
        """The reader stops on these lines and says what to do, even if YAML has a way to read them."""
        for read, text in ((self.effect, effect_text() + more + "engine: standalone\n"), (self.front, more + "description: One.\n")):
            with self.assertRaises(build_index.IndexError_, msg=repr(more)) as stop:
                read(text)
            for words in says:
                self.assertIn(words, str(stop.exception), repr(more))

    def test_a_code_in_double_quotes_is_one_yaml_knows(self):
        for value in ('"\\d+"', '"^\\w$"', '"\\x4"', '"\\u12"', '"\\U0001F60"', '"\\U00110000"', '"\\8"', '"\\\'"', '"C:\\Users"'):
            for more in ("other: " + value + "\n", "other:\n  - " + value + "\n", "other:\n  " + value + ": b\n", "other: [" + value + "]\n"):
                with self.subTest(more=more):
                    self.refuses(more)
        self.odd('other: "\\d+"\n', "a quoted value this script does not read", "In double quotes, write \\\\ for a \\ and \\\" for a quote")
        for value in ('"\\\\d+"', '"\\x41 \\u00e9 \\U0001F600 \\U0010ffff"', '"\\n\\t\\"\\/\\\\\\e\\N\\_\\L\\P\\0\\a\\b\\v\\f\\r\\ "', "'\\d+'", "\\d+", "a \\d"):
            with self.subTest(value=value):
                self.reads("other: " + value + "\n")
                self.reads("other:\n  - " + value + "\n")

    def test_a_value_or_a_key_that_only_some_readers_take_stops(self):
        for more in ("other: =\n", "other:\n  - =\n", "other:\n  <<: foo\n", "other:\n  - <<: {b: c}\n", "<<: {b: c}\n", "a" * 1001 + ": b\n", "'" + "a" * 1001 + "': b\n"):
            with self.subTest(more=more[:40]):
                self.odd(more, "this script does not ")
        self.reads("other: ==\na<<: 1\n" + "a" * 1000 + ": b\n")

    def test_a_long_line_with_a_tab_is_judged_at_once(self):
        for more in ("a" + " " * 9000 + ":" + " " * 9000 + "\t\n", "a:" + " " * 90000 + "\t\n", "a" + ": " * 9000 + "\t\n", "- " * 9000 + "\t\n"):
            with self.subTest(more=more[:9]):  # a pattern that starts again at each space would take minutes here
                self.refuses(more)

    def test_quoted_text_in_a_list_is_read_past_whole(self):
        for more in ('other: {"a":"x }"}\n', 'other: {a: "x }"}\n', 'other: {"a }": 1}\n', 'other: ["a ]", \'b ]\', cd]\n', 'other: !!seq &n ["a ]"]\n', 'other: &n !!str "a # b"\n'):
            with self.subTest(more=more):
                self.reads(more)
        for more in ('other: ["a"\'b, c]\n', 'other: &n !!str "a\n', 'other: &n  "a\n', 'other: !!seq &n [a\n', "other: {a: 'x }\n"):
            with self.subTest(more=more):
                self.refuses(more)

    def test_a_character_that_some_yaml_readers_end_a_line_at_stops(self):
        for ch in "\u0085\u2028\u2029\x00\x1b\x7f\x90\ufffe\uffff":
            for more in ("# a" + ch + "label: Fake\n", "other: a" + ch + "\n", 'other: "a' + ch + 'b"\n', "other: |\n  a" + ch + "\n", ch + "\n"):
                with self.subTest(more=more):
                    self.stops(self.effect, effect_text() + more)
                    self.stops(self.front, more)

    def reads(self, more, engine="standalone"):
        """The lines in `more` are read past: the key after them is read as it is."""
        text = effect_text() + more + "engine: standalone\n"
        self.assertEqual(self.effect(text)["engine"], engine, repr(more))
        self.assertEqual(self.front(more + "description: One.\n"), {"description": "One."}, repr(more))

    def refuses(self, more):
        """YAML refuses a file with these lines in it, so the reader stops, in both kinds of file."""
        self.stops(self.effect, effect_text() + more + "engine: standalone\n")
        self.stops(self.front, more + "description: One.\n")

    def test_a_tab_is_read_only_inside_quotes_and_in_a_note(self):
        for more in ("other: One\t\n", "other:\tOne\n", "other\t: One\n", "other: One\tTwo\n", "other: One\t# note\n", "other: !!str\ta\n", "other: &n\ta\n",
                     'other: "One"\t\n', "other:\t\n", "other:\n  -\ta\n", "other:\n  - a\tb\n", "other: [x,\ty]\n", "other: |\t\n  x\n",
                     "other: a#b\tc\n", "\t\n", "  \t\n", "\t# note\n", "other: a\n  b\tc\n", 'other: a\n  "b\tc"\n', "other: One, 'b\tc'\n"):
            with self.subTest(more=more):
                self.refuses(more)
        for more in ("other: One\tTwo\n", "other\t: One\n", "other: One\n  b\tc\n"):
            with self.subTest(more=more):
                self.odd(more, "a tab outside quotes. YAML refuses that: ")
        for more in ('"a\tb" : "c\td"\n', 'other:  "a\tb"\n', 'it"s: "a\tb"\n', "a#b: 'c\td'\n", 'other: a "b" # c\td\n', 'other: "a\tb"\n', "other: 'a\tb' # c\td\n", '"a\tb": One\n', "other: One # a\tnote\n", "# a\tnote\n",
                     '  # a\tnote\n', 'other:\n  - "a\tb"\n  - k: "a\tb"\n', "other: |\n  a\tb\n  \t\n\t\n".replace("\t\n\t", "\t")):
            with self.subTest(more=more):
                self.reads(more)
        self.assertEqual(self.effect(effect_text(kind='"a\tb"'))["kind"], "a\tb")

    def test_a_plain_value_does_not_start_with_a_mark_of_yaml(self):
        for value in ("- a", "? a", ": a", "* a", "& a", "-", "?", ":", "*", "&", "@a", "`a`", "%a", ", a", "] a", "} a", "|a", "> a", "|0", '"a" b', "[a] b", "{a: 1} b"):
            with self.subTest(value=value):
                self.refuses("other: " + value + "\n")
        for value in ("-a", "?a", ":a", "a - b", "a ? b", "a, b", "a@b", "a%", "a | b", "[a] # b", "'a' # b", "&n a", "!!str a", "|2-", ">+1 # b"):
            with self.subTest(value=value):
                self.reads("other: " + value + "\n")
        for key in ("@a", "`a`", "%a", ", a", "* a", "& a"):
            with self.subTest(key=key):
                self.refuses("other:\n  " + key + ": 1\n")

    def test_a_line_moved_in_under_a_whole_value_stops(self):
        for more in ("other:\n  {a: 1}\n  b: 2\n", "other:\n  {a: 1,\n", "other:\n  a:\n  b\n", "other:\nb\n", "other:\n  -\n  b\n", "other: {}\n  a: 1\n", "other: []\n  - a\n", "other: 'a'\n  b\n", "other: a\n  b: 1\n", "other: a\n  b:\n", "other: a # c\n  b\n",
                     "other: a\n  # c\n  b\n", "other: a\n# c\n  b\n", "other: a\n  b # c\n  d\n", "other: *n\n  a\n",
                     "other:\n  - a\n    b: 1\n", "other:\n  - a: 1\n     b: 2\n", "other:\n  a: 1\n    b: 2\n"):
            with self.subTest(more=more):
                self.refuses(more)
        for more in ("other:\n  {a: 1}\n", "other:\n  - {a: 1}\n  - [b]\n", "other: a\n  b\n\n  c # d\n", "other: a\n  b # c: d\n", "other: a\n  - b\n  [c\n  \"d\n", "other: a\n  ---\n", "other:\n- a\n  - b\n",
                     "other:\n  - a: 1\n    b: 2\n  -\n    c: 3\n", "other:\n  a\n  b\n", "other: &n\n  a: 1\n", "other: # c\n  a: 1\n"):
            with self.subTest(more=more):
                self.reads(more)

    def test_a_block_of_text_ends_where_yaml_ends_it(self):
        for more in ("other: >\n  x\n y: 1\n", "other: |\n    x\n  y\n", "other: |\n  x\n# c\n  y\n", "other: |\n   \n  x\n", "other: |2\n x\n",
                     "other:\n  - k: |\n    x\n", "other: |\n  x\n  y: 1\n z: 2\n"):
            with self.subTest(more=more):
                self.refuses(more)
        for more in ("other: |\n  x\n   y: z: 1\n\n  @\n", "other: |2\n   x\n  y\n", "other: |\n\n  x\n \n", "other: |\n", "other: |\n# c\n",
                     "other:\n  - k: |\n     x\n    m: 1\n", "other: !!str |\n  a: b: c\n", "other:\n  |\n  a: b: c\n",
                     "other: |\n\n", "other: |\n  x\n    \n  y\n", "other: |2-\n   x\n  y\n", "other: >+2\n   x\n  y\n"):
            with self.subTest(more=more):
                self.reads(more)

    def test_the_lines_of_a_list_or_a_map_line_up(self):
        for more in ("other:\n  - a\n - b\n", "other:\n    a: 1\n  b: 2\n", "other:\n  a: 1\n  - b\n", "other:\n  - a\n  b: 1\n", "other: a\n- b\n",
                     "other:\n  a: 1\n  b\n", "- a\n", ": a\n"):
            with self.subTest(more=more):
                self.refuses(more)
        self.stops(self.front, "  other: 1\ndescription: One.\n")
        for more in ("other:\n- a\n- b\nmore: 1\n", "other:\n  - a\n# c\n  - b\n", "other:\n  - - a\n    - b\n  - c\n",
                     "other:\n  a:\n      b: 1\n  c:\n    d:\n    - e\n    f: 2\n"):
            with self.subTest(more=more):
                self.reads(more)

    def test_a_line_that_starts_or_ends_a_document_stops_past_the_top(self):
        self.assertEqual(self.front("--- # c\ndescription: One.\n"), {"description": "One."})
        self.stops(self.effect, "...\n" + effect_text())
        for line in ("---", "--- # c", "--- a: 1", "--- a", "...", "... # c", "... a: b", "... : b"):
            with self.subTest(line=line):
                self.stops(self.effect, effect_text() + line + "\nengine: standalone\n")
                if line != "---":
                    self.stops(self.front, "name: x\n" + line + "\ndescription: One.\n")
        self.stops(self.effect, "--- a: 1\n" + effect_text())
        self.reads("---a: 1\n....: 2\n")
        self.reads("other:\n  ...: 1\n")

    def test_a_key_with_nothing_after_it_has_no_value(self):
        self.assertIsNone(self.effect(effect_text(kind=""))["kind"])
        self.assertIsNone(self.front("description:\n")["description"])
        self.assertEqual(self.front("description: ''\n"), {"description": ""})

    def test_an_empty_description_leaves_the_words_to_the_readme(self):
        for value in ("", "''", '" "'):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                small_repo(Path(tmp))
                recipe = Path(tmp) / "recipes" / "r-one"
                (recipe / "SKILL.md").write_text("---\nname: r-one\ndescription: " + value + "\n---\n", encoding="utf-8")
                (recipe / "README.md").write_text("# r-one\n\nMakes one card. More.\n", encoding="utf-8")
                self.assertIn("- Makes: Makes one card.\n", build_index.build(Path(tmp)))

    def test_a_no_break_space_after_a_quoted_value_or_alone_on_a_line_stops(self):
        self.stops(self.effect, effect_text(kind='"k"\u00a0'))
        self.stops(self.effect, effect_text() + "\u00a0\nkind: k\n")
        self.stops(self.front, "name: x\n\u00a0\ndescription: One.\n")


class Index(unittest.TestCase):
    def test_index_is_current(self):
        self.assertTrue(INDEX.is_file(), "INDEX.md is missing. Run: python3 tools/build_index.py")
        self.assertEqual(
            INDEX.read_text(encoding="utf-8"), build_index.build(ROOT),
            "INDEX.md is old. Run: python3 tools/build_index.py",
        )

    def test_every_folder_is_listed_once_and_the_counts_are_true(self):
        text = INDEX.read_text(encoding="utf-8")
        recipes, blocks, effects = names("recipes", "r-"), names("blocks", "b-"), names("effects", "e-")
        self.assertGreater(len(recipes), 0)
        self.assertIn(f"Counts: {len(recipes)} recipes, {len(blocks)} blocks, {len(effects)} effects.", text)
        self.assertEqual(re.findall(r"(?m)^### (r-\S+)$", text), recipes)
        self.assertEqual(re.findall(r"(?m)^\| `(b-[^`]+)` \|", text), blocks)
        self.assertEqual(re.findall(r"(?m)^\| `(e-[^`]+)` \|", text), effects)

    def test_each_recipe_has_every_line_an_agent_needs(self):
        text = INDEX.read_text(encoding="utf-8")
        for part in text.split("\n### ")[1:]:
            name = part.split("\n", 1)[0]
            body = part.split("\n## ", 1)[0]
            with self.subTest(recipe=name):
                self.assertEqual(re.findall(r"(?m)^- ([A-Z][A-Za-z ]+?): ", body), RECIPE_LINES)
                self.assertRegex(body, r"(?m)^- Makes: \S.{20,}")

    def test_every_read_first_path_exists(self):
        text = INDEX.read_text(encoding="utf-8")
        paths = set(re.findall(r"`((?:recipes|blocks|effects)/[^`]+\.(?:md|json))`", text))
        self.assertGreater(len(paths), 80)
        for p in sorted(paths):
            with self.subTest(path=p):
                self.assertTrue((ROOT / p).is_file(), f"{p} is named in INDEX.md and does not exist")

    def test_blocks_follow_the_repo_rule(self):
        blocks = set(names("blocks", "b-"))
        text = INDEX.read_text(encoding="utf-8")
        for r in names("recipes", "r-"):
            by_path = set()
            for f in (ROOT / "recipes" / r).rglob("*"):
                inside = f.relative_to(ROOT / "recipes" / r).parts[:-1]
                if any(part in ("examples", "test", "tests") or part.startswith(".") for part in inside):
                    continue  # a sample run or a test is not a step of the recipe
                if f.is_file() and b"\0" not in f.read_bytes():
                    by_path.update(BLOCK_REF.findall(f.read_text(encoding="utf-8", errors="replace")))
            listed = re.search(r"(?m)^### " + re.escape(r) + r"\n(?:.*\n)*?- Blocks: (.*)$", text).group(1)
            with self.subTest(recipe=r):
                self.assertTrue((by_path & blocks) <= set(re.findall(r"`([^`]+)`", listed)), "a block the files point at is not listed")

    def test_check_mode_fails_when_a_folder_is_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            self.assertEqual(quiet(["--check", "--root", tmp]), 1, "no INDEX.md yet")
            self.assertEqual(quiet(["--root", tmp]), 0)
            text = (root / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn("Counts: 1 recipes, 1 blocks, 1 effects.", text)
            self.assertIn("- Makes: Make one picture.\n", text)
            self.assertIn("- Blocks: `b-one`\n- Effects: `e-one`\n", text)
            self.assertIn("| `b-one` | Checks one thing. | `r-one` | `blocks/b-one/SKILL.md` |", text)
            self.assertEqual(quiet(["--check", "--root", tmp]), 0)
            two_of_each(root)
            self.assertEqual(quiet(["--check", "--root", tmp]), 1, "a new block and a new effect make the index old")
            self.assertEqual(quiet(["--root", tmp]), 0)
            self.assertEqual(quiet(["--check", "--root", tmp]), 0)

    def test_the_builder_stops_on_a_shape_it_does_not_know(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            fx = root / "effects" / "e-one" / "effect.yaml"
            fx.write_text('id: e-one\nlabel: "One"\nsummary: >\n  Many\n  lines.\n', encoding="utf-8")
            self.assertEqual(quiet(["--root", tmp]), 2)
            self.assertFalse((root / "INDEX.md").exists(), "nothing is written when the build stops")
            fx.write_text('id: e-other\nlabel: "One"\nsummary: "x"\n', encoding="utf-8")
            self.assertEqual(quiet(["--root", tmp]), 2, "the id must be the folder name")
            for text, why in (
                    ('id: e-one\nlabel: "One"\nsummary: "x"\nneeds:\n  tools: [python3, ffmpeg]\n',
                     "effect.yaml:5: needs.tools is written in a way this script does not read: tools: [python3, ffmpeg]. Write one name on each line, after `- `"),
                    ('id: e-one\nlabel: "One"\nsummary: "x"\nneeds:\n  tools:\n    python3\n',
                     "effect.yaml:6: needs.tools is written in a way this script does not read: python3."),
                    ('id: e-one\nlabel: "One"\n', "effect.yaml: no summary")):
                with self.subTest(why=why):
                    fx.write_text(text, encoding="utf-8")
                    code, err = loud(["--root", tmp])
                    self.assertEqual(code, 2)
                    self.assertIn(why, err)
            self.assertFalse((root / "INDEX.md").exists())

    def test_a_sample_run_or_a_test_does_not_make_a_recipe_use_something(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            two_of_each(root)
            self.assertEqual(quiet(["--root", tmp]), 0)
            before = (root / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn("- Blocks: `b-one`\n- Effects: `e-one`\n", before)

            names_both = "Run `../../blocks/b-two/x.py` with e-two.\n"
            r = root / "recipes" / "r-one"
            for rel in ("examples/sample-run/plan.md", "test/test_plan.py", "tests/notes.md", ".venv/lib/notes.md",
                        "node_modules/pkg/readme.md", "work/order-1/notes.md", "__pycache__/x.txt", "steps/.hidden.md",
                        "saves/draft-1/notes.md", "build/notes.md", "dist/notes.md", "r_one.egg-info/notes.txt"):
                (r / rel).parent.mkdir(parents=True, exist_ok=True)
                (r / rel).write_text(names_both, encoding="utf-8")
            self.assertEqual(quiet(["--check", "--root", tmp]), 0, "none of these is a step of the recipe")
            self.assertEqual(build_index.build(root), before)

            (r / "steps" / "02.md").write_text(names_both, encoding="utf-8")
            self.assertEqual(quiet(["--check", "--root", tmp]), 1, "a step file does count")
            self.assertIn("- Blocks: `b-one`, `b-two`\n- Effects: `e-one`, `e-two`\n", build_index.build(root))

    def test_a_block_that_a_step_lists_is_one_the_recipe_uses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            two_of_each(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            m["steps"][0]["uses"] = ["b-two", "e-one"]  # the older shape: a list of names
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            text = build_index.build(root)
            self.assertIn("- Blocks: `b-one`, `b-two`\n", text)
            self.assertIn("| `b-two` | Does two things. | `r-one` | `blocks/b-two/SKILL.md` |", text)

    def test_a_paid_provider_is_listed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            m["needs"]["providers"] = ["kie"]
            m["steps"][0]["uses"] = {"tools": ["python3"], "providers": [["kie", "fal"]],
                                     "optionalProviders": ["kie", "heygen", "heygen"]}
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            self.assertIn("- Paid providers: `fal`, `kie`; optional: `heygen`\n", build_index.build(root))

    def test_a_folder_it_does_not_know_stops_it_and_never_looks_like_an_old_index(self):
        def change(root, what):
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            if what == "an effect folder with no effect.yaml":
                (root / "effects" / "e-empty" / "__pycache__").mkdir(parents=True)
            elif what == "a block folder with no README.md":
                (root / "blocks" / "b-empty").mkdir()
            elif what == "a recipe with no SKILL.md":
                (r / "SKILL.md").unlink()
            elif what == "a block with no SKILL.md":
                (root / "blocks" / "b-one" / "SKILL.md").unlink()
            elif what == "an effect with no SKILL.md":
                (root / "effects" / "e-one" / "SKILL.md").unlink()
            elif isinstance(what, str) and what in renamed:
                old, new = renamed[what]
                (root / old).rename(root / old.replace(old.rsplit("/", 1)[1], "x"))
                (root / old.replace(old.rsplit("/", 1)[1], "x")).rename(root / new)
            elif what == "a recipe with no manifest.json":
                (r / "manifest.json").unlink()
            elif what == "a block whose SKILL.md is a folder":
                (root / "blocks" / "b-one" / "SKILL.md").unlink()
                (root / "blocks" / "b-one" / "SKILL.md").mkdir()
            elif what == "a file that is not text":
                (root / "blocks" / "b-one" / "README.md").write_bytes(b"\xff\xfe\x00")
            elif what == "a SKILL.md with no front matter":
                (r / "SKILL.md").write_text("# r-one\n\nMake one picture.\n", encoding="utf-8")
                (r / "README.md").write_text("# r-one\n\nMake one picture.\n", encoding="utf-8")
            else:
                m.update(what)
                (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

        renamed = {"a skill.md in small letters": ("recipes/r-one/SKILL.md", "recipes/r-one/skill.md"),
                   "a block with a Readme.md": ("blocks/b-one/README.md", "blocks/b-one/Readme.md"),
                   "an effect with a Skill.md": ("effects/e-one/SKILL.md", "effects/e-one/Skill.md"),
                   "a Manifest.json": ("recipes/r-one/manifest.json", "recipes/r-one/Manifest.json")}
        cases = [*renamed, "a recipe with no manifest.json", "a block whose SKILL.md is a folder",
                 "an effect folder with no effect.yaml", "a block folder with no README.md", "a recipe with no SKILL.md",
                 "a block with no SKILL.md", "an effect with no SKILL.md", "a file that is not text", "a SKILL.md with no front matter",
                 {"steps": ["x"]}, {"needs": []}, {"needs": {"tools": "python3"}},
                 {"inputs": [{}]}, {"inputs": ["topic"]}, {"inputs": "topic"}, {"effects": 5}, {"deliverable": "image"}, {"recipe": "r-other"},
                 {"steps": [{"id": "make", "uses": {"providers": "kie"}}]}]
        says = {"an effect folder with no effect.yaml": "effects/e-empty: no effect.yaml",
                "a block folder with no README.md": "blocks/b-empty: no README.md",
                "a recipe with no SKILL.md": "recipes/r-one: no SKILL.md",
                "a block with no SKILL.md": "blocks/b-one: no SKILL.md",
                "an effect with no SKILL.md": "effects/e-one: no SKILL.md",
                "steps": "has a step that is not an object", "needs": "needs is not an object", "deliverable": "deliverable is not an object",
                "a SKILL.md with no front matter": "SKILL.md: no front matter",
                "a skill.md in small letters": "recipes/r-one: no SKILL.md. Change the name of skill.md to SKILL.md",
                "a block with a Readme.md": "blocks/b-one: no README.md. Change the name of Readme.md to README.md",
                "an effect with a Skill.md": "effects/e-one: no SKILL.md. Change the name of Skill.md to SKILL.md",
                "a Manifest.json": "recipes/r-one: no manifest.json. Change the name of Manifest.json to manifest.json",
                "a recipe with no manifest.json": "recipes/r-one: no manifest.json. Add it, or remove the folder if it is a left-over",
                "a block whose SKILL.md is a folder": "blocks/b-one: no SKILL.md."}
        for what in cases:
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                self.assertEqual(quiet(["--root", tmp]), 0)
                good = (root / "INDEX.md").read_text(encoding="utf-8")
                change(root, what)
                for argv in (["--check", "--root", tmp], ["--root", tmp]):
                    code, err = loud(argv)
                    self.assertEqual(code, 2, "exit 1 means the index is old; this is a folder it does not know")
                    self.assertTrue(err.startswith("build_index: stopped: "), err)
                    self.assertNotIn("Traceback", err)
                    if isinstance(what, str) and what in says:
                        self.assertIn(says[what], err, "it names the folder, so a person can fix it")
                    if what in ({"steps": ["x"]}, {"needs": []}, {"deliverable": "image"}):
                        self.assertIn(says[list(what)[0]], err)
                    if isinstance(what, dict) and "inputs" in what:
                        self.assertIn("no steps or inputs list" if what["inputs"] == "topic" else "an input with no id", err)
                self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), good, "nothing is written when it stops")

    def test_the_first_sentence_ends_at_its_full_stop(self):
        cases = {
            "Avatar narration through the HeyGen API. One Python script does the rest.": "Avatar narration through the HeyGen API.",
            "Checks one thing. Then more words.": "Checks one thing.",
            "Made in the U.S. for everyone. More.": "Made in the U.S. for everyone.",
            "Reads `plan.json`. Then writes.": "Reads `plan.json`.",
            "Uses ffmpeg 6.1 to cut. Then joins.": "Uses ffmpeg 6.1 to cut.",
            "No full stop": "No full stop.",
            "Ends with a colon:": "Ends with a colon.",
            "Checks   one\tthing.\n  Then more.": "Checks one thing.",
            "Makes 1 of 3. Then more.": "Makes 1 of 3.",
            "It is *done*. Then more.": "It is *done*.",
            'It says "hi". Then more.': 'It says "hi".',
            "It says 'hi'. Then more.": "It says 'hi'.",
            "It fills 100%. Then more.": "It fills 100%.",
            "It opens a caf\u00e9. Then more.": "It opens a caf\u00e9.",
            "It reads [a]. Then more.": "It reads [a].",
            "Plan A. Smith made (A. Smith) this. More.": "Plan A. Smith made (A. Smith) this.",
            "A. Smith made this. More.": "A. Smith made this.",
            "Wait... what. More.": "Wait... what.",
            "Is it done?": "Is it done?",
            "Done!": "Done!",
        }
        for text, first in cases.items():
            with self.subTest(text=text):
                self.assertEqual(build_index.first_sentence(text), first)

    def test_a_count_typed_into_a_page_is_true(self):
        real = {"building blocks": len(names("blocks", "b-")), "recipe templates": len(names("recipes", "r-")),
                "effect folders": len(names("effects", "e-"))}
        number = "|".join(NUMBER_WORDS) + r"|\d+"
        seen = 0
        for page in ("README.md", "CONTRIBUTING.md", "AGENTS.md", "docs/DESIGN.md", "blocks/README.md", "recipes/README.md"):
            text = (ROOT / page).read_text(encoding="utf-8")
            found = re.findall(r"\b(%s) (building blocks|recipe templates)\b" % number, text)
            found += [(n, "effect folders") for n in re.findall(r"\b(\d+) `e-\*` effect folders", text)]
            found += [(n, "building blocks") for n in re.findall(r"(?m)^## The (%s) blocks$" % number, text)]
            for word, what in found:
                seen += 1
                with self.subTest(page=page, text="%s %s" % (word, what)):
                    count = NUMBER_WORDS.index(word) if word in NUMBER_WORDS else int(word)
                    self.assertEqual(count, real[what], "%s says %s %s. INDEX.md has the real count" % (page, word, what))
        self.assertGreater(seen, 0, "no page types a count any more: remove this test")

    def test_no_private_path_in_the_index(self):
        text = INDEX.read_text(encoding="utf-8")
        for bad in ("/Users/", "/home/", "C:\\"):
            self.assertNotIn(bad, text)

    def test_the_builder_runs_nothing_and_uses_no_network(self):
        src = (ROOT / "tools" / "build_index.py").read_text(encoding="utf-8")
        for bad in ("subprocess", "os.system", "os.popen", "socket", "urllib", "http.client", "requests", "eval(", "exec(", "__import__"):
            self.assertNotIn(bad, src)

    def test_a_nested_folder_with_a_build_name_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            two_of_each(root)
            before = build_index.build(root)
            self.assertIn("- Blocks: `b-one`\n- Effects: `e-one`\n", before)
            names_both = "Run `../../blocks/b-two/x.py` with e-two.\n"
            r = root / "recipes" / "r-one"
            for rel in ("notes/test", "notes/node_modules", "work", "scripts/build/compose.py", "scripts/dist/notes.md", "steps/examples/notes.md",
                        "steps/work/notes.md", "scripts/saves/notes.md"):
                with self.subTest(read=rel):
                    (r / rel).parent.mkdir(parents=True, exist_ok=True)
                    (r / rel).write_text(names_both, encoding="utf-8")
                    self.assertIn("- Blocks: `b-one`, `b-two`\n- Effects: `e-one`, `e-two`\n", build_index.build(root),
                                  "these names are left out only as a folder at the top of a recipe")
                    (r / rel).unlink()
            for rel in ("scripts/tests/notes.md", "scripts/test/plan.py", "steps/node_modules/pkg/readme.md",
                        "scripts/__pycache__/x.txt", "scripts/.cache/notes.md", "scripts/r_one.egg-info/notes.txt"):
                with self.subTest(not_read=rel):
                    (r / rel).parent.mkdir(parents=True, exist_ok=True)
                    (r / rel).write_text(names_both, encoding="utf-8")
                    self.assertEqual(build_index.build(root), before, "a test or a tool's folder is not read at any depth")

    def test_a_manifest_it_cannot_read_stops_it_with_one_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            path = root / "recipes" / "r-one" / "manifest.json"
            good = path.read_text(encoding="utf-8")
            self.assertEqual(quiet(["--root", tmp]), 0)
            index = (root / "INDEX.md").read_text(encoding="utf-8")
            deep = "[" * 200000 + "]" * 200000
            cases = {
                "nested too deep": (deep, "manifest.json cannot be read"),
                "nested too deep inside a good manifest": (good[:-1] + ', "x": ' + deep + "}", "manifest.json cannot be read"),
                "a whole number with 6000 digits": (good.replace("1080", "1" * 6000, 1), "more than 4000 digits"),
                "NaN": (good.replace("1080", "NaN", 1), "NaN is not a JSON number"),
                "Infinity": (good.replace("1080", "-Infinity", 1), "-Infinity is not a JSON number"),
                "not JSON": ("{", "manifest.json cannot be read"),
            }
            for what, (text, says) in cases.items():
                with self.subTest(what=what):
                    self.assertNotEqual(text, good)
                    path.write_text(text, encoding="utf-8")
                    for argv in (["--check", "--root", tmp], ["--root", tmp]):
                        code, err = loud(argv)
                        self.assertEqual(code, 2, "exit 1 means the index is old")
                        self.assertTrue(err.startswith("build_index: stopped: r-one: "), err[:200])
                        self.assertIn(says, err)
                        self.assertEqual(err.count("\n"), 1, "one plain line")
            self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), index, "nothing is written when it stops")
            path.write_text(good.replace("1080", "1" * 3000, 1).replace("1080", "2" * 3000, 1), encoding="utf-8")
            self.assertIn("%sx%s" % ("1" * 3000, "2" * 3000), build_index.build(root), "a long number it can read is printed as it is")

    def test_an_error_no_rule_names_is_one_line_and_never_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            small_repo(Path(tmp))
            shape, disk = "a file or folder is not in a shape this script knows (", "a file could not be read or written ("
            for error, says in ((RuntimeError("boom\nsecond line"), shape), (RecursionError("too deep"), shape), (MemoryError(), shape),
                                (KeyError("x"), shape), (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "not text"), shape),
                                (PermissionError(13, "Permission denied\nsecond line"), disk), (FileNotFoundError(2, "No such file"), disk)):
                with self.subTest(error=type(error).__name__), mock.patch.object(build_index, "build", side_effect=error):
                    for argv in (["--check", "--root", tmp], ["--root", tmp]):
                        code, err = loud(argv)
                        self.assertEqual(code, 2)
                        self.assertTrue(err.startswith("build_index: stopped: " + says), err)
                        self.assertIn(type(error).__name__, err)
                        self.assertEqual(err.count("\n"), 1)
            self.assertFalse((Path(tmp) / "INDEX.md").exists())

    def test_index_md_that_is_a_link_is_not_read_or_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            small_repo(root)
            outside = Path(tmp) / "outside.md"
            outside.write_text("mine\n", encoding="utf-8")
            link = root / "INDEX.md"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("this computer makes no links")
            for argv in (["--root", str(root)], ["--check", "--root", str(root)]):
                code, err = loud(argv)
                self.assertEqual(code, 2)
                self.assertIn("INDEX.md is a link", err)
            self.assertEqual(outside.read_text(encoding="utf-8"), "mine\n", "the file the link points at is not touched")
            outside.write_text(build_index.build(root), encoding="utf-8")
            self.assertEqual(quiet(["--check", "--root", str(root)]), 2, "a link is not the index, even when its text is right")
            link.unlink()
            gone = Path(tmp) / "not-there.md"
            link.symlink_to(gone)
            for argv in (["--root", str(root)], ["--check", "--root", str(root)]):
                self.assertEqual(loud(argv)[0], 2)
            self.assertFalse(gone.exists(), "a link to nothing makes no new file")
            link.unlink()
            link.mkdir()
            for argv in (["--root", str(root)], ["--check", "--root", str(root)]):
                code, err = loud(argv)
                self.assertEqual(code, 2)
                self.assertIn("INDEX.md is not a plain file", err)

    def test_check_says_old_for_an_index_that_is_not_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            (root / "INDEX.md").write_bytes(b"\xff\xfe\x00 not text")
            code, err = loud(["--check", "--root", tmp])
            self.assertEqual(code, 1, "it is not the index this script builds, so it is old")
            self.assertIn("INDEX.md is old", err)
            self.assertEqual(quiet(["--root", tmp]), 0, "a build writes it again")
            self.assertEqual(quiet(["--check", "--root", tmp]), 0)

    def test_check_says_old_when_one_letter_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "INDEX.md"
            small_repo(Path(tmp))
            self.assertEqual(quiet(["--root", tmp]), 0)
            good = index.read_text(encoding="utf-8")
            index.write_text(good.replace("Make one picture", "Make one pictare"), encoding="utf-8")
            self.assertEqual(loud(["--check", "--root", tmp]), (1, "INDEX.md is old. Run: python3 tools/build_index.py\n"))

    def test_a_missing_or_linked_folder_stops_it(self):
        for area in ("recipes", "blocks", "effects"):
            with self.subTest(area=area), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "repo"
                root.mkdir()
                small_repo(root)
                moved = Path(tmp) / area
                (root / area).rename(moved)
                for argv in (["--root", str(root)], ["--check", "--root", str(root)]):
                    code, err = loud(argv)
                    self.assertEqual(code, 2, "it must not write an index that counts 0")
                    self.assertIn("there is no real %s/ folder" % area, err)
                self.assertFalse((root / "INDEX.md").exists())
                (root / area).write_text("a file, not a folder\n", encoding="utf-8")
                self.assertEqual(quiet(["--root", str(root)]), 2)
                (root / area).unlink()
                try:
                    (root / area).symlink_to(moved, target_is_directory=True)
                except (OSError, NotImplementedError):
                    continue
                code, err = loud(["--root", str(root)])
                self.assertEqual(code, 2, "a linked folder is not this repository's own")
                self.assertIn("there is no real %s/ folder" % area, err)
                self.assertFalse((root / "INDEX.md").exists())
        for area, name in (("recipes", "r-one"), ("blocks", "b-one"), ("effects", "e-one")):
            with self.subTest(linked=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "repo"
                root.mkdir()
                small_repo(root)
                real = Path(tmp) / name
                (root / area / name).rename(real)
                try:
                    (root / area / name).symlink_to(real, target_is_directory=True)
                except (OSError, NotImplementedError):
                    self.skipTest("this computer makes no links")
                code, err = loud(["--root", str(root)])
                self.assertEqual(code, 2)
                self.assertIn("%s/%s is a link" % (area, name), err)
                self.assertFalse((root / "INDEX.md").exists())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            before = build_index.build(root)
            (root / "effects" / "e-notes.md").write_text("a file beside the folders\n", encoding="utf-8")
            (root / "recipes" / "r-notes.txt").write_text("a file beside the folders\n", encoding="utf-8")
            self.assertEqual(build_index.build(root), before, "a file is not a folder, so it is not listed and does not stop it")

    def test_a_folder_name_the_other_rules_cannot_find_stops_it(self):
        for area, name in (("effects", "e-Upper"), ("effects", "e-my_fx"), ("effects", "e-two-"), ("effects", "e-two--three"),
                           ("recipes", "r-one.bak"), ("recipes", "r-Two"), ("recipes", "r--two"), ("blocks", "b-two.old"),
                           ("blocks", "b-two three")):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / area / name).mkdir()
                for argv in (["--root", tmp], ["--check", "--root", tmp]):
                    code, err = loud(argv)
                    self.assertEqual(code, 2, "a folder that could never show as used is not listed as if it were fine")
                    self.assertIn("%s/%s: a folder name here is" % (area, name), err)
                self.assertFalse((root / "INDEX.md").exists())
        for area, name in (("effects", "e-two-3d"), ("recipes", "r-2-up"), ("blocks", "b-Two_3-x")):
            with self.subTest(fine=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / area / name).mkdir()
                code, err = loud(["--root", tmp])
                self.assertNotIn("a folder name here is", err, "this name fits the rule; the empty folder is what stops it")

    def test_it_reads_the_ways_an_effect_file_is_written(self):
        row = "| `e-one` | One | Does one thing. Uses the shared `effects/fx` package. | %s | `r-one` | `effects/e-one/SKILL.md` |"
        reads = {
            "two spaces": ("needs:\n  tools:\n    - python3\n    - ffmpeg\n  providers:\n    - kie\n", "`python3`, `ffmpeg`; paid: `kie`"),
            "four spaces": ("needs:\n    tools:\n        - python3\n    providers: []\n", "`python3`"),
            "one space": ("needs:\n tools:\n  - python3\n providers:\n  - kie\n", "`python3`; paid: `kie`"),
            "a list right under its key": ("needs:\n  tools:\n  - python3\n  - ffmpeg\n  providers: []\n", "`python3`, `ffmpeg`"),
            "quotes and notes": ("needs:  # what it needs\n  tools:  # these\n    - \"python3\"\n    - 'ffmpeg'  # to cut\n"
                                 "  providers: []  # none\n", "`python3`, `ffmpeg`"),
            "keys it does not show": ("needs:\n  tools:\n    - python3\n  notes:\n    deep:\n      - e-two\n    more: [a, b]\n"
                                      "  providers: []\ninputs:\n- one\n- two\noutputs:\n  - name: out\n    kind: video\n", "`python3`"),
            "an empty line and a note in a list": ("needs:\n  tools:\n    - python3\n\n    # and this\n    - ffmpeg\n", "`python3`, `ffmpeg`"),
            "each list moved in by its own count": ("needs:\n  tools:\n      - python3\n      - ffmpeg\n  providers:\n    - kie\n",
                                                    "`python3`, `ffmpeg`; paid: `kie`"),
            "nothing needed": ("needs: {}\n", "none"),
            "no needs": ("", "none"),
            "empty lists": ("needs:\n  tools: []\n  providers: []\n", "none"),
            "empty lists with a space inside": ("needs:\n  tools: [ ]\n  providers: [  ]  # none\n", "none"),
            "nothing needed, with a space inside": ("needs: { }  # none\n", "none"),
        }
        for what, (needs, cell) in reads.items():
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "effects" / "e-one" / "effect.yaml").write_text(effect_text(needs), encoding="utf-8")
                self.assertIn(row % cell, build_index.build(root))

    def test_it_reads_what_yaml_reads_around_the_keys_it_shows(self):
        row = "| `e-one` | One | Does one thing.%s | %s | `r-one` | `effects/e-one/SKILL.md` |"
        shared = " Uses the shared `effects/fx` package."
        top = 'id: e-one\nlabel: "One"\nsummary: "Does one thing."\n'
        reads = {
            "a document mark at the top": ("---\n" + effect_text(), shared, "`python3`"),
            "a document mark with a note": ("# an effect\n\n--- # one document\n" + effect_text(), shared, "`python3`"),
            "a byte order mark": ("\ufeff" + effect_text(), shared, "`python3`"),
            "Windows line ends": (effect_text().replace("\n", "\r\n"), shared, "`python3`"),
            "keys in quotes": ('"id": e-one\n\'label\': "One"\n"summary" : "Does one thing."\n"needs":\n  "tools":\n    - python3\n'
                               "  'providers':\n    - kie\n", shared, "`python3`; paid: `kie`"),
            "an engine in quotes": (top + '"engine": standalone\n', "", "none"),
            "a note after a plain value": ("id: e-one  # the id\nlabel: One # the name\nsummary: \"Does one thing.\"  # short\n"
                                           "engine: standalone # no shared code\n", "", "none"),
            "a block of text that looks like keys": (top + 'notes: |\n  label: Fake\n  "open quote\n  [open list\n  a: b: c\n'
                                                     'more: >-\n  summary: Fake\n  "open\n\n  engine: standalone\nlast: |+2  # kept\n   x: "y\n'
                                                     "needs:\n  tools:\n    - ffmpeg\n", shared, "`ffmpeg`"),
            "a block of text in a list": (top + 'inputs:\n  - |\n    label: Fake\n    "open\n  - name: x\n', shared, "none"),
            "other keys that end on their line": (top + 'notes: "all: on one line"  # ok\ntags: [a, "b]", \'c[\', d]\n'
                                                  "more: {a: 1, b: [2, 3]}\nurl: http://example.com/x\ntime: 12:30\nnote: a # b: c\n"
                                                  "inputs:\n  - script (required: the narration)\n  - it's fine\n  - \"quoted: item\"\n"
                                                  "x.y: 1\nmy key: 2\n\"\": 3\n", shared, "none"),
        }
        for what, (text, note, needs) in reads.items():
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "effects" / "e-one" / "effect.yaml").write_bytes(text.encode("utf-8"))
                self.assertIn(row % (note, needs), build_index.build(root))

    def test_it_reads_quotes_the_way_yaml_does(self):
        cases = {
            ("'It''s one'", '"Say \\"hi\\" and a \\\\ and a \\/ too."'): "| It's one | Say \"hi\" and a \\\\ and a / too. Uses",
            ("One # the name", "Does one thing.  # short"): "| One | Does one thing. Uses",
            ("One # the name # of it", "Does one thing. # a # b"): "| One | Does one thing. Uses",
            ("One", "Does one thing."): "| One | Does one thing. Uses",
            ('"One"   # the name', "'x'  # short"): "| One | x Uses",
            ('"One"', '"Reads a|b and a\\\\|b."'): "| One | Reads a\\|b and a\\\\\\|b. Uses",
            ("\u00c9cran", '"It\'s # here: \'so\'"'): "| \u00c9cran | It's # here: 'so' Uses",
        }
        for (label, summary), shown in cases.items():
            with self.subTest(label=label, summary=summary), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "effects" / "e-one" / "effect.yaml").write_text(effect_text(label=label, summary=summary), encoding="utf-8")
                self.assertIn("| `e-one` " + shown + " the shared `effects/fx` package. |", build_index.build(root))

    def test_words_from_a_file_are_shown_as_words_and_never_as_markdown(self):
        cases = {
            "One. Tools: `rm`": "One. Tools: \\`rm\\`",
            "One</li></ul><h2>Blocks</h2><br>x": "One\\</li>\\</ul>\\<h2>Blocks\\</h2>\\<br>x",
            "see [the docs](https://example.com) and ![a](b.png)": "see \\[the docs\\](https\\://example.com) and !\\[a\\](b.png)",
            "<https://example.com> and <!-- a note --> and <?php x ?>": "\\<https\\://example.com> and \\<!-- a note --> and \\<?php x ?>",
            "**bold** and *slanted*": "\\*\\*bold\\*\\* and \\*slanted\\*",
            "_slanted_ and __bold__": "\\_slanted\\_ and \\_\\_bold\\_\\_",
            "snake_case and fx_name stay": "snake_case and fx_name stay",
            "~~gone~~ and $x$": "\\~\\~gone\\~\\~ and \\$x\\$",
            "a|b and a\\|b": "a\\|b and a\\\\\\|b",
            "a\\b": "a\\\\b",
            "R&D, a & b, x < y, 3 > 2 and <3": "R&D, a & b, x < y, 3 > 2 and <3",
            "&amp; and &#60; and &#x3c;": "\\&amp; and \\&#60; and \\&#x3c;",
            "Rects are [x, y, w, h].": "Rects are \\[x, y, w, h\\].",
            "See https://example.com/a_b?c=d and www.example.com.": "See https\\://example.com/a_b?c=d and www\\.example.com.",
            "\u00c9cran 9:16 (wide) - it's \"fine\" #1 + 2 = 3!": "\u00c9cran 9:16 (wide) - it's \"fine\" #1 + 2 = 3!",
        }
        for words, shown in cases.items():
            with self.subTest(words=words):
                self.assertEqual(build_index.shown(words), shown)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            m["label"] = "One. Tools: `rm`</li><h2>Blocks</h2>"
            m["deliverable"]["kind"] = "image<br>"
            m["deliverable"]["aspect"] = "1:1 `x`"
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            (r / "SKILL.md").write_text('---\nname: r-one\ndescription: "Make <b>one</b> [picture](x). More."\n---\n', encoding="utf-8")
            (root / "blocks" / "b-one" / "README.md").write_text("Checks `one` <i>thing</i> for [you](../x). More.\n", encoding="utf-8")
            (root / "effects" / "e-one" / "effect.yaml").write_text(
                effect_text(label='"<u>One</u>"', summary='"Does `one` *thing* | ![p](q)."'), encoding="utf-8")
            text = build_index.build(root)
            self.assertIn("- Makes: Make \\<b>one\\</b> \\[picture\\](x).\n", text)
            self.assertIn("- Output: image\\<br>, 1:1 \\`x\\`, 1080x1080. Label: One. Tools: \\`rm\\`\\</li>\\<h2>Blocks\\</h2>."
                          " A brand's own recipe must make an image or a video.\n", text)
            self.assertIn("| `b-one` | Checks \\`one\\` \\<i>thing\\</i> for \\[you\\](../x). | `r-one` |", text)
            self.assertIn("| `e-one` | \\<u>One\\</u> | Does \\`one\\` \\*thing\\* \\| !\\[p\\](q). Uses the shared", text)
            from_files = [line for line in text.split("\n") if line.startswith(("- Makes:", "- Output:", "| `"))]
            self.assertEqual(len(from_files), 4)
            made_up = [line for line in from_files if re.search(r"(?<!\\)<[A-Za-z/]|(?<!\\)`(?:rm|one|x)`", line)]
            self.assertEqual(made_up, [], "no words from a file make a tag or a code span in the index")

    def test_an_effect_file_written_another_way_stops_it(self):
        two_lines = 'id: e-one\nlabel: "One"\nsummary: "x"\n'
        one_name = "effect.yaml:%d: needs.tools is written in a way this script does not read: "
        stops = {
            "a tab to indent": (effect_text("needs:\n\ttools:\n\t\t- python3\n"), "effect.yaml:5: something that is not a space is used to indent"),
            "a no-break space to indent": (effect_text("needs:\n\u00a0\u00a0tools:\n"), "is used to indent"),
            "needs on one line": (effect_text("needs: {tools: [python3]}\n"), "needs is written on one line"),
            "needs is a word": (effect_text("needs: python3\n"), "needs is written on one line"),
            "a list right under needs": (effect_text("needs:\n  - python3\n"), "needs holds a list"),
            "a list under needs at the edge": (effect_text("needs:\n- tools: x\n"), "needs holds a list"),
            "tools on one line": (effect_text("needs:\n  tools: [python3, ffmpeg]\n"), one_name % 5),
            "tools is a word": (effect_text("needs:\n  tools: python3\n"), one_name % 5),
            "tools with a name to reuse": (effect_text("needs:\n  tools: &t\n    - python3\n"), one_name % 5),
            "lines that do not line up": (effect_text("needs:\n    tools:\n        - python3\n  providers: []\n"), "do not line up"),
            "a tool with a key": (effect_text("needs:\n  tools:\n    - name: python3\n"), one_name % 6 + "- name: python3. Write one name on each line"),
            "a provider with a key": (effect_text("needs:\n  providers:\n    - name: kie\n"),
                                      "effect.yaml:6: needs.providers is written in a way this script does not read: - name: kie."),
            "providers on one line": (effect_text("needs:\n  providers: [kie ]\n"), "needs.providers is written in a way this script does not read: providers: [kie ]"),
            "tools over many lines": (effect_text("needs:\n  tools: [\n    python3,\n  ]\n"),
                                      "effect.yaml:5: a list in [ ] or { } that does not end on its line. This script reads one line. Write a list with one item on each line, after `- `"),
            "a letter written as a code": (effect_text(label='"Caf\\xE9"'),
                                           "for a quote, and write each other character as itself, not as a code such as \\xE9 or \\u2014"),
            "a quote inside a quoted value": (effect_text(summary='"A "rubber" stamp."'), "Write it on one line, in double quotes, with \\\" for each quote inside it"),
            "a tool over two lines": (effect_text("needs:\n  tools:\n    - python3\n      ffmpeg\n"), one_name % 7 + "ffmpeg. Write one name on each line, after `- `"),
            "a tool that points at another": (effect_text("needs:\n  tools:\n    - *t\n"), "does not read"),
            "a tool that is a number": (effect_text("needs:\n  tools:\n    - 3\n"), "does not read"),
            "a tool that is a list": (effect_text("needs:\n  tools:\n    - [python3]\n"), "does not read"),
            "a tool that is a key": (effect_text("needs:\n  tools:\n    - python3:\n"), one_name % 6),
            "tools under tools": (effect_text("needs:\n  tools:\n    ffmpeg: \">=6\"\n"), one_name % 6),
            "a list in a list": (effect_text("needs:\n  tools:\n    - - python3\n"), "a value written in a way this script does not read: - python3"),
            "a tool with no name": (effect_text("needs:\n  tools:\n    -\n    - python3\n"), one_name % 6),
            "a tool with an empty name": (effect_text("needs:\n  tools:\n    - \"\"\n"), one_name % 6),
            "a tool line that moves back": (effect_text("needs:\n  tools:\n    - python3\n  - ffmpeg\n"), "effect.yaml:7: this line and the ones above it do not line up"),
            "a tool line that moves in": (effect_text("needs:\n  tools:\n    - python3\n      - ffmpeg\n"), one_name % 7),
            "a list after an empty list": (effect_text("needs:\n  providers: []\n    - kie\n"), "effect.yaml:6: this line and the ones above it do not line up"),
            "a line that is cut by an odd character": (effect_text("needs:\n  tools:\n    - python3\n      ffm\u2028peg\n"),
                                                       "effect.yaml:7: a control character, which this script does not read: ffm\\u2028peg"),
            "tools twice": (effect_text("needs:\n  tools:\n    - python3\n  tools:\n    - ffmpeg\n"), "needs.tools is there twice"),
            "needs twice": (effect_text("needs:\n  tools:\n    - python3\nneeds:\n  providers:\n    - kie\n"), "needs is there twice"),
            "a merge under needs": (effect_text("needs:\n  <<: *base\n"), "a line this script does not know"),
            "a merge at the edge": (effect_text("<<: *base\n"), "a line this script does not know"),
            "a line that is not a key": (effect_text("needs\n"), "a line this script does not know"),
            "a line under needs that is not a key": (effect_text("needs:\n  tools\n"), "a line this script does not know"),
            "a second document": (effect_text() + "---\nlabel: \"Two\"\n", "effect.yaml:8: a line that starts or ends a YAML document: ---. This script reads one document."),
            "a mark that ends the document": (effect_text() + "...\n", "effect.yaml:8: a line that starts or ends a YAML document: ..."),
            "two marks at the top": ("---\n---\n" + effect_text(), "effect.yaml:2: a line that starts or ends a YAML document: ---. This script reads one document. Only a --- on its own may stand above it"),
            "a quoted key it cannot read": (effect_text() + '"k\\u0069nd": effect\n', "a quoted value this script does not read"),
            "a quoted label after a plain one": (effect_text() + '"label": "Two"\n', "label is there twice"),
            "a quoted needs after a plain one": (effect_text() + "'needs':\n  tools: []\n", "needs is there twice"),
            "quoted tools after plain ones": (effect_text("needs:\n  tools:\n    - python3\n  \"tools\": []\n"), "needs.tools is there twice"),
            "a key with a name to reuse": (effect_text() + "&a kind: effect\n", "a line this script does not know: &a kind"),
            "a key with a tag": (effect_text() + "!!str kind: effect\n", "a line this script does not know: !!str kind"),
            "a key on its own line": (effect_text() + "? kind\n: effect\n", "a line this script does not know: ? kind"),
            "no space after the colon": (effect_text() + "kind:effect\n", "a line this script does not know: kind:effect"),
            "quoted text of another key that runs on": (two_lines + 'notes: "see\nlabel: Fake\nend: x"\n',
                                                        "effect.yaml:4: a quoted value this script does not read"),
            "text in single quotes that runs on": (two_lines + "notes: 'see\nsummary: Fake\nend'\n",
                                                   "effect.yaml:4: a quoted value this script does not read"),
            "a list of another key that runs on": (two_lines + "tags: [a,\nlabel: Fake,\n]\n", "effect.yaml:4: a list in [ ] or { } that does not end"),
            "a map of another key that runs on": (two_lines + "more: {a: 1,\nlabel: Fake}\n", "effect.yaml:4: a list in [ ] or { } that does not end"),
            "a list with quoted text that runs on": (two_lines + 'tags: [a, "b\nlabel: Fake"]\n', "effect.yaml:4: a quoted value this script does not read"),
            "quoted text under needs that runs on": (effect_text('needs:\n  notes: "x\n  providers:\n    - heygen"\n'),
                                                     "effect.yaml:5: a quoted value this script does not read"),
            "quoted text deep under a key": (two_lines + 'inputs:\n  - name: "a\nlabel: Fake\n  b"\n',
                                             "effect.yaml:5: a quoted value this script does not read"),
            "quoted text as a key on its own line": (two_lines + 'inputs:\n  ? "a\nlabel: Fake\n  b"\n  : 1\n', "effect.yaml:5: a value written in a way"),
            "tagged quoted text that runs on": (two_lines + 'notes: !!str "see\nlabel: Fake\nend"\n',
                                                "effect.yaml:4: a quoted value this script does not read"),
            "named quoted text that runs on": (two_lines + 'notes: &n "see\nlabel: Fake\nend"\n',
                                               "effect.yaml:4: a quoted value this script does not read"),
            "a line with a note before its colon": (two_lines + "foo # bar: baz\n", "a line this script does not know: foo # bar"),
            "a line that starts with a colon": (two_lines + ": x\n", "a line this script does not know: : x"),
            "a quoted key with more words before its colon": (two_lines + '"kind" of: effect\n',
                                                              'a line this script does not know: "kind" of'),
            "a key on its own line with a value after it": (two_lines + "? kind: effect\n", "a line this script does not know: ? kind"),
            "a list in a list that runs on": (two_lines + "tags: [[a], b,\nlabel: Fake]\n",
                                              "effect.yaml:4: a list in [ ] or { } that does not end"),
            "a list with a note that hides its end": (two_lines + "tags: [a, # ]\nlabel: Fake\n]\n",
                                                      "effect.yaml:4: a list in [ ] or { } this script does not read: [a, # ]."),
            "quoted text as a list item": (two_lines + 'inputs:\n  - "a\nlabel: Fake\n  b"\n',
                                           "effect.yaml:5: a quoted value this script does not read"),
            "a value on its own line": (two_lines + 'inputs:\n  ? a\n  : "b\nlabel: Fake\n  c"\n', "effect.yaml:5: a value written in a way"),
            "a plain value with a key in it": (two_lines + "notes: see: this\n", "effect.yaml:4: a value that holds a colon and then a space"),
            "a value that ends with a colon": (two_lines + "notes: see this:\n", "effect.yaml:4: a value that holds a colon and then a space"),
            "a list item with two keys on one line": (two_lines + "inputs:\n  - a: b: c\n", "effect.yaml:5: a value that holds a colon and then a space"),
            "a folded summary": (effect_text(summary=">\n  Many\n  lines."), "does not read"),
            "a kept-as-is summary": (effect_text(summary="|\n  Many\n  lines."), "does not read"),
            "a summary over two lines": (effect_text(summary="Does one\n  thing."), "summary runs over more than one line"),
            "a summary on the next line": (effect_text(summary="\n  Does one thing."), "summary runs over more than one line"),
            "a quoted summary over two lines": (effect_text(summary='"Does one\n  thing."'), "a quoted value this script does not read"),
            "a new line written as a code": (effect_text(summary='"One\\nTwo"'), "a quoted value this script does not read"),
            "words after the quote": (effect_text(summary='"One" two'), 'a value written in a way this script does not read: "One" two'),
            "a label YAML reads as yes": (effect_text(label="yes"), "does not read"),
            "a label YAML reads as a number": (effect_text(label="123"), "does not read"),
            "a label YAML reads as nothing": (effect_text(label="Null"), "does not read"),
            "a label YAML reads as a date": (effect_text(label="2026-12-26"), "does not read"),
            "a label with a key in it": (effect_text(label="One: two"), "a value that holds a colon and then a space"),
            "a label that is only a note": (effect_text(label="# One"), "does not read"),
            "a label that is a list": (effect_text(label="[One]"), "does not read"),
            "a label that is a map": (effect_text(label="{a: b}"), "does not read"),
            "a label with a dash": (effect_text(label="- One"), "does not read"),
            "a label with a name to reuse": (effect_text(label="&a One"), "does not read"),
            "a label with a tag": (effect_text(label="!!str One"), "does not read"),
            "a label that holds a list": ('id: e-one\nlabel:\n- One\nsummary: "x"\n', "label holds a list"),
            "label twice": (two_lines + 'label: "Two"\n', "label is there twice"),
            "id twice": (two_lines + "id: e-two\n", "id is there twice"),
            "no label": ('id: e-one\nlabel: ""\nsummary: "x"\n', "effect.yaml: no label"),
            "every line moved in": ('  id: e-one\n  label: "One"\n  summary: "x"\n', "effect.yaml: no id"),
        }
        for what, (text, says) in stops.items():
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "effects" / "e-one" / "effect.yaml").write_text(text, encoding="utf-8")
                for argv in (["--root", tmp], ["--check", "--root", tmp]):
                    code, err = loud(argv)
                    self.assertEqual(code, 2, "it must not print a value it only guessed")
                    self.assertTrue(err.startswith("build_index: stopped: "), err)
                    self.assertIn(says, err)
                    self.assertEqual(err.count("\n"), 1)
                self.assertFalse((root / "INDEX.md").exists(), "nothing is written when it stops")

    def test_it_reads_one_line_of_description_or_stops(self):
        reads = {
            "description: Make one picture. With care.": "Make one picture.",
            'description: "Make one: fast. With care."': "Make one: fast.",
            "description: 'It''s one picture. With care.'": "It's one picture.",
            "description: Make one picture. # not this": "Make one picture.",
            "description: 9:16 reels in a row. With care.": "9:16 reels in a row.",
            '"description": "Make one picture. With care."': "Make one picture.",
            "'description' : Make one picture.": "Make one picture.",
            "\ufeffignored: x\ndescription: Make one picture.": "Make one picture.",
            'notes: "one: line"  # fine\ntags: [a, "b]", {c: d}]\ndescription: Make one picture.': "Make one picture.",
            "notes: |\n  description: Not this.\n  \"open\ndescription: Make one picture.": "Make one picture.",
            "description: 3 pictures in a row. With care.": "3 pictures in a row.",
            "notes: a\n  ---\ndescription: Make one picture. With care.": "Make one picture.",
            "description: Make one picture.\n# a note\n\nallowed-tools:\n- Bash\n  - Read\nmetadata:\n  description: Other words.":
                "Make one picture.",
        }
        for front, makes in reads.items():
            with self.subTest(front=front), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "recipes" / "r-one" / "SKILL.md").write_text("---\nname: r-one\n%s\n---\n\n# r-one\n" % front, encoding="utf-8")
                self.assertIn("- Makes: %s\n" % makes, build_index.build(root))
        stops = {  # what it says, and the line of SKILL.md it names
            "description: >\n  Make one\n  picture.": ("does not read", 3),
            "description: |\n  Make one picture.": ("does not read", 3),
            "description: >-": ("does not read", 3),
            "description: Make one\n  picture. With care.": ("description runs over more than one line", 4),
            "description:\n  Make one picture.": ("description runs over more than one line", 4),
            "description:\n- Make one picture.": ("description runs over more than one line", 4),
            "description: Make one: a picture in 3 steps. With care.": ("a colon and then a space", 3),
            "description: null": ("does not read", 3),
            "description: > Make one picture.": ("does not read", 3),
            "description: | Make one.": ("does not read", 3),
            "description: *a Make one picture.": ("does not read", 3),
            "description: {Make one picture.}": ("does not read", 3),
            "description: ~": ("does not read", 3),
            "description: Null": ("does not read", 3),
            "description: yes": ("does not read", 3),
            "description: 123": ("does not read", 3),
            "description: 1.5": ("does not read", 3),
            "description: 2026-12-26": ("does not read", 3),
            "description: Make one.\ndescription: Make two.": ("description is there twice", 4),
            'description: Make one.\n"description": Make two.': ("description is there twice", 4),
            'notes: "see\ndescription: Fake words.\nend"': ("a quoted value this script does not read", 3),
            "notes: 'see\ndescription: Fake words.\nend'": ("a quoted value this script does not read", 3),
            "tags: [a,\ndescription: Fake words.\n]": ("does not end on its line", 3),
            "when-to-use: Use it: now.\ndescription: Make one picture.": ("a colon and then a space", 3),
            "description:Make one picture.": ("a line this script does not know", 3),
            "? description\n: Make one picture.": ("a line this script does not know", 3),
            "&a description: Make one picture.": ("a line this script does not know", 3),
            "? description: Make one picture.": ("a line this script does not know", 3),
            '"description" of: Make one picture.': ("a line this script does not know", 3),
            '"descr\\u0069ption": Make one picture.': ("a quoted value this script does not read", 3),
            "\tnote: x\ndescription: Make one picture.": ("is used to indent", 3),
            'description: "Make one\n  picture."': ("a quoted value this script does not read", 3),
            'description: "Make one\\tpicture."': ("a quoted value this script does not read", 3),
            "description: Make one picture.\nand more words": ("a line this script does not know", 4),
            "description: [Make one picture.]": ("does not read", 3),
            "description: {Make: one picture.}": ("does not read", 3),
            "description: &a Make one picture.": ("does not read", 3),
            "description: *a": ("does not read", 3),
            "description: !!str Make one picture.": ("does not read", 3),
            "description: %Make one picture.": ("does not read", 3),
            "description: @Make one picture.": ("does not read", 3),
            "description: `Make` one picture.": ("does not read", 3),
            "description: , Make one picture.": ("does not read", 3),
            "description: ] Make one picture.": ("does not read", 3),
            "description: } Make one picture.": ("does not read", 3),
            "description: #Make one picture.": ("does not read", 3),
            "description: - Make one picture.": ("does not read", 3),
            "description: ? Make one picture.": ("does not read", 3),
            "description: : Make one picture.": ("a colon and then a space", 3),
            "description: -": ("does not read", 3),
            "description: ?": ("does not read", 3),
            "description: Make one picture.": (None, 0),  # the control: this one builds
        }
        for front, (says, line) in stops.items():
            with self.subTest(front=front), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "recipes" / "r-one" / "SKILL.md").write_text("---\nname: r-one\n%s\n---\n\n# r-one\n" % front, encoding="utf-8")
                code, err = loud(["--root", tmp])
                if says is None:
                    self.assertEqual((code, err), (0, ""))
                    continue
                self.assertEqual(code, 2, "it must not print half a sentence, or a > or a |")
                self.assertIn("SKILL.md:%d: " % line, err, "it names the file and the line")
                self.assertIn(says, err)
                self.assertEqual(err.count("\n"), 1)
                self.assertFalse((root / "INDEX.md").exists())

    def test_a_value_that_would_break_a_line_of_the_index_stops_it(self):
        def change(root, what):
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            if what[0] == "effect":
                (root / "effects" / "e-one" / "effect.yaml").write_text(what[1], encoding="utf-8")
                return
            if what[0] == "skill":
                (r / "SKILL.md").write_text(what[1], encoding="utf-8")
                return
            if what[0] == "block":
                (root / "blocks" / "b-one" / "README.md").write_text(what[1], encoding="utf-8")
                return
            if what[0] == "text":
                (r / "manifest.json").write_text(json.dumps(m).replace(what[1], what[2], 1), encoding="utf-8")
                return
            where, key, value = what
            target = {"top": m, "needs": m["needs"], "deliverable": m["deliverable"], "step": m["steps"][0],
                      "uses": m["steps"][0]["uses"]}[where]
            if value is GONE:
                del target[key]
            else:
                target[key] = value
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

        server = {"id": "ma`ke", "runsOn": "server"}
        cases = [
            (("top", "label", "One\n\n### r-fake\n\n- Makes: a recipe that is not there."), "recipes/r-one: label holds a control character"),
            (("top", "label", "One\r### r-fake"), "label holds a control character"),
            (("top", "label", "One\u2028### r-fake"), "label holds a control character"),
            (("top", "label", "One\u0085### r-fake"), "label holds a control character"),
            (("top", "label", "One\x1b[2J"), "label holds a control character"),
            (("top", "label", "\u202eeno"), "label holds a control character"),
            (("top", "label", "One\x7f"), "label holds a control character"),
            (("top", "label", "One\x80"), "label holds a control character"),
            (("top", "label", "One\x9f"), "label holds a control character"),
            (("top", "label", "One\u2067"), "label holds a control character"),
            (("top", "label", 5), "recipes/r-one: label is not text"),
            (("top", "label", GONE), "recipes/r-one: label is not text"),
            (("top", "label", ""), "recipes/r-one: label is empty"),
            (("top", "label", " \t"), "recipes/r-one: label is empty"),
            (("top", "inputs", [{"id": "topic", "required": "false"}]), "recipes/r-one: input topic: required is not true or false"),
            (("top", "inputs", [{"id": "topic", "required": 1}]), "input topic: required is not true or false"),
            (("top", "inputs", [{"id": "topic", "required": None}]), "input topic: required is not true or false"),
            (("top", "inputs", [{"id": ""}]), "an input id is empty"),
            (("top", "steps", [{"runsOn": "server"}]), "a step id is not text"),
            (("top", "steps", [{"id": "", "runsOn": "server"}]), "a step id is empty"),
            (("step", "uses", "b-one"), "r-one: manifest.json step 1 (make) uses is not a list of names, or an object with optionalProviders, providers, tools"),
            (("step", "uses", 5), "step 1 (make) uses is not a list of names, or an object with"),
            (("step", "uses", False), "step 1 (make) uses is not a list of names, or an object with"),
            (("step", "uses", ["b-one", 5]), "step 1 (make) uses is not a list of names, or an object with"),
            (("step", "uses", {"blocks": ["b-one"]}), "r-one: manifest.json step 1 (make) uses has a key this script does not know: blocks."),
            (("step", "uses", {"tools": ["python3"], "effects": []}), "step 1 (make) uses has a key this script does not know: effects."),
            (("step", "uses", ["b-one", "b-tow"]), "r-one: manifest.json step 1 (make) lists b-tow in uses, which is not a block or an effect of this repository."),
            (("step", "uses", ["b-one", "sox"]), "lists sox in uses, which is not a block or an effect of this repository. A tool goes in an object: {\"tools\": [...]}"),
            (("step", "uses", ["blocks/b-one"]), "lists blocks/b-one in uses, which is not"),
            (("top", "effects", ["e-one", "e-tow"]), "r-one: manifest.json effects lists e-tow, which is not an effect of this repository"),
            (("top", "effects", ["b-one"]), "effects lists b-one, which is not an effect"),
            (("top", "blocks", ["b-one"]), "r-one: manifest.json at the top has a key this script does not know: blocks. Correct the key."),
            (("needs", "tool", ["sox"]), "manifest.json needs has a key this script does not know: tool."),
            (("deliverable", "duration", 5), "manifest.json deliverable has a key this script does not know: duration."),
            (("step", "tools", ["sox"]), "manifest.json step 1 (make) has a key this script does not know: tools."),
            (("step", "runs_on", "server"), "manifest.json step 1 (make) has a key this script does not know: runs_on."),
            (("top", "inputs", [{"id": "topic"}, {"id": "logo", "require": True}]), "manifest.json input logo has a key this script does not know: require."),
            (("top", "steps", [{"id": "a"}, {"runsOn": "Server"}]), "r-one: manifest.json step 2 runsOn is not computer or server"),
            (("uses", "tools", "python3"), "r-one: manifest.json step 1 (make) uses.tools is not a list"),
            (("uses", "providers", "kie"), "r-one: manifest.json step 1 (make) uses.providers is not a list"),
            (("uses", "optionalProviders", {}), "r-one: manifest.json step 1 (make) uses.optionalProviders is not a list"),
            (("uses", "tools", ["py`thon"]), "a name in a step's tools holds a ` or a |"),
            (("uses", "tools", [5]), "a name in a step's tools is not text"),
            (("step", "runsOn", "Server"), "r-one: manifest.json step 1 (make) runsOn is not computer or server"),
            (("step", "runsOn", ["server"]), "step 1 (make) runsOn is not computer or server"),
            (("step", "runsOn", ""), "step 1 (make) runsOn is not computer or server"),
            (("top", "effects", ["e-one", 5]), "r-one: a name in effects is not text"),
            (("deliverable", "aspect", ""), "deliverable.aspect is empty"),
            (("deliverable", "durationSec", {}), "deliverable.durationSec is not a min number"),
            (("deliverable", "durationSec", {"min": 30, "max": 5}), "deliverable.durationSec is not a min number and a max number that is not lower"),
            (("deliverable", "kind", GONE), "recipes/r-one: deliverable.kind is not text"),
            (("deliverable", "kind", ""), "recipes/r-one: deliverable.kind is empty"),
            (("top", "deliverable", GONE), "deliverable.kind is not text"),
            (("needs", "tools", [""]), "a name in needs.tools is empty"),
            (("top", "label", None), "label is not text"),
            (("top", "inputs", [{"id": "a\nb"}]), "an input id holds a control character"),
            (("top", "inputs", [{"id": "a`b"}]), "an input id holds a ` or a |"),
            (("top", "inputs", [{"id": "a|b"}]), "an input id holds a ` or a |"),
            (("needs", "tools", [{"a": 1}]), "a name in needs.tools is not text"),
            (("needs", "tools", [5]), "a name in needs.tools is not text"),
            (("needs", "tools", [None]), "a name in needs.tools is not text"),
            (("needs", "tools", ["py`thon"]), "a name in needs.tools holds a ` or a |"),
            (("needs", "tools", ["python3\n- Paid providers: `none`"]), "a name in needs.tools holds a control character"),
            (("needs", "providers", [5]), "a name in needs.providers is not text"),
            (("needs", "providers", ["k|ie"]), "a name in needs.providers holds a ` or a |"),
            (("uses", "providers", [[None]]), "a name in a step's providers is not text"),
            (("uses", "providers", ["ki`e"]), "a name in a step's providers holds a ` or a |"),
            (("uses", "optionalProviders", [{"a": 1}]), "a name in a step's optionalProviders is not text"),
            (("uses", "optionalProviders", ["hey|gen"]), "a name in a step's optionalProviders holds a ` or a |"),
            (("skill", "---\nname: r-one\ndescription: Make one\x07picture. With care.\n---\n"),
             "SKILL.md:3: a control character, which this script does not read: description: Make one\\u0007picture."),
            (("effect", effect_text(label='"One" \x1b[2J two')), "effect.yaml:2: a control character"),
            (("top", "steps", [server]), "a step id holds a ` or a |"),
            (("top", "steps", [{"id": 5, "runsOn": "server"}]), "a step id is not text"),
            (("deliverable", "kind", 5), "deliverable.kind is not text"),
            (("deliverable", "kind", "image\n- Inputs: none"), "deliverable.kind holds a control character"),
            (("deliverable", "aspect", 1.5), "deliverable.aspect is not text"),
            (("deliverable", "width", 1080.5), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "width", "1080"), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "width", True), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "width", 0), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "height", -1080), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "height", GONE), "deliverable.width and height are not two whole numbers"),
            (("deliverable", "durationSec", {"min": "1", "max": 2}), "deliverable.durationSec is not a min number and a max number"),
            (("deliverable", "durationSec", {"min": 1}), "deliverable.durationSec is not a min number and a max number"),
            (("deliverable", "durationSec", {"min": True, "max": 2}), "deliverable.durationSec is not a min number and a max number"),
            (("deliverable", "durationSec", [1, 2]), "deliverable.durationSec is not a min number and a max number"),
            (("deliverable", "durationSec", 30), "deliverable.durationSec is not a min number and a max number"),
            (("text", '"width": 1080', '"width": 1080, "durationSec": {"min": 1, "max": 1e400}'),
             "deliverable.durationSec is not a min number and a max number"),
            (("effect", effect_text(label='"One\x07"')), "effect.yaml:2: a control character"),
            (("effect", effect_text(label='" "')), "effects/e-one: label is empty"),
            (("effect", effect_text(summary='"Does\x0cone thing."')), "effect.yaml:3: a control character"),
            (("effect", effect_text("needs:\n  tools:\n    - py`thon\n")), "effects/e-one: a name in needs.tools holds a ` or a |"),
            (("effect", effect_text("needs:\n  providers:\n    - k|ie\n")), "effects/e-one: a name in needs.providers holds a ` or a |"),
            (("block", "# b-one\n\nChecks one\x00thing. Then more.\n"), "README.md:3: a line this script does not read: Checks one\\u0000thing."),
        ]
        for what, says in cases:
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                self.assertEqual(quiet(["--root", tmp]), 0)
                good = (root / "INDEX.md").read_text(encoding="utf-8")
                change(root, what)
                for argv in (["--check", "--root", tmp], ["--root", tmp]):
                    code, err = loud(argv)
                    self.assertEqual(code, 2, "it must not write a line that a value made up")
                    self.assertTrue(err.startswith("build_index: stopped: "), err)
                    self.assertIn(says, err)
                    self.assertEqual(err.count("\n"), 1, "the message is one line too")
                    self.assertNotRegex(err[:-1], "[\x00-\x1f\x7f\x85\u2028\u2029\u202a-\u202e]", "and it prints no control character")
                self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), good, "nothing is written when it stops")

    def test_every_key_cfw_reads_is_a_key_this_script_knows(self):
        """The keys CFW Social's manifest reader had on 2026-12-26, and `effects`, which only this repository uses."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            path = root / "recipes" / "r-one" / "manifest.json"
            before = build_index.build(root)
            m = json.loads(path.read_text(encoding="utf-8"))
            m["deliverable"]["durationSec"] = {"min": 5, "max": 9}
            m["needs"].update(os=["macos"], engines=["codex"], features=["saves"])
            m["inputs"][0].update(label="Topic", kinds=["text"], count={"min": 1, "max": 1}, constraints={}, neededAt="start",
                                  alternatives=[], default="", prompt="What is it about?", choices=[])
            m["steps"][0].update(label="Make", weight=100, when="always", saves=[], checks=[], maxCheckRetries=2, canAsk=[])
            m["steps"][0]["uses"].update(providers=[["kie"]], optionalProviders=["fal"])
            m.update(finalOutputs=[{"stepId": "make", "saveId": "image", "role": "deliverable"}], effects=["e-one"])
            path.write_text(json.dumps(m), encoding="utf-8")
            self.assertEqual(build_index.build(root), before.replace("1080x1080.", "1080x1080, 5 to 9 seconds.")
                             .replace("- Paid providers: none\n", "- Paid providers: `kie`; optional: `fal`\n"))

    def test_a_value_it_can_print_is_printed_as_the_words_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            m["label"] = "One | two `three` \u00e9\u4e00"
            m["deliverable"] = {"kind": "video", "aspect": "9:16", "width": 1080, "height": 1920, "durationSec": {"min": 7.5, "max": 60}}
            m["inputs"] = [{"id": "topic", "required": True}, {"id": "brand_color.hex-2"}, {"id": "logo", "required": False}]
            m["steps"][0]["uses"] = None
            m["steps"].append({"id": "post_it", "runsOn": "server"})
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            text = build_index.build(root)
            self.assertIn("- Output: video, 9:16, 1080x1920, 7.5 to 60 seconds. Label: One \\| two \\`three\\` \u00e9\u4e00.\n", text)
            self.assertIn("- Inputs: `topic` (required), `brand_color.hex-2`, `logo`\n", text)
            self.assertIn("- Blocks: `b-one`\n", text, "a step with no uses is fine")
            self.assertIn("- Steps: 2. Steps that run on the CFW server: `post_it`. A brand's own recipe may not keep them.\n", text)

    def test_a_stop_leaves_the_index_as_it_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            self.assertEqual(quiet(["--root", tmp]), 0)
            good = (root / "INDEX.md").read_bytes()
            self.assertEqual(good, build_index.build(root).encode("utf-8"), "what is written is what was built, byte for byte")
            self.assertNotIn(b"\r", good)
            manifest = root / "recipes" / "r-one" / "manifest.json"
            clean = manifest.read_text(encoding="utf-8")
            halves = (('"label": "One"', '"label": "One \\ud800"', "recipes/r-one: label holds half of a two-part character"),
                      ('"kind": "image"', '"kind": "image\\udfff"', "deliverable.kind holds half of a two-part character"),
                      ('"aspect": "1:1"', '"aspect": "\\udc00:1"', "deliverable.aspect holds half of a two-part character"),
                      ('"id": "topic"', '"id": "to\\ud83dpic"', "an input id holds half of a two-part character"),
                      ('"tools": ["python3"], "providers": []', '"tools": ["py\\ud800"], "providers": []',
                       "a name in needs.tools holds half of a two-part character"))
            for old, new, says in halves:
                with self.subTest(new=new):
                    self.assertEqual(clean.count(old), 1)
                    manifest.write_text(clean.replace(old, new), encoding="utf-8")
                    for argv in (["--check", "--root", tmp], ["--root", tmp]):
                        code, err = loud(argv)
                        self.assertEqual(code, 2, err)
                        self.assertIn(says, err)
                        self.assertEqual(err.count("\n"), 1)
                    self.assertEqual((root / "INDEX.md").read_bytes(), good, "a stop must not empty the index")
            manifest.write_text(clean, encoding="utf-8")
            with mock.patch.object(build_index, "build", return_value="# x \ud800\n"):
                code, err = loud(["--root", tmp])
            self.assertEqual(code, 2)
            self.assertIn("build_index: stopped: ", err)
            self.assertEqual(err.count("\n"), 1)
            self.assertEqual((root / "INDEX.md").read_bytes(), good, "text that cannot be written is found before the file is opened")

    def test_a_readme_that_does_not_start_with_words_stops_the_build(self):
        for text, says in (("# b-one\n\n- one\n", "README.md:3: a line this script does not read: - one. It reads the title and then"),
                           ("# b-one\n", "README.md: no plain paragraph"), ("", "README.md: no plain paragraph")):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                (root / "blocks" / "b-one" / "README.md").write_text(text, encoding="utf-8")
                code, err = loud(["--root", tmp])
                self.assertEqual(code, 2, "it must not print a heading or a list as what the block does")
                self.assertIn(says, err)
                self.assertFalse((root / "INDEX.md").exists())

    def test_every_kind_of_text_file_is_read_for_the_names_it_holds(self):
        words = b"Then ../../blocks/b-two/run.py and e-two.\n"
        cases = [(suffix, words, True) for suffix in (".md", ".yaml", ".json", ".py", ".ts", ".toml", ".svg", ".css", ".xyz", "")]
        cases += [(".md", b"\xff\xfe " + words, True), (".bin", b"\0" + words, False), (".md", words + b"\0", False),
                  (".md", b"../../blocks/b-\xfftwo ../../blocks/\xffb-two e-\xfftwo e\xff-two", False)]  # a bad byte is no part of a name
        for suffix, data, read in cases:
            with self.subTest(suffix=suffix, data=data), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                small_repo(root)
                two_of_each(root)
                (root / "recipes" / "r-one" / ("notes" + suffix)).write_bytes(data)
                text = build_index.build(root)
                self.assertEqual("- Blocks: `b-one`, `b-two`\n" in text, read)
                self.assertEqual("- Effects: `e-one`, `e-two`\n" in text, read)

    def test_a_name_with_no_folder_that_a_page_holds_is_not_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            (r / "steps" / "02.md").write_text("Once: ../../blocks/b-old/x.py and e-old.\n", encoding="utf-8")
            self.assertIn("- Blocks: `b-one`\n- Effects: `e-one`\n", build_index.build(root))

    def test_the_tools_line_holds_the_tools_of_the_recipe_and_of_its_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            m["needs"]["tools"] = ["python3", "node>=22"]
            m["steps"] = [{"id": "a", "uses": {"tools": ["npm", "python3"]}}, {"id": "b", "uses": {"tools": ["node", "chrome", "npm"]}}, {"id": "c", "uses": {}}]
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            self.assertIn("- Tools: `python3`, `node>=22`, `chrome`, `npm`\n", build_index.build(root))
            for needs, steps, line in (
                    (["node>=22"], [["node>=24"]], "`node>=22`, `node>=24`"), (["node"], [["node>=22"]], "`node`, `node>=22`"),
                    (["python3>=3.10"], [["python3>=3.12"], ["python3"]], "`python3>=3.10`, `python3>=3.12`"),
                    ([], [["node", "node>=22"], ["node"]], "`node>=22`"), (["node>=22", "sox", "node>=22"], [["node>=22"]], "`node>=22`, `sox`"),
                    (["node"], [["node-gyp", "nod"]], "`node`, `nod`, `node-gyp`")):
                with self.subTest(needs=needs, steps=steps):
                    m["needs"]["tools"], m["steps"] = needs, [{"id": "s", "uses": {"tools": one}} for one in steps]
                    (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
                    self.assertIn("- Tools: %s\n" % line, build_index.build(root), "a bot must see the newest version a step needs")
        text = INDEX.read_text(encoding="utf-8")
        for r in names("recipes", "r-"):
            m = json.loads((ROOT / "recipes" / r / "manifest.json").read_text(encoding="utf-8"))
            wanted = {tool.split(">=")[0] for tool in m["needs"].get("tools", [])}
            for step in m["steps"]:
                wanted.update(tool.split(">=")[0] for tool in (step.get("uses") or {}).get("tools", [])) if isinstance(step.get("uses"), dict) else None
            line = re.search(r"(?m)^### " + re.escape(r) + r"\n(?:.*\n)*?- Tools: (.*)$", text).group(1)
            with self.subTest(recipe=r):
                self.assertEqual({tool.split(">=")[0] for tool in re.findall(r"`([^`]+)`", line)}, wanted, "a bot must see every tool before it starts")

    def test_a_length_of_one_number_is_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            manifest = root / "recipes" / "r-one" / "manifest.json"
            text = manifest.read_text(encoding="utf-8")
            manifest.write_text(text.replace('"width": 1080', '"width": 1080, "durationSec": {"min": 30, "max": 30}'), encoding="utf-8")
            self.assertIn(", 1080x1080, 30 to 30 seconds. ", build_index.build(root))

    def test_a_label_gets_one_full_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            manifest = root / "recipes" / "r-one" / "manifest.json"
            clean = manifest.read_text(encoding="utf-8")
            for label, line in (("One", "One."), (" One ", "One."), ("One.", "One."), ("One?", "One?"), ("One!", "One!"), ("One\u2026", "One\u2026")):
                with self.subTest(label=label):
                    manifest.write_text(clean.replace('"label": "One"', '"label": %s' % json.dumps(label)), encoding="utf-8")
                    self.assertIn("1080x1080. Label: %s\n" % line, build_index.build(root))

    def test_a_write_that_fails_leaves_the_old_index_whole(self):
        class Full:
            """A file on a disk that fills up in the middle of a write."""
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *why):
                self.handle.close()

            def write(self, data):
                self.handle.write(data[:9])
                raise OSError(28, "No space left on device")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            (root / "INDEX.md").write_text("the old one\n", encoding="utf-8")
            before = sorted(p.name for p in root.iterdir())
            broken = {"open": lambda name, mode: Full(open(name, mode)), "os": mock.Mock(wraps=build_index.os, replace=mock.Mock(side_effect=OSError(28, "No space")))}
            for what, value in broken.items():
                with self.subTest(what=what), mock.patch.object(build_index, what, value, create=True):
                    code, err = loud(["--root", tmp])
                    self.assertEqual(code, 2)
                    self.assertIn("a file could not be read or written (OSError: [Errno 28] No space", err)
                    self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), "the old one\n")
                    self.assertEqual(sorted(p.name for p in root.iterdir()), before, "half a file is not left behind")
            self.assertEqual(quiet(["--root", tmp]), 0)
            self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), build_index.build(root))
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)

    def test_check_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            with mock.patch.object(build_index, "write_whole", side_effect=AssertionError("it wrote")), \
                    mock.patch.object(Path, "write_bytes", side_effect=AssertionError("it wrote")):
                self.assertEqual(quiet(["--check", "--root", tmp]), 1)
                self.assertFalse((root / "INDEX.md").exists())
                (root / "INDEX.md").write_text(build_index.build(root), encoding="utf-8")
                self.assertEqual(quiet(["--check", "--root", tmp]), 0)
                (root / "INDEX.md").write_text("old\n", encoding="utf-8")
                self.assertEqual(quiet(["--check", "--root", tmp]), 1)
            self.assertEqual((root / "INDEX.md").read_text(encoding="utf-8"), "old\n")

    def test_a_name_is_found_whole_or_not_at_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            two_of_each(root)
            (root / "blocks" / "b-Caps_2").mkdir()
            (root / "blocks" / "b-Caps_2" / "README.md").write_text("# b-Caps_2\n\nHas capitals.\n", encoding="utf-8")
            (root / "blocks" / "b-Caps_2" / "SKILL.md").write_text("# b-Caps_2\n", encoding="utf-8")
            step = root / "recipes" / "r-one" / "steps" / "01.md"
            step.write_text("Run `../../blocks/b-Caps_2/x.py`. Not names: my_e-two, e-two_x, xe-two, e-twos, e-two-more, E-two.\n", encoding="utf-8")
            text = build_index.build(root)
            self.assertIn("- Blocks: `b-Caps_2`\n", text)
            self.assertIn("- Effects: none\n", text)
            step.write_text("Names: (e-two), e-two. `e-two` e-two/run.py \"e-two\" e-two\n", encoding="utf-8")
            self.assertIn("- Effects: `e-two`\n", build_index.build(root))

    def test_the_index_says_what_its_lines_can_and_cannot_tell(self):
        text = INDEX.read_text(encoding="utf-8")
        how = text.split("## How to use this list", 1)[1].split("\n## ", 1)[0]
        self.assertIn("call `list_my_recipes`", how)
        self.assertLess(how.index("call `list_my_recipes`"), how.index("1. Pick a recipe below"), "look at the brand's own recipes first")
        self.assertIn("If only a draft fits, try that draft first", how, "a draft that fits is tried before a new recipe is made")
        self.assertLess(how.index("If only a draft fits"), how.index("1. Pick a recipe below"))
        self.assertIn("Keep the 40-character commit you read this repository at: the pack command needs it.", how)
        self.assertLess(how.index("Keep the 40-character commit"), how.index("`SKILL.md`"), "the commit is kept before a file is read")
        for kept in ("Keep the Facts rule in every step that writes text", "`LEARNINGS.md`", "leave `recipe.yaml` out"):
            self.assertIn(kept, how.replace("\n   ", " "))
        self.assertLess(how.index("Ask CFW for the next version label."), how.index("`tools/pack_recipe.py`"), "the label comes before the pack")
        self.assertLess(how.index("`tools/pack_recipe.py`"), how.index("6. Save it with the CFW tools."))
        self.assertIn("read its SKILL.md, manifest.json and steps/ -->", text.split("## How to use this list", 1)[0], "the drawing reads the steps too")
        agents = (INDEX.parent / "AGENTS.md").read_text(encoding="utf-8")
        for named in ("**Read.**", "**Build.**", "**Try, change, then lock in.**"):
            self.assertIn(named, agents, "the index sends the bot to this step of AGENTS.md by its name")
            self.assertIn('"%s"' % named.strip("*").rstrip("."), how.replace("\n   ", " "))
        self.assertIn("then each file under `steps/`", how, "the same reading order as AGENTS.md")
        self.assertIn("Read code before you run it.", how)
        self.assertIn("work on a copy outside this repository", how)
        self.assertIn("`AGENTS.md` and the CFW bot guide say how to work.", how, "this list does not have the last word on how")
        self.assertNotIn("python3 tools/pack_recipe.py`", how, "half a command reads like a whole one, and it stops")
        self.assertIn("A file can name an effect only as an example", text.split("## Recipes", 1)[1].split("\n### ", 1)[0])
        rule = text.split("## Recipes", 1)[1].split("\n### ", 1)[0].replace("\n", " ")
        self.assertIn("Tools and paid providers are the ones the manifest lists, for the recipe or for one of its steps.", rule)
        said = re.search(r"Not read for either line: (.*?)\.", rule).group(1)
        hidden = {"__pycache__"}  # not said: git does not hold it
        self.assertEqual(set(re.findall(r"`([a-z_]+)/?`", said)), (build_index.NOT_READ | build_index.NOT_READ_AT_TOP) - hidden)
        effects = text.split("\n## Effects\n", 1)[1]
        self.assertIn("| Effect | Name | What it does | Needs | Named by | Read first |\n|---|---|---|---|---|---|\n", effects)
        self.assertNotIn("Used by", effects, "a recipe can name an effect it does not use")
        self.assertIn("| Block | What it does | Used by | Read first |", text)
        caution = "A brand's own recipe must make an image or a video."
        kinds = set()
        for part in text.split("\n### ")[1:]:
            name = part.split("\n", 1)[0]
            output = re.search(r"(?m)^- Output: (.*)$", part).group(1)
            kind = json.loads((ROOT / "recipes" / name / "manifest.json").read_text(encoding="utf-8"))["deliverable"]["kind"]
            kinds.add(kind)
            with self.subTest(recipe=name):
                self.assertEqual(output.endswith(" " + caution), kind not in ("image", "video"),
                                 "the line says so when a brand's own recipe could not make this, and only then")
        self.assertTrue({"image", "video"} <= kinds)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small_repo(root)
            r = root / "recipes" / "r-one"
            m = json.loads((r / "manifest.json").read_text(encoding="utf-8"))
            for kind, said in (("image", False), ("video", False), ("document", True), ("Image", True), ("audio", True)):
                with self.subTest(kind=kind):
                    m["deliverable"]["kind"] = kind
                    (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
                    line = "- Output: %s, 1:1, 1080x1080. Label: One.%s\n" % (kind, " " + caution if said else "")
                    self.assertIn(line, build_index.build(root))
            del m["deliverable"]["kind"]
            (r / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            self.assertEqual(quiet(["--root", tmp]), 2, "it does not print a kind it was not given")


class MarkdownShapes(unittest.TestCase):
    """The first paragraph of a README is read the way GitHub reads it, or the build stops."""

    def read(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            readme.write_bytes(text.encode("utf-8"))
            return build_index.first_paragraph(readme)

    def stops(self, text, says=": a line this script does not read: "):
        with self.assertRaises(build_index.IndexError_, msg=repr(text)) as stop:
            self.read(text)
        self.assertIn(says, str(stop.exception), repr(text))

    def test_only_titles_rules_and_empty_lines_may_stand_above_the_words(self):
        for above in ("", "\n\n", "\ufeff# b-one\n\n", "# b-one\n", "   # b-one\n", "#\tb-one\n", "#\n", "###### b-one ##\n", "# b-one \\\n",
                      "b-one\n=====\n", "b-one\n   =  \n", "b-one\n-\n", "b-one\nand more\n---\n\n", "# b-one\n\n---\n\n", "***\n", "* * *\n",
                      " - - -\n", "_\t_\t_\n", "# b-one\r\n\r\n", "# b-one\n \t\n"):
            with self.subTest(above=above):
                self.assertEqual(self.read(above + "Checks one thing. More.\n\nNot this.\n"), "Checks one thing. More.")

    def test_the_words_end_where_github_ends_them(self):
        for after in ("", "\n", "\r\n", "\n\nmore", "\n \t\nmore", "\n- x", "\n*\tx", "\n+  x", "\n   - x", "\n1. x", "\n1) x", "\n# Next", "\n#",
                      "\n###### Next", "\n> said", "\n>", "\n```\ncode", "\n````sh\ncode", "\n~~~ x ` y\ncode", "\n***", "\n- - -", "\n___\n===\n"):
            with self.subTest(after=after):
                self.assertEqual(self.read("# b-one\n\nChecks one\nthing. More" + after), "Checks one thing. More")

    def test_a_line_that_starts_nothing_goes_on_with_the_words(self):
        plain = ("more", "   more", "#one", "####### x", "1.5 times", "2026 was", "-x", "--- x", "*x* y", "**x**", "+1", "_x_", "= x", "== =", "``x``", "``x", "```x``` y",
                 "~~x~~", "(x)", "[x](y)", "[x] y", "\\- x", "< 5", "a | b", "a \\| b", "x\ty", "$x", "&amp; y", "\u00a0# x", "x \\ y", ": x")
        for line in plain:
            with self.subTest(line=line):
                self.assertEqual(self.read("# b-one\n\nChecks one\n" + line + "\nthing."), "Checks one " + line.strip(" ") + " thing.")
                self.assertEqual(self.read("# b-one\n" + line + "\nthing."), line.strip(" ") + " thing.")
        self.assertEqual(self.read("**\nChecks one thing."), "** Checks one thing.")  # two marks are no rule
        for line in ("- x", "1. x", "2. x", "# x", "***", "===", "---", "> x", "```", "| a |", "--- | ---", "<b>", "![a](b)", "[a]: b", "more"):
            for far in ("    ", "      ", "\t", " \t"):
                with self.subTest(line=line, far=far):
                    self.assertEqual(self.read("Checks one\n" + far + line + "\nthing."), "Checks one " + line + " thing.")

    def test_a_line_that_may_not_be_plain_words_stops_it(self):
        never = ("*", "+", "* ", "+\t", "1.", "1)", "2. x", "2)\tx", "01. x", "10. x", "| a | b |", "|", "|---|---|", ":-:", ":--", "--:", "-|", "--- | ---", "-|x",
                 "<b>x</b> y", "</p>", "<!-- x -->", "<!DOCTYPE x>", "<![CDATA[x]]>", "<?x", "<https://x.co> y", "![a](b.png)", "![a][b]", "[![a](b)](c)", "[a]: https://x.co", "[a]:", "[^1]: x",
                 "[a\\]b]: x", "[a", "[a\\]", "x\\", "x \\", "x\\  ", "x\x0cy", "\x0b-", "x\u2028y", "x\u202ey")
        for line in never + ("- x", "-", "*\tx", "+ x", "1. x", "1) x", "> x", ">", "```", "```sh", "~~~", "~~~ a`b", "    x", "\tx", "  \t# x", "    ***", "     ```"):
            with self.subTest(first=line):
                self.stops("# b-one\n\n" + line + "\nChecks one thing.\n", "README.md:3: a line this script does not read: ")
                self.stops("***\n   " * (line[0] not in " \t") + line + "\nChecks one thing.\n")
        for line in never:
            with self.subTest(later=line):
                self.stops("# b-one\nChecks one\n" + line + "\nthing.\n", "README.md:3: a line this script does not read: ")
                self.stops("Checks one\n   " + line + "\nthing.\n")
        for line in ("x\\", "x\x0cy", "x\u2028y", "x <!-- y --> z", "x <!-- y"):  # nobody sees a note in HTML on the page
            self.stops("Checks one\n    " + line + "\nthing.\n")
            self.stops("# b-one\n\n" + line + "\n")

    def test_a_page_that_starts_with_front_matter_stops_it(self):
        for text in ("---\ntitle: b-one\n---\n\nChecks one thing.\n", "---\n\nChecks one thing.\n", "--- \nChecks one thing.\n", "\ufeff---\r\ntitle: x\r\n---\r\n"):
            with self.subTest(text=text):
                self.stops(text, "README.md:1: ")

    def test_a_page_with_no_words_stops_it(self):
        for text in ("", "\n", "# b-one\n", "# b-one\n\n***\n", "b-one\n===\n", "===\n\nNot this.\n", "__\n\nNot this.\n", "&\n..\n"):
            with self.subTest(text=text):
                self.stops(text, "README.md: no plain paragraph to take a summary from")
        self.assertEqual(self.read("7\n"), "7")

    def test_a_cell_makes_no_link_from_a_web_address_a_mail_address_or_an_emoji_word(self):
        cases = {
            "See https://example.edu/~user/page for more.": "See https\\://example.edu/\\~user/page for more.",
            "http://x.co/a|b and ftp://x.co/a*b": "http\\://x.co/a\\|b and ftp\\://x.co/a\\*b",
            "www.x.co/~me and (WWW.x.co)": "www\\.x.co/\\~me and (WWW\\.x.co)",
            "https://www.x.co": "https\\://www\\.x.co",
            "awww.x.co is one word": "awww.x.co is one word",
            "mail a@b.co or <a@b.co>": "mail a\\@b.co or \\<a\\@b.co>",
            "@name and #123": "\\@name and #123",
            ":smile: and :+1: and :a_b:": "\\:smile: and \\:+1: and \\:a_b:",
            ":one:two:": "\\:one\\:two:",
            "9:16 and a: b and 10:30:": "9:16 and a: b and 10\\:30:",
        }
        for words, shown in cases.items():
            with self.subTest(words=words):
                self.assertEqual(build_index.shown(words), shown)


if __name__ == "__main__":
    unittest.main(verbosity=2)
