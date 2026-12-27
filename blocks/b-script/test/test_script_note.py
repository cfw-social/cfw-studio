"""Tests for script_note.py. Standard library only, no network, nothing outside a temporary folder.

Run from the repository root:  python3 -I -m unittest discover -s blocks/b-script/test -v
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BLOCK = Path(__file__).resolve().parent.parent
SCRIPT = BLOCK / "scripts" / "script_note.py"

WORDS = ("Most small bakeries throw away bread every single night. Here is a simpler way to plan the next day. "
         "Write down what you sold today, not what you baked. Look at the same weekday last week. "
         "Bake the smaller of the two numbers first, then add one extra tray only when the shelf is empty by noon. "
         "Keep that list next to the oven, because a plan you cannot see is a plan you will not follow. "
         "After 14 days you will see a pattern, and the bins will be lighter. "
         "Follow along for one small kitchen habit each week.")
BRIEF = {"intent": "Make a reel about baking less waste. Our trial ran 14 days.", "brand": {"name": "Test Bakery"}}
PAGE = {"says": "A pattern shows after 14 days", "source": "https://www.example.org/report", "title": "Bread waste report"}


class Case(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.wd = Path(holder.name) / "a folder with spaces é"
        self.wd.mkdir()
        self.put("brief.json", BRIEF)

    def put(self, rel, value):
        path = self.wd / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def get(self, rel):
        return json.loads((self.wd / rel).read_text(encoding="utf-8"))

    def run_it(self, *args, code=0):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT)] + list(args), cwd=str(self.wd), capture_output=True,
                           text=True, encoding="utf-8", timeout=60, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("unexpected failure", r.stderr)
        return r.stdout + r.stderr

    def draft(self, script=WORDS, facts=({"says": "The trial ran 14 days", "source": "brief"},)):
        self.put("work/script_draft.json", {"script": script, "facts": list(facts)})

    def check(self, *more, code=0):
        return self.run_it("check", "--min-words", "80", "--max-words", "215", *more, code=code)

    def files(self):
        return sorted(str(p.relative_to(self.wd)).replace("\\", "/") for p in self.wd.rglob("*") if p.is_file())


class CheckADraft(Case):
    def test_a_good_draft_passes_and_is_written_with_its_length_and_facts(self):
        self.draft()
        self.assertIn("SCRIPT: PASS (100 words, about 40 s)", self.check())
        got = self.get("work/script_checked.json")
        self.assertEqual((got["script"], got["words"], got["seconds"], got["needs_yes"]), (WORDS, 100, 40, False))
        self.assertEqual(got["facts"], [{"says": "The trial ran 14 days", "source": "brief"}])

    def test_every_problem_is_listed_in_one_go_and_nothing_is_written(self):
        self.draft("HOOK: [smile] Save 30% today with *this* trick. See https://example.com now.",
                   [{"says": "x", "source": "http://example.org/a", "title": "t"}, {"says": "It costs 99", "source": "brief"}])
        out = self.check(code=1)
        for part in ("the script has 11 words; it needs 80 to 215", "brackets", "formatting marks", "part names", "a web address",
                     "fact 1: `source` must be", "fact 2 names the brief, which does not hold: 99", "no source for: 30"):
            self.assertIn(part, out)
        self.assertNotIn("work/script_checked.json", self.files())

    def test_a_number_needs_a_source(self):
        self.draft(WORDS.replace("After 14 days", "After 21 days"))
        self.assertIn("no source for: 21.", self.check(code=1))
        self.draft(WORDS.replace("After 14 days", "After 21 days"), [dict(PAGE, says="A pattern shows after 21 days")])
        self.check()

    def test_a_number_the_person_typed_for_this_order_is_known(self):
        self.draft(WORDS.replace("each week.", "each week. Get 20 percent off."))
        self.assertIn("no source for: 20", self.check(code=1))
        self.put("inputs/cta/cta.md", "Get 20 percent off")
        self.check("--person-text", "inputs/cta")
        self.draft(WORDS, [{"says": "20 percent off", "source": "person"}])
        self.check("--person-text", "inputs/cta")
        self.draft(WORDS, [{"says": "30 percent off", "source": "person"}])
        self.assertIn("fact 1 names the person, which does not hold: 30", self.check("--person-text", "inputs/cta", code=1))

    def test_a_number_the_person_typed_earlier_stays_known_after_a_new_answer(self):
        typed = {"says": "20 percent off", "source": "person"}
        self.draft(facts=[typed])
        self.assertIn("fact 1 names the person", self.check("--person-text", "inputs/script", code=1))
        self.put("inputs/script/script.md", "Say that we give 20 percent off")
        self.check("--person-text", "inputs/script")
        self.put("inputs/script/script.md", "make it shorter")
        self.check("--person-text", "inputs/script")
        self.assertEqual(self.get("work/script_checked.json")["person_text"], ["Say that we give 20 percent off", "make it shorter"])

    def test_the_numbers_of_the_persons_own_script_stay_known_when_the_bot_shortens_it(self):
        self.put("inputs/script/script.md", WORDS.replace("14 days", "14 days and 77 loaves"))
        self.run_it("save", "--as", "person", "--text", "inputs/script", "--out", "prior/script_note.json")
        self.put("inputs/script/script.md", "too long, please shorten it")
        self.draft(WORDS.replace("After 14 days", "After 77 loaves"), [{"says": "77 loaves", "source": "person"}])
        self.check("--person-text", "inputs/script")

    def test_a_later_step_knows_it_from_the_note(self):
        self.put("prior/script_note.json", {"script": WORDS, "person_text": ["20 percent off", 5]})
        self.draft(facts=[{"says": "20 percent off", "source": "person"}])
        self.check()
        self.assertEqual(self.get("work/script_checked.json")["person_text"], ["20 percent off"])

    def test_the_same_number_written_two_ways_is_one_number(self):
        self.put("brief.json", {"intent": "We served 12,000 people and 1.5M loaves since 2019"})
        self.draft(WORDS.replace("14 days", "12000 loaves"), [])
        self.check()
        self.draft(WORDS.replace("14 days", "12k loaves, 1.50m in all,"), [])
        self.check()
        self.draft(WORDS.replace("14 days", "120 loaves"), [])
        self.assertIn("no source for: 120", self.check(code=1))

    def test_a_number_is_read_whole_however_it_is_written(self):
        for known, spoken in (("1 Laden", "1.000 Kunden"), ("1 Million", "1,5 Millionen"), ("2 shops", "\u20b92,50,000"), ("5 shops", "5 million people"),
                              ("5 shops", "5B people"), ("12 shops", "\u0967\u0968,\u0966\u0966\u0966 people"), ("3 shops", "Rs.3,000"), ("10 hours", "10.5 hours"),
                              ("2.5 hours", "25 hours"), ("0.125 litres", "125 litres"), ("1 May 2026", "1.5.2026"), ("5 million", "5 millionaires"),
                              ("5 thousand", "5 million"), ("5 lakh", "5 crore"), ("5 billion", "5 million"), ("12", "1 2,000")):
            with self.subTest(known=known, spoken=spoken):
                self.put("brief.json", {"intent": known})
                self.draft(WORDS.replace("14 days", spoken), [])
                self.assertIn("no source for: ", self.check(code=1))
        for known, spoken in (("1000 Kunden", "1.000"), ("1.000 Kunden", "1000"), ("1.5M", "1,500,000"), ("1.5m", "1,5 Millionen"), ("2.5 lakhs", "\u20b92,50,000"),
                              ("1.234,50 Euro", "1234.5"), ("1,234,567.8", "1234567.80"), ("5 billion", "5bn"), ("5B", "5,000 million"), ("1 crore", "10-million"),
                              ("on 24.12.2026", "24.12.2026"), ("7 thousand", "7k"), ("Rs. 500", "\u20b9500"), ("12,000.", "12,000, or more")):
            with self.subTest(known=known, spoken=spoken):
                self.put("brief.json", {"intent": known})
                self.draft(WORDS.replace("14 days", spoken), [])
                self.check()

    def accepts(self, brief, spoken, code=0):
        with self.subTest(brief=brief, spoken=spoken):
            self.put("brief.json", brief if isinstance(brief, dict) else {"intent": brief})
            self.draft(WORDS.replace("14 days", spoken), [])
            out = self.check(code=code)
            if code:
                self.assertIn("no source for: ", out)

    def test_a_true_number_is_known_with_its_currency_attached(self):
        for brief, spoken in (("Meals from RM50", "50 ringgit"), ("Meals from Rs500", "500 rupees"), ("AED500 fee", "500 dirhams"), ("Combo @50 rupees", "50 rupees"),
                              ("Combo @Rs50", "50 rupees"), ("Combo @50/-", "RM50"), ("50 ringgit", "RM50"), ("RM5k a month", "5,000 ringgit"), ("500rs", "Rs500"),
                              ("5  million people", "5 million people"), ("12\u202f000 clients", "12,000 clients"), ("2 500 people", "2,500 people"),
                              ("5\u00bd million", "5.5 million"), ("\u00be of people", "\u00be of people"), ("5\u2153 years", "5\u2153 years")):
            self.accepts(brief, spoken)
        self.put("brief.json", {"intent": "Meals from RM50"})
        self.draft(WORDS.replace("14 days", "50 days"), [{"says": "Meals from 50 ringgit", "source": "brief"}])
        self.check()

    def test_a_date_in_the_brief_gives_its_day_and_its_year(self):
        for spoken in ("24 December 2026", "24.12.2026"):
            self.accepts("Open on 24.12.2026", spoken)
        self.accepts("Open on 2026.12.24", "24 December 2026")
        self.accepts("Version 1.2.3", "3 loaves", code=1)

    def test_a_bare_number_in_the_brief_is_known(self):
        brief = {"intent": "Bread", "brand": {"founded": 2019, "rating": 4.5, "sold": 1e6, "open": True}}
        for spoken in ("2019 loaves", "4.5 stars", "1 million loaves"):
            self.accepts(brief, spoken)
        self.accepts(brief, "1 loaf", code=1)
        self.accepts({"intent": json.dumps({"founded": 2019, "about": "Bread\n77 loaves"})}, "2019 and 77 loaves")

    def test_a_made_up_size_is_refused(self):
        for brief, spoken in [("5 shops", s) for s in ("5 k people", "$5 M in sales", "$5 B in sales", "5mn people", "5 mn people", "5 lacs people", "5 cr rupees",
                                                       "\u20b95L", "5MM users", "$5T", "5 trillion", "5 hundred people", "5 dozen", "5\u00bd million people",
                                                       "5\u00bd years", "5\u2153 years", "5\u2011million people", "5\nmillion people", "5 hundred thousand people",
                                                       "5 m\u0131llion people")] + \
                [("5 billion", "5 Billionen Euro"), ("5 hundred shops", "5 hundred thousand people"), ("Bread", "only @99 rupees"), ("Bread", "only @99rupees"), ("Bread", "only @Rs99"),
                 ("Bread", "only RM99"), ("Bread", "\u00be of people"), ("2 shops, 500 loaves", "2 500 people"), ("2 shops, 500 loaves", "2\n500 people"),
                 ("2 shops, 500 loaves", "2'500 people"), ("2 shops", "2 500,000 people")]:
            self.accepts(brief, spoken, code=1)
        self.accepts({"a": "2 shops", "b": "500 loaves"}, "2 shops and 500 loaves")
        self.accepts("5 T-shirts", "5 shirts")

    def test_digits_in_a_handle_a_link_or_an_id_in_the_brief_are_not_facts(self):
        self.put("brief.json", {"intent": "Bread, see www.example.com/66", "brand": {"handle": "@bakery77", "site": "https://example.com/88",
                                                             "voiceId": "abc99def1234567", "accent": "#998877"}})
        for number in ("66", "77", "88", "99", "1234567", "998877"):
            self.draft(WORDS.replace("14 days", number + " days"), [])
            self.assertIn("no source for: " + number, self.check(code=1))

    def test_a_page_the_brief_does_not_name_needs_a_yes(self):
        self.draft(facts=[PAGE])
        out = self.check()
        self.assertIn("the brief does not name: example.org/report", out)
        got = self.get("work/script_checked.json")
        self.assertTrue(got["needs_yes"])
        self.assertEqual(got["pages"], [{"title": "Bread waste report", "address": "example.org/report", "in_brief": False}])

    def test_a_page_the_brief_names_does_not(self):
        for written in ("https://example.org/report", "www.example.org/report/", "(see Example.org/report).", "http://example.org/report, please"):
            self.put("brief.json", {"intent": "Bread. Use " + written})
            self.draft(facts=[PAGE])
            self.check()
            self.assertFalse(self.get("work/script_checked.json")["needs_yes"], written)

    def test_naming_the_site_or_a_longer_address_is_not_naming_the_page(self):
        for written in ("example.org", "https://example.org/report/2", "https://example.org/reports", "badexample.org/report",
                        "https://my.example.org/report", "https://example.org/report?id=1", "example.org/report.pdf"):
            self.put("brief.json", {"intent": "Bread for 14 days. Use " + written})
            self.draft(facts=[PAGE])
            self.check()
            self.assertTrue(self.get("work/script_checked.json")["needs_yes"], written)

    def test_only_a_public_https_page_is_a_page(self):
        for bad in ("http://example.org/a", "file:///etc/passwd", "https://localhost/a", "https://user:pw@example.org/a",
                    "https://example.org:8443/a", "https://exa mple.org/a", "https://example.org/\"x", "example.org/a", "javascript:alert(1)",
                    "https://[bad", "", "https://example.org/" + "a" * 300):
            self.draft(facts=[dict(PAGE, source=bad)])
            self.assertIn("fact 1: `source` must be", self.check(code=1), bad)

    def test_a_page_needs_a_title_and_a_fact_needs_its_words(self):
        for fact, part in ((dict(PAGE, title=""), "give the page's `title`"), (dict(PAGE, title="t" * 121), "give the page's `title`"),
                           (dict(PAGE, says=" "), "`says` must be"), (dict(PAGE, extra=1), "use only the keys"), ("text", "use only the keys")):
            self.draft(facts=[fact])
            self.assertIn(part, self.check(code=1))
        self.put("work/script_draft.json", {"script": WORDS, "facts": "none"})
        self.assertIn("`facts` must be a list", self.check(code=1))
        self.draft(facts=[{"says": "x", "source": "brand"}] * 41)
        self.assertIn("at most 40 facts", self.check(code=1))

    def test_ordinary_spoken_text_is_not_called_markup(self):
        for spoken in ("Ask yourself this: what sold today?", "It's easy, isn't it? \"Yes\", she said.", "Rock & roll, baby... done!",
                       "Café, naïve, über: say it your way.", "Twenty-four seven, all year.", "Here is the script I use every night."):
            self.draft(WORDS + " " + spoken + "\n\n" + spoken)
            self.check()

    def test_markup_and_part_names_are_refused(self):
        for bad, part in (("[pause] Go on.", "brackets"), ("<b>Go on</b>", "brackets"), ("**Go** on.", "formatting marks"), ("# Go on", "formatting marks"),
                          ("- Go on", "list marks"), ("2) Go on", "list marks"), ("Hook: go on.", "part names"), ("SCENE 2: go on.", "part names"),
                          ("Visit www.example.com", "a web address")):
            self.draft(WORDS + "\n" + bad)
            self.assertIn(part, self.check(code=1), bad)

    def test_the_word_window_is_exact(self):
        for words, code in ((79, 1), (80, 0), (215, 0), (216, 1)):
            self.draft(" ".join(["bread"] * words), [])
            self.check(code=code)

    def test_hidden_characters_are_taken_out(self):
        self.draft(WORDS.replace("bread", "br\u200bead\u202e\u0007"))
        self.check()
        self.assertEqual(self.get("work/script_checked.json")["script"], WORDS)

    def test_line_ends_of_every_system_become_one_kind_and_long_gaps_one_blank_line(self):
        self.draft(WORDS.replace(". ", ".\r\n", 1).replace(". ", ".\r", 1).replace(". ", ".\n\n\r\n\n\n", 1))
        self.check()
        want = WORDS.replace(". ", ".\n", 1).replace(". ", ".\n", 1).replace(". ", ".\n\n", 1)
        self.assertEqual(self.get("work/script_checked.json")["script"], want)

    def test_a_letter_the_console_cannot_print_is_no_failure(self):
        self.draft(facts=[dict(PAGE, source="https://example.org/\u015bledzie")])
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), "check", "--min-words", "80", "--max-words", "215"], cwd=str(self.wd), capture_output=True,
                           timeout=60, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        self.assertIn(b"example.org/\\u015bledzie", r.stdout)

    def test_a_draft_in_the_wrong_shape_is_refused(self):
        for bad in ({"facts": []}, {"script": 5, "facts": []}, {"script": WORDS, "facts": [], "title": "x"}, [1], "nope{", '{"script": "\\ud800"'):
            self.put("work/script_draft.json", bad)
            self.check(code=2)
        self.draft("\ud800" + WORDS)
        self.check()

    def test_deep_or_huge_json_never_gives_a_traceback(self):
        self.put("work/script_draft.json", '{"script": "x", "facts": ' + "[" * 60000 + "]" * 60000 + "}")
        self.check(code=1 if sys.version_info >= (3, 14) else 2)    # newer Pythons can read it, and then the check refuses it
        self.put("work/script_draft.json", "x" * 200001)
        self.assertIn("too large", self.check(code=2))


class AskThePerson(Case):
    def ask(self, *more, code=0):
        return self.run_it("ask", "--kind", "approve", "--input", "script", *more, code=code)

    def test_the_question_holds_the_whole_script_and_the_pages(self):
        self.draft(facts=[PAGE])
        self.check()
        self.ask()
        got = self.get("needs_input.json")
        self.assertEqual((sorted(got), got["inputId"], got["count"]), (["count", "inputId", "reason"], "script", 1))
        self.assertIn(WORDS, got["reason"])
        self.assertIn("Facts from: Bread waste report (example.org/report)", got["reason"])
        self.assertTrue(got["reason"].startswith("Your bot wrote this script. Type yes to use it"))

    def test_the_film_question_asks_for_the_video(self):
        self.draft()
        self.check()
        self.run_it("ask", "--kind", "film", "--input", "talking_head")
        got = self.get("needs_input.json")
        self.assertEqual(got["inputId"], "talking_head")
        self.assertIn("then add your video here.", got["reason"])
        self.assertIn(WORDS, got["reason"])

    def test_a_question_longer_than_cfw_takes_is_refused_never_cut(self):
        self.draft(" ".join(["bread"] * 145), [])
        self.check()
        self.ask()
        self.assertLessEqual(len(self.get("needs_input.json")["reason"]), 1000)
        (self.wd / "needs_input.json").unlink()
        self.draft(" ".join(["bread"] * 160), [])
        self.check()
        self.assertRegex(self.ask(code=1), r"CFW takes 1000: make the script about \d+ words shorter\n")
        self.assertNotIn("needs_input.json", self.files())

    def test_when_the_pages_take_the_room_it_says_so(self):
        self.draft(" ".join(["bread"] * 100), [{"says": "a", "source": "https://example.org/%d" % n, "title": "t" * 110} for n in range(4)])
        self.check()
        self.assertRegex(self.ask(code=1), r"about \d+ words shorter, or use fewer pages or shorter titles\n")

    def test_a_question_of_exactly_1000_characters_is_taken(self):
        self.draft(" ".join(["bread"] * 100), [])
        self.check()
        self.ask()
        room = 1000 - len(self.get("needs_input.json")["reason"])
        for extra, code in ((room, 0), (room + 1, 1)):
            self.draft(" ".join(["bread"] * 99) + " bread" + "d" * extra, [])
            self.check()
            self.ask(code=code)
        self.assertEqual(len(self.get("needs_input.json")["reason"]), 1000)

    def test_length_is_counted_the_way_cfw_counts_it(self):
        self.draft(" ".join(["bread"] * 130) + " " + "\U0001F600" * 70, [])
        self.check()
        self.ask(code=1)

    def test_a_question_that_could_not_be_written_was_not_asked(self):
        self.draft()
        self.check()
        (self.wd / "needs_input.json").mkdir()
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "ask", "--kind", "approve", "--input", "script"], cwd=str(self.wd), capture_output=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (1, b""))
        self.assertIsNone(self.get("work/script_checked.json")["asked"])
        (self.wd / "needs_input.json").rmdir()
        self.put("inputs/script/script.md", "make it about cakes")
        self.assertIn("nobody was asked", self.run_it("save", "--as", "written", "--yes", "inputs/script", code=1))
        self.assertNotIn("saves/script_note.json", self.files())

    def test_it_only_asks_about_a_checked_draft(self):
        self.draft()
        self.ask(code=2)
        self.put("work/script_checked.json", {"script": WORDS})
        self.ask(code=2)

    def test_the_input_id_must_be_an_id(self):
        self.draft()
        self.check()
        for bad in ("Script", "a b", "../x", "", "script;rm"):
            self.run_it("ask", "--kind", "approve", "--input", bad, code=2)


class SaveTheWords(Case):
    def note(self):
        return self.get("saves/script_note.json")

    def written(self, *args, code=0):
        return self.run_it("save", "--as", "written", *args, code=code)

    def ask(self):
        self.run_it("ask", "--kind", "approve", "--input", "script")

    def test_the_persons_own_script_is_kept_word_for_word(self):
        own = WORDS + "\n\nSecond part: 99 reasons, *all* mine."
        for name, body in (("script.md", own), ("script.txt", own), ("script.json", {"text": own})):
            self.put("inputs/script/" + name, body)
            self.run_it("save", "--as", "person", "--text", "inputs/script")
            self.assertEqual((self.note()["from"], self.note()["script"]), ("person", own))
            (self.wd / "inputs/script" / name).unlink()

    def test_a_short_text_is_not_a_script(self):
        self.put("inputs/script/script.md", "yes please")
        self.assertIn("so it is not a script", self.run_it("save", "--as", "person", "--text", "inputs/script", code=1))
        self.assertIn("so it is not a script", self.run_it("save", "--as", "order", code=1))
        self.run_it("save", "--as", "person", "--text", "inputs/nothing", code=1)
        self.put("inputs/script/script.md", "word " * 59)
        self.run_it("save", "--as", "person", "--text", "inputs/script", code=1)
        self.assertNotIn("saves/script_note.json", self.files())
        self.put("inputs/script/script.md", "word " * 60)
        self.run_it("save", "--as", "person", "--text", "inputs/script")
        self.assertEqual((self.note()["note_version"], self.note()["words"]), (1, 60))

    def test_the_order_text_can_be_the_script(self):
        self.put("brief.json", {"intent": WORDS})
        self.run_it("save", "--as", "order")
        self.assertEqual((self.note()["from"], self.note()["script"]), ("order", WORDS))

    def test_order_text_that_only_starts_like_json_is_still_text(self):
        for start in ("[Soft music] ", "{smiling} ", "\"Yes\" is a big word. "):
            self.put("brief.json", {"intent": start + WORDS})
            self.run_it("save", "--as", "order")
            self.assertEqual(self.note()["script"], start + WORDS)

    def test_typed_form_fields_in_the_order_text_are_not_a_script(self):
        for fields in ({"cta": WORDS}, [WORDS]):
            self.put("brief.json", {"intent": " " + json.dumps(fields)})
            self.run_it("save", "--as", "order", code=1)
        self.put("brief.json", {"brand": {}})
        self.run_it("save", "--as", "order", code=1)

    def test_a_yes_saves_exactly_the_words_that_were_shown(self):
        self.draft(facts=[PAGE])
        self.check()
        self.ask()
        self.put("inputs/script/script.md", "Yes, looks good!\n")
        self.written("--yes", "inputs/script")
        got = self.note()
        self.assertEqual((got["from"], got["script"], got["answer"], got["words"]), ("written", WORDS, "Yes, looks good!", 100))
        self.assertEqual(got["pages"][0]["address"], "example.org/report")

    def test_a_yes_counts_only_for_the_script_in_the_question(self):
        self.draft()
        self.check()
        self.put("inputs/script/script.md", "yes")
        self.assertIn("nobody was asked about this script yet", self.written("--yes", "inputs/script", code=1))
        self.ask()
        self.put("inputs/script/script.md", "yes, but start with a question")
        self.draft("Do you throw bread away? " + WORDS)
        self.check()
        self.assertIn("nobody was asked about this script yet", self.written("--yes", "inputs/script", code=1))
        self.assertNotIn("saves/script_note.json", self.files())

    def test_checking_the_same_script_again_does_not_undo_the_question(self):
        self.draft()
        self.check()
        self.ask()
        self.check()
        self.put("inputs/script/script.md", "yes")
        self.written("--yes", "inputs/script")

    def test_an_old_yes_is_not_an_answer_to_a_new_question(self):
        self.put("inputs/script/script.md", "yes")
        self.draft()
        self.check()
        self.ask()
        self.assertIn("still holds the text from before the question", self.written("--yes", "inputs/script", code=1))
        self.put("inputs/script/script.md", "yes")
        self.written("--yes", "inputs/script")

    def test_the_question_must_be_about_the_same_input(self):
        self.draft()
        self.check()
        self.run_it("ask", "--kind", "film", "--input", "talking_head")
        self.put("inputs/script/script.md", "yes")
        self.assertIn("nobody was asked", self.written("--yes", "inputs/script", code=1))

    def test_every_answer_shorter_than_a_script_can_be_a_yes(self):
        self.draft()
        self.check()
        self.ask()
        self.put("inputs/script/script.md", "yes " * 60)
        self.assertIn("One of 60 words or more is their own script (use --as person) or a long reply: then ask for a plain yes",
                      self.written("--yes", "inputs/script", code=1))
        for yes in ("yes " * 59, "\U0001F44D", "\u2705"):
            self.put("inputs/script/script.md", yes)
            self.written("--yes", "inputs/script/")
            self.assertEqual(self.note()["answer"], yes.strip())
            self.ask()

    def test_the_answered_question_is_removed_only_when_the_note_is_written(self):
        self.draft()
        self.check()
        self.ask()
        self.written("--yes", "inputs/script", code=1)
        self.assertIn("needs_input.json", self.files())
        self.put("inputs/script/script.md", "yes")
        self.written("--yes", "inputs/script")
        self.assertNotIn("needs_input.json", self.files())

    def test_no_answer_or_a_long_one_is_not_a_yes(self):
        self.draft()
        self.check()
        self.ask()
        self.written("--yes", "inputs/script", code=1)
        for text in ("", "  \n", "...", "?!", WORDS):
            self.put("inputs/script/script.md", text)
            self.assertIn("holds no short answer", self.written("--yes", "inputs/script", code=1))
        self.assertNotIn("saves/script_note.json", self.files())

    def test_an_answer_with_no_letter_or_digit_is_not_a_yes(self):
        self.draft()
        self.check()
        self.ask()
        for marks in ("\u2026", "\u2014", '""', "\u201c\u201d", "\uff1f", "\u061f", "\u3002", "*", "/", "()", "_", "\u00ad", "\u200d", "\ufe0f", "\u0301", "\u2800",
                      "\u3164", "\u30fc", "\u0640", "\U0001F44E", "\u274c", "\U0001F914"):
            with self.subTest(ascii(marks)):
                for name, body in (("script.md", marks), ("script.json", {"text": marks})):
                    self.put("inputs/script/" + name, body)
                    self.assertIn("holds no short answer", self.written("--yes", "inputs/script", code=1))
                    (self.wd / "inputs/script" / name).unlink()
        self.assertNotIn("saves/script_note.json", self.files())
        self.assertIn("needs_input.json", self.files())

    def test_a_plain_no_is_not_a_yes(self):
        self.draft()
        self.check()
        self.ask()
        for no in ("no", "No.", "NO!", "nope", "Not yet", "No, thank you.", "stop", "Don't use it", "don\u2019t", "no\u2026", "\u201cno\u201d", "(no)", "no no",
                   "No - thanks", "no, don't use it", "No, I don't like it", "Nein", "n\u00e3o", "\u0b87\u0bb2\u0bcd\u0bb2\u0bc8", "\u0b87\u0bb2\u0bcd\u0bb2\u0bc8, \u0bb5\u0bc7\u0ba3\u0bcd\u0b9f\u0bbe\u0bae\u0bcd",
                   "\u0644\u0627", "\u0928\u0939\u0940\u0902", "\u4e0d\u8981", "\u043d\u0435\u0442"):
            with self.subTest(ascii(no)):
                self.put("inputs/script/script.md", no)
                self.assertIn("starts with a no: ask what to change", self.written("--yes", "inputs/script", code=1))
        self.assertNotIn("saves/script_note.json", self.files())
        for yes in ("No changes, use it", "Nothing to change, go", "Note taken, yes", "Nice, use it"):
            with self.subTest(yes):
                self.ask()
                self.put("inputs/script/script.md", yes)
                self.written("--yes", "inputs/script")

    def test_a_yes_in_any_script_and_a_lone_thumbs_up_or_tick_count(self):
        self.draft()
        self.check()
        for yes in ("\u0b86\u0bae\u0bcd", "\u0646\u0639\u0645", "\u597d", "\u306f\u3044", "\u0939\u093e\u0901", "\u0434\u0430", "ok", "1", "\u0661", "\U0001F44D\U0001F3FD",
                    "\u2714\ufe0f", "\u2611\ufe0f", "\u2713"):
            with self.subTest(ascii(yes)):
                self.ask()
                self.put("inputs/script/script.md", yes)
                self.written("--yes", "inputs/script")
                self.assertEqual(self.note()["answer"], yes)

    def test_a_file_named_in_place_of_its_folder_is_refused(self):
        self.put("brief.json", {"intent": WORDS})
        self.put("inputs/script/script.md", "Keep the pace calm. " * 20)
        self.assertIn("name the folder, not a file in it: inputs/script/script.md",
                      self.run_it("save", "--as", "order", "--person-text", "inputs/script/script.md", code=2))
        self.assertNotIn("saves/script_note.json", self.files())
        self.run_it("save", "--as", "order", "--person-text", "inputs/nothing")

    def test_going_ahead_needs_the_choice_and_only_known_facts(self):
        self.draft()
        self.check()
        self.assertIn("does not say go_ahead", self.written("--go-ahead", "inputs/script_check", code=1))
        self.put("inputs/script_check/script_check.md", "show_me")
        self.assertIn("does not say go_ahead", self.written("--go-ahead", "inputs/script_check", code=1))
        self.put("inputs/script_check/script_check.md", "go_ahead")
        self.written("--go-ahead", "inputs/script_check")
        self.assertIsNone(self.note()["answer"])
        (self.wd / "saves/script_note.json").unlink()
        self.draft(facts=[PAGE])
        self.check()
        self.assertIn("ask the person first", self.written("--go-ahead", "inputs/script_check", code=1))
        self.assertNotIn("saves/script_note.json", self.files())

    def test_the_video_note_keeps_the_script_the_bot_wrote(self):
        self.put("inputs/talking_head/clip.mp4", "x")
        self.run_it("save", "--as", "video", "--video", "inputs/talking_head")
        self.assertEqual((self.note()["from"], self.note()["script"], self.note()["words"]), ("video", None, 0))
        self.draft(facts=[PAGE])
        self.check()
        self.run_it("save", "--as", "video", "--video", "inputs/talking_head")
        self.assertEqual((self.note()["script"], len(self.note()["pages"])), (WORDS, 1))

    def test_the_video_note_needs_exactly_one_file(self):
        self.assertIn("holds 0", self.run_it("save", "--as", "video", "--video", "inputs/talking_head", code=1))
        self.put("inputs/talking_head/.DS_Store", "x")
        self.run_it("save", "--as", "video", "--video", "inputs/talking_head", code=1)
        self.put("inputs/talking_head/a.mp4", "x")
        self.put("inputs/talking_head/b.mp4", "x")
        self.assertIn("holds 2", self.run_it("save", "--as", "video", "--video", "inputs/talking_head", code=1))

    def test_a_text_answer_is_not_a_video(self):
        for name in ("talking_head.md", "talking_head.TXT", "talking_head.json"):
            self.put("inputs/talking_head/" + name, "I cannot film this week")
            self.assertIn("holds text, not a video", self.run_it("save", "--as", "video", "--video", "inputs/talking_head", code=1))
            (self.wd / "inputs/talking_head" / name).unlink()
        self.assertNotIn("saves/script_note.json", self.files())

    def test_each_way_of_saving_takes_only_its_own_option(self):
        for args in (["person"], ["person", "--yes", "inputs/script"], ["order", "--text", "inputs/script"], ["video"], ["written"],
                     ["written", "--yes", "inputs/script", "--go-ahead", "inputs/script_check"], ["person", "--text", "inputs/a", "--video", "inputs/b"],
                     ["someone"]):
            self.run_it("save", "--as", *args, code=2)


class UseTheWords(Case):
    def text(self, *more, code=0):
        out = self.run_it("text", "--typed", "inputs/script", "--out", "work/script.txt", *more, code=code)
        return out if code else (self.wd / "work/script.txt").read_text(encoding="utf-8")

    def test_the_note_is_used_when_the_person_typed_only_an_answer(self):
        self.put("prior/script_note.json", {"script": WORDS})
        self.assertEqual(self.text(), WORDS + "\n")
        self.put("inputs/script/script.md", "yes")
        self.assertEqual(self.text(), WORDS + "\n")

    def test_a_newer_typed_script_wins(self):
        self.put("prior/script_note.json", {"script": WORDS})
        for newer in (WORDS.replace("Most small", "Many small"), " ".join(["word"] * 60)):
            self.put("inputs/script/script.md", newer)
            self.assertEqual(self.text(), newer + "\n")
        self.put("inputs/script/script.md", "word " * 59)
        self.assertEqual(self.text(), WORDS + "\n")

    def test_a_long_topic_typed_before_the_note_is_not_a_newer_script(self):
        topic = "Please make a reel about bread waste in small kitchens. " + "Mention the oven and the list. " * 10
        self.put("inputs/script/script.md", topic)
        self.draft()
        self.check("--person-text", "inputs/script")
        self.put("inputs/script_check/script_check.md", "go_ahead")
        self.run_it("save", "--as", "written", "--go-ahead", "inputs/script_check", "--out", "prior/script_note.json")
        self.assertEqual(self.text(), WORDS + "\n")
        newer = WORDS.replace("Most small", "Many small")
        self.put("inputs/script/script.md", newer)
        self.assertEqual(self.text(), newer + "\n")

    def test_an_older_text_sent_again_is_pointed_out_and_the_commands_it_names_use_it(self):
        old = WORDS.replace("Most small", "Many small")
        self.put("inputs/script/script.md", old)
        self.put("prior/script_note.json", {"script": WORDS, "person_text": [old]})
        out = self.run_it("text", "--typed", "inputs/script", "--out", "work/script.txt")
        self.assertIn("inputs/script holds a text from before the note, so the note's script is used", out)
        save, note = re.findall(r"`([^`]+)`", out)
        self.run_it(*save.split())
        self.assertEqual(self.text(*note.split()), old + "\n")
        self.put("inputs/script/script.md", "yes")
        self.assertNotIn("holds a text", self.run_it("text", "--typed", "inputs/script", "--out", "work/script.txt"))

    def test_long_directions_beside_a_script_in_the_order_are_not_a_newer_script(self):
        self.put("brief.json", {"intent": WORDS})
        self.put("inputs/script/script.md", "Use the script in the order. " + "Keep the pace calm and warm. " * 12)
        self.put("work/order_script/script.txt", WORDS)
        for how in (["order"], ["person", "--text", "work/order_script"]):
            self.run_it("save", "--as", *how, "--person-text", "inputs/script", "--out", "prior/script_note.json")
            self.assertEqual(self.text(), WORDS + "\n")
        newer = WORDS.replace("Most small", "Many small")
        self.put("inputs/script/script.md", newer)
        self.assertEqual(self.text(), newer + "\n")

    def test_another_note_can_be_named(self):
        self.put("prior/script_note.json", {"script": "old"})
        self.put("work/script_note.json", {"script": WORDS})
        self.assertEqual(self.text("--note", "work/script_note.json"), WORDS + "\n")

    def test_no_words_anywhere_is_a_plain_failure(self):
        self.text(code=2)
        for nothing in (None, ""):
            self.put("prior/script_note.json", {"script": nothing})
            self.assertIn("holds no script", self.text(code=1))
        self.put("prior/script_note.json", [WORDS])
        self.assertIn("not a JSON object", self.text(code=2))


class SafeFiles(Case):
    def test_paths_outside_the_work_folder_are_refused(self):
        self.draft()
        for bad in ("../x.json", "/etc/hosts", "work/../../x.json", "C:\\x.json", "..\\x.json", "~/../../x"):
            self.check("--out", bad, code=2)
            self.check("--draft", bad, code=2)
        self.assertEqual(self.files(), ["brief.json", "work/script_draft.json"])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "needs symbolic links")
    def test_links_are_refused_on_the_way_in_and_out(self):
        outside = self.wd.parent / "outside"
        outside.mkdir()
        (outside / "script.md").write_text(WORDS, encoding="utf-8")
        (self.wd / "inputs").mkdir()
        (self.wd / "inputs/script").symlink_to(outside)
        self.run_it("save", "--as", "person", "--text", "inputs/script", code=2)
        (self.wd / "saves").symlink_to(outside)
        self.put("brief.json", {"intent": WORDS})
        self.run_it("save", "--as", "order", code=2)
        (self.wd / "saves").unlink()
        (self.wd / "needs_input.json").symlink_to(outside / "script.md")
        self.run_it("save", "--as", "order", code=2)
        self.assertEqual([p.name for p in outside.iterdir()], ["script.md"])
        self.assertFalse((self.wd / "saves").exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs named pipes")
    def test_a_pipe_is_not_opened(self):
        (self.wd / "work").mkdir()
        os.mkfifo(str(self.wd / "work/script_draft.json"))
        self.check(code=2)

    def test_two_text_files_for_one_input_are_refused(self):
        self.put("inputs/script/a.md", WORDS)
        self.put("inputs/script/b.txt", WORDS)
        self.assertIn("more than one text file", self.run_it("save", "--as", "person", "--text", "inputs/script", code=2))

    def test_a_failed_run_leaves_the_last_good_file_and_no_scraps(self):
        self.draft()
        self.check()
        before = (self.wd / "work/script_checked.json").read_bytes()
        self.draft("too short")
        self.check(code=1)
        self.assertEqual((self.wd / "work/script_checked.json").read_bytes(), before)
        self.assertEqual(self.files(), ["brief.json", "work/script_checked.json", "work/script_draft.json"])

    def test_bad_arguments_are_one_plain_line(self):
        for args in ([], ["nope"], ["check"], ["check", "--min-words", "x", "--max-words", "9"], ["check", "--min-words", "9", "--max-words", "1"],
                     ["ask", "--kind", "other", "--input", "script"], ["text"]):
            self.draft()
            self.assertEqual(len(self.run_it(*args, code=2).strip().splitlines()), 1, args)


class ThePages(unittest.TestCase):
    def test_the_page_says_what_going_ahead_and_an_older_text_really_do(self):
        page = " ".join((BLOCK / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertNotIn("refuses it in every other case", page)
        self.assertIn("It cannot see the brand's notes", page)
        self.assertIn("word for word a text they typed before", page)
        self.assertIn("A lone thumbs-up or tick is a yes", page)

    def test_the_script_starts_nothing_and_opens_no_connection(self):
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
                {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(names, {"argparse", "json", "os", "re", "stat", "sys", "tempfile", "urllib.parse", "decimal"})

    def test_the_draft_shown_on_the_page_has_the_shape_the_check_takes(self):
        page = (BLOCK / "SKILL.md").read_text(encoding="utf-8")
        shown = json.loads(re.search(r"```json\n(.*?)```", page, re.S).group(1))
        self.assertEqual(sorted(shown), ["facts", "script"])
        for fact in shown["facts"]:
            self.assertLessEqual(set(fact), {"says", "source", "title"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
