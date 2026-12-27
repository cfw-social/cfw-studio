#!/usr/bin/env python3
"""Check a short spoken script, ask the person about it, and save the words the next step uses.

  python3 script_note.py check --min-words 80 --max-words 215 [--person-text inputs/cta ...]
  python3 script_note.py ask   --kind approve|film --input ID
  python3 script_note.py save  --as person  --text inputs/script
  python3 script_note.py save  --as order   [--person-text inputs/script]
  python3 script_note.py save  --as written --yes inputs/script | --go-ahead inputs/script_check
  python3 script_note.py save  --as video   --video inputs/talking_head
  python3 script_note.py text  --typed inputs/script --out work/script.txt

Run from the work folder. The bot writes work/script_draft.json; `check` turns it into work/script_checked.json,
`ask` writes needs_input.json, and `save` writes saves/script_note.json and removes the answered needs_input.json.
Exit 0 done, 1 a rule failed (every problem is listed), 2 bad usage, a bad file or an unsafe path.
Standard library only. No network. Starts no program.
"""
import argparse
import json
import os
import re
import stat
import sys
import tempfile
import urllib.parse
from decimal import Decimal

WORDS_PER_MINUTE = 150
QUESTION_MAX = 1000                 # CFW Social's own limit for the text of a question
MAX_FILE = 200_000
DRAFT, CHECKED, NOTE = "work/script_draft.json", "work/script_checked.json", "saves/script_note.json"
EARLIER_NOTE, QUESTION = "prior/script_note.json", "needs_input.json"
TEXT_FILES = (".json", ".md", ".txt")
PLAIN_SOURCES = ("brief", "brand", "person")
KEPT = ("facts", "pages", "person_text")
LEADS = {
    "approve": "Your bot wrote this script. Type yes to use it, paste your own version, or say what to change.",
    "film": "No video came with this order, so here is a script to film. Say it to the camera, change any words you like, "
            "then add your video here.",
}
TIMES = {"dozen": 12, "hundred": 100, "k": 10 ** 3, "thousand": 10 ** 3, "tausend": 10 ** 3, "grand": 10 ** 3, "l": 10 ** 5, "lac": 10 ** 5,
         "lakh": 10 ** 5, "m": 10 ** 6, "mm": 10 ** 6, "mn": 10 ** 6, "mln": 10 ** 6, "mio": 10 ** 6, "million": 10 ** 6, "cr": 10 ** 7, "crore": 10 ** 7,
         "b": 10 ** 9, "bn": 10 ** 9, "mrd": 10 ** 9, "milliard": 10 ** 9, "billion": 10 ** 9, "billionen": 10 ** 12, "t": 10 ** 12, "tn": 10 ** 12,
         "trillion": 10 ** 12}
# a lone L or T counts only when it touches the number: `5 T-shirts` is no size
SIZE = r"(?:(?:%s)(?:s|en)?|[kmb]|(?<=\d)[lt])(?![^\W_])" % "|".join(sorted((w for w in TIMES if len(w) > 1), key=len, reverse=True))
CURRENCY = ("(?:rs|rupees|rm|rmb|rp|kr|dhs?|aed|aud|bdt|bhd|brl|cad|chf|cny|dkk|egp|eur|gbp|hkd|idr|inr|jpy|kes|krw|kwd|lkr|mxn|myr|ngn|nok|npr|nzd|omr"
            "|php|pkr|pln|qar|sar|sek|sgd|thb|usd|vnd|zar)")
FRACTION = "[\u00bc-\u00be\u2150-\u215f\u2189]"
NUMBER = re.compile(r"(?<!\w)(?<!\d[.,])((?:\d{1,3}(?:[ '\u2019]\d{3})+(?!\d)|\d+)(?:[.,]\d+)*(?: ?%s)?|%s)((?:\s?[-\u2010\u2011]?%s){0,3})"
                    % (FRACTION, FRACTION, SIZE), re.I)
STUCK_CURRENCY = re.compile(r"(?<![^\W_])(%s)(?=\d)" % CURRENCY, re.I)
DATE = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}|\d{4}\.\d{1,2}\.\d{1,2}")
# web addresses, @handles (but not a price such as @50), #tags and long mixed codes such as a voice id
NOT_A_FACT = re.compile(r"https?://\S+|www\.\S+|#\w+|@(?!%s?\d[\d.,]*(?:%s|%s)?(?!\.?\w))\w+|\b(?=\w*\d)(?=\w*[^\W\d_])\w{12,}\b"
                        % (CURRENCY, SIZE, CURRENCY), re.I)
# a letter or digit of any script (not a lone accent, a long-vowel dash or an invisible filler letter), a thumbs-up or a tick
SAYS_SOMETHING = re.compile("[^\\W_\u02b0-\u02ff\u0640\u115f\u1160\u30fc\u3164\uff70\uffa0]|[\U0001f44d\u2705\u2714\u2611\u2713]")
# an answer that opens with a no, in the languages listed; `no changes, use it` is a yes. A wrong hit costs one more question
REFUSAL = re.compile("(?:no+(?!\\s+(?:changes|edits|problem|worries|issues|notes)\\b)|nope|nah|not|never|stop|cancel|don['\u2019]?t|do not|non|nein|nicht|n\u00e3o|nao|nee|nej|nie|tidak|jangan"
                     "|hay\u0131r|\u043d\u0435\u0442|\u043d\u0435|\u0644\u0627|\u0928\u0939\u0940\u0902|\u0928\u0939\u0940|\u0bb5\u0bc7\u0ba3\u0bcd\u0b9f\u0bbe\u0bae\u0bcd|\u0b87\u0bb2\u0bcd\u0bb2\u0bc8)(?!\\w)"
                     "|\u4e0d|\u6ca1|\u5225|\u3044\u3044\u3048|\uc544\ub2c8", re.I)
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff\ud800-\udfff]")
MARKUP = (
    (re.compile(r"[\[\]{}<>]"), "brackets"),
    (re.compile(r"[*_`#|]"), "formatting marks (* _ ` # |)"),
    (re.compile(r"(?m)^\s*(?:[-\u2022\u2013\u2014]|\d{1,2}[.)])\s"), "list marks at the start of a line"),
    (re.compile(r"(?im)^\s*(?:hook|intro|body|outro|close|cta|call to action|scene ?\d*|voice-?over|narrator|script|title)\s*:"),
     "part names such as HOOK:"),
    (re.compile(r"(?i)https?:|www\."), "a web address"),
)


class Stop(Exception):
    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop(message)


# ---- files, always inside the work folder ---------------------------------------------------------

def resolve(rel):
    root = os.path.realpath(".")
    parts = [p for p in re.split(r"[\\/]+", rel) if p not in ("", ".")]
    if not parts or ".." in parts or "\0" in rel or os.path.isabs(rel) or re.match(r"[A-Za-z]:", rel):
        raise Stop("use a path inside the work folder: %s" % rel)
    path = root
    for part in parts:
        path = os.path.join(path, part)
        if os.path.islink(path):
            raise Stop("a link is refused: %s" % rel)
    return path


def read_text(rel):
    path = resolve(rel)
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise Stop("cannot read %s" % rel)
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            raise Stop("not a file: %s" % rel)
        data = fh.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise Stop("the file is too large: %s" % rel)
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Stop("not UTF-8 text: %s" % rel)


def read_json(rel):
    try:
        value = json.loads(read_text(rel))
    except (ValueError, RecursionError):
        raise Stop("not valid JSON: %s" % rel)
    if not isinstance(value, dict):
        raise Stop("not a JSON object: %s" % rel)
    return value


def names_in(rel):
    path = resolve(rel)
    if not os.path.isdir(path):
        if os.path.exists(path):
            raise Stop("name the folder, not a file in it: %s" % rel)
        return []
    return sorted(n for n in os.listdir(path) if not n.startswith("."))


def write(rel, text):
    path = resolve(rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    resolve(rel)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".script-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_json(rel, value):
    write(rel, json.dumps(value, ensure_ascii=False, indent=1) + "\n")


# ---- words, numbers and pages ---------------------------------------------------------------------

def tidy(text):
    text = CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(line.split()) for line in text.split("\n"))).strip()


def count_words(text):
    return len([w for w in text.split() if re.search(r"\w", w)])


def seconds(words):
    return int(round(words * 60.0 / WORDS_PER_MINUTE))


def value_of(digits):
    """12,000 and 12.000 and 12 000 are one number, and 1,5 is 1.5. Any other shape (a date, 1.2.3) stays as it is written."""
    quarters = re.fullmatch("(\\d*) ?([\u00bc-\u00be])", digits)
    if quarters:
        return Decimal(quarters.group(1) or 0) + Decimal(ord(quarters.group(2)) - 0xbb) / 4
    if re.fullmatch(r"[1-9]\d{0,2}(?:[ '\u2019]\d{3})+(?:[.,]\d{1,2})?", digits):
        return Decimal(re.sub(r"[ '\u2019]", "", digits).replace(",", "."))
    for mark, point in (",.", ".,"):
        if re.fullmatch(r"[1-9]\d{0,2}(?:[%s]\d{2,3})*[%s]\d{3}(?:[%s]\d+)?" % (mark, mark, point), digits):
            return Decimal(digits.replace(mark, "").replace(point, "."))
    return Decimal(digits.replace(",", ".")) if re.fullmatch(r"\d+(?:[.,]\d+)?", digits) else digits


def numbers_in(text):
    """{value: as written}. Numbers in a web address, a @handle or a #tag do not count."""
    found = {}
    text = re.sub(r"\d", lambda digit: str(int(digit.group())), NOT_A_FACT.sub(" ", text))    # digits of any script
    for hit in NUMBER.finditer(STUCK_CURRENCY.sub(r"\1 ", text)):
        value = value_of(hit.group(1))
        for size in re.findall(r"[^\W\d_]+", hit.group(2).casefold()):
            times = TIMES.get(size) or TIMES.get(re.sub(r"(?:s|en)$", "", size))
            value = value * times if times and isinstance(value, Decimal) else "%s %s" % (value, size)
        found.setdefault(value, hit.group())
    return found


def known_in(texts):
    """The numbers a source gives. A date such as 24.12.2026 also gives its day, month and year."""
    known = {value for text in texts for value in numbers_in(text)}
    return known | {Decimal(part) for value in known if isinstance(value, str) and DATE.fullmatch(value) for part in value.split(".")}


def form_fields(text):
    """The typed form fields, which CFW sends as one JSON text, or None when it is ordinary text."""
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, (dict, list)) else None


def strings_in(value):
    """Every text and every bare number in the brief, as texts."""
    if isinstance(value, str):
        fields = form_fields(value)
        return [tidy(value)] if fields is None else strings_in(fields)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [format(Decimal(str(value)), "f")]
    if isinstance(value, dict):
        value = list(value.values())
    return [s for v in value for s in strings_in(v)] if isinstance(value, list) else []


def typed_text(folder):
    """The one text a person typed for an input: `<id>.json` with `text`, or one `.md` or `.txt` file."""
    names = [n for n in names_in(folder) if n.lower().endswith(TEXT_FILES)]
    if not names:
        return ""
    if len(names) > 1:
        raise Stop("%s holds more than one text file" % folder)
    rel = folder.rstrip("/\\") + "/" + names[0]
    if names[0].lower().endswith(".json"):
        text = read_json(rel).get("text", "")
        return tidy(text) if isinstance(text, str) else ""
    return tidy(read_text(rel))


def person_texts(*rels):
    """What the person typed so far for this order, as kept in earlier files. A new answer replaces the old one on disk."""
    texts = []
    for rel in rels:
        kept = read_json(rel).get("person_text") if os.path.exists(resolve(rel)) else None
        texts += [t for t in kept if isinstance(t, str)] if isinstance(kept, list) else []
    return texts


def last_part(rel):
    return re.split(r"[\\/]+", rel.rstrip("/\\"))[-1]


def stamp(folder):
    """Tells a new answer from the old one, also when both say yes."""
    found = [(name, os.stat(resolve(folder + "/" + name))) for name in names_in(folder)]
    return [[name, st.st_mtime_ns, st.st_size] for name, st in found] + [typed_text(folder)]


def page_address(url):
    """`host/path` of a public https page, or None. The scheme, `www.` and a last slash do not count."""
    if len(url) > 300 or re.search(r"[\s\x00-\x1f<>\"']", url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() != "https" or "@" in parts.netloc or port or "." not in host:
        return None
    return (host[4:] if host.startswith("www.") else host) + parts.path.rstrip("/") + ("?" + parts.query if parts.query else "")


def named_in(address, text):
    """True when the text names this exact page (not only its site, and not a longer address)."""
    return re.search(r"(?<![\w.-])(?:www\.)?" + re.escape(address.lower()) + r"/?(?![\w/?=&%-]|\.\w)", text.lower()) is not None


# ---- the four commands ----------------------------------------------------------------------------

def check_facts(facts, brief, typed, problems):
    """Return (clean facts, pages). Adds one plain line to `problems` for each thing that is wrong."""
    clean, pages = [], []
    known = {"brief": known_in(brief), "person": known_in(typed)}
    if not isinstance(facts, list) or len(facts) > 40:
        problems.append("`facts` must be a list of at most 40 facts")
        return clean, pages
    for n, fact in enumerate(facts, 1):
        if not isinstance(fact, dict) or set(fact) - {"says", "source", "title"}:
            problems.append("fact %d: use only the keys says, source and title" % n)
            continue
        says, source, title = (tidy(v) if isinstance(v, str) else "" for v in (fact.get("says"), fact.get("source"), fact.get("title")))
        if not says or len(says) > 300:
            problems.append("fact %d: `says` must be 1 to 300 characters" % n)
            continue
        if source in PLAIN_SOURCES:
            missing = [raw for value, raw in numbers_in(says).items() if source in known and value not in known[source]]
            if missing:
                problems.append("fact %d names the %s, which does not hold: %s" % (n, source, ", ".join(missing)))
            clean.append({"says": says, "source": source})
            continue
        address = page_address(source)
        if address is None:
            problems.append("fact %d: `source` must be brief, brand, person, or the https address of a public page" % n)
            continue
        if not title or len(title) > 120:
            problems.append("fact %d: give the page's `title` (at most 120 characters)" % n)
            continue
        clean.append({"says": says, "source": source, "title": title})
        if address not in [p["address"] for p in pages]:
            pages.append({"title": title, "address": address, "in_brief": named_in(address, "\n".join(brief))})
    return clean, pages


def check(a):
    draft = read_json(a.draft)
    if set(draft) - {"script", "facts"} or not isinstance(draft.get("script"), str):
        raise Stop("%s must hold `script` (text) and `facts` (a list), and nothing else" % a.draft)
    if not 1 <= a.min_words <= a.max_words:
        raise Stop("--min-words must be 1 or more and at most --max-words")
    script = tidy(draft["script"])
    brief = strings_in(read_json(a.brief))
    typed = person_texts(a.out, EARLIER_NOTE) + [typed_text(folder) for folder in a.person_text]
    typed = [t for n, t in enumerate(typed) if t and t not in typed[:n]]
    problems = []
    words = count_words(script)
    if not a.min_words <= words <= a.max_words:
        problems.append("the script has %d words; it needs %d to %d" % (words, a.min_words, a.max_words))
    problems += ["take out %s: every word here is spoken" % what for rule, what in MARKUP if rule.search(script)]
    facts, pages = check_facts(draft.get("facts", []), brief, typed, problems)
    known = known_in(brief + typed + [f["says"] for f in facts])
    loose = [raw for value, raw in numbers_in(" ".join(script.split())).items() if value not in known]
    if loose:
        problems.append("no source for: %s. Name the source in `facts`, or take the line out" % ", ".join(loose))
    if problems:
        print("SCRIPT: FAIL")
        for p in problems:
            print("  " + p)
        return 1
    found = [p for p in pages if not p["in_brief"]]
    before = read_json(a.out) if os.path.exists(resolve(a.out)) else {}
    asked = before.get("asked") if (before.get("script"), before.get("pages")) == (script, pages) else None
    write_json(a.out, {"note_version": 1, "script": script, "words": words, "seconds": seconds(words),
                       "facts": facts, "pages": pages, "needs_yes": bool(found), "person_text": typed, "asked": asked})
    print("SCRIPT: PASS (%d words, about %d s)" % (words, seconds(words)))
    if found:
        print("  the brief does not name: %s. Use it only after the person says yes" % ", ".join(p["address"] for p in found))
    return 0


def read_checked(rel):
    got = read_json(rel)
    if got.get("note_version") != 1 or not isinstance(got.get("script"), str) or not isinstance(got.get("pages"), list):
        raise Stop("%s was not written by `check`" % rel)
    return got


def units(text):
    return len(text.encode("utf-16-le")) // 2


def ask(a):
    if not re.fullmatch(r"[a-z][a-z0-9_]*", a.input):
        raise Stop("--input must be an input id of the recipe")
    got = read_checked(a.checked)
    text = LEADS[a.kind] + "\n\n" + got["script"]
    if got["pages"]:
        text += "\n\nFacts from: " + "; ".join("%s (%s)" % (p["title"], p["address"]) for p in got["pages"])
    over = units(text) - QUESTION_MAX
    if over > 0:
        print("ASK: FAIL")
        print("  the question is %d characters and CFW takes %d: make the script about %d words shorter%s"
              % (QUESTION_MAX + over, QUESTION_MAX, over // 6 + 1, ", or use fewer pages or shorter titles" if got["pages"] else ""))
        return 1
    asked = {"input": a.input, "before": stamp("inputs/" + a.input)}
    write_json(a.out, {"inputId": a.input, "reason": text, "count": 1})
    write_json(a.checked, dict(got, asked=asked))           # last: a question that was not written was not asked
    print("ASK: written (%d of %d characters)" % (units(text), QUESTION_MAX))
    return 0


def order_text(intent):
    """The order's text, or nothing when it is typed form fields."""
    return tidy(intent) if isinstance(intent, str) and form_fields(intent) is None else ""


def yes_to_this(folder, got, min_words):
    """The short answer to the question that held exactly this script."""
    asked = got.get("asked")
    if not isinstance(asked, dict) or asked.get("input") != last_part(folder):
        raise Stop("nobody was asked about this script yet: run `ask`, send the question and wait for the answer", 1)
    answer = typed_text(folder)
    if not SAYS_SOMETHING.search(answer) or count_words(answer) >= min_words:
        raise Stop("%s holds no short answer. An empty one is not a yes. One of %d words or more is their own script (use "
                   "--as person) or a long reply: then ask for a plain yes" % (folder, min_words), 1)
    if REFUSAL.match(re.sub(r"^[\W_]+", "", answer)):
        raise Stop("%s starts with a no: ask what to change, or for a plain yes" % folder, 1)
    if stamp(folder) == asked.get("before"):
        raise Stop("%s still holds the text from before the question: wait for the answer, then fetch it" % folder, 1)
    return answer


def save(a):
    question = resolve(QUESTION)
    note = {"facts": [], "pages": [], "answer": None, "person_text": []}
    if a.how == "person":
        script = typed_text(a.text or "")
        note["person_text"] = [script]                  # a later answer replaces it on disk, and its numbers must stay known
    elif a.how == "order":
        script = order_text(read_json(a.brief).get("intent"))
    elif a.how == "video":
        files = [n for n in names_in(a.video or "") if os.path.isfile(resolve(a.video + "/" + n))]
        if len(files) != 1:
            raise Stop("%s must hold exactly one file, and holds %d" % (a.video, len(files)), 1)
        if files[0].lower().endswith(TEXT_FILES):
            raise Stop("%s holds text, not a video: read it as the person's answer" % a.video, 1)
        got = read_checked(a.checked) if os.path.exists(resolve(a.checked)) else None
        script = got["script"] if got else None
        note.update({k: got[k] for k in KEPT if k in got} if got else {})
    else:
        got = read_checked(a.checked)
        script = got["script"]
        note.update({k: got[k] for k in KEPT if k in got})
        if a.yes:
            note["answer"] = yes_to_this(a.yes, got, a.min_words)
        elif typed_text(a.go_ahead) != "go_ahead":
            raise Stop("%s does not say go_ahead: ask the person first" % a.go_ahead, 1)
        elif got["needs_yes"]:
            raise Stop("a fact comes from a page the brief does not name: ask the person first, or take that line out", 1)
    note["person_text"] = note["person_text"] + [t for t in map(typed_text, a.person_text) if t and t not in note["person_text"]]
    words = count_words(script) if script else 0
    if a.how in ("person", "order") and words < a.min_words:
        raise Stop("the text has %d words, so it is not a script (at least %d)" % (words, a.min_words), 1)
    write_json(a.out, dict({"note_version": 1, "from": a.how, "script": script, "words": words, "seconds": seconds(words)}, **note))
    if os.path.isfile(question):
        os.unlink(question)
    print("SCRIPT NOTE: written (from: %s, %d words)" % (a.how, words))
    return 0


def text(a):
    typed = words = typed_text(a.typed)
    # a long text the person typed before the note was written was a topic or their old words, not a newer script
    older = typed in person_texts(a.note)
    if count_words(typed) < a.min_words or older:
        words = read_json(a.note).get("script")
        if not isinstance(words, str) or not words:
            raise Stop("%s holds no script" % a.note, 1)
    write(a.out, words + "\n")
    print("TEXT: written (%d words)" % count_words(words))
    if older and count_words(typed) >= a.min_words and typed != words:
        print("  %s holds a text from before the note, so the note's script is used. Did the person send that text again as "
              "their script? Then run `save --as person --text %s --out work/script_note.json`, and this command again with "
              "`--note work/script_note.json`" % (a.typed, a.typed))
    return 0


def main(argv):
    p = Parser(prog="script_note.py", allow_abbrev=False)
    subs = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    c = subs.add_parser("check", allow_abbrev=False)
    c.add_argument("--min-words", type=int, required=True)
    c.add_argument("--max-words", type=int, required=True)
    c.add_argument("--draft", default=DRAFT)
    c.add_argument("--brief", default="brief.json")
    c.add_argument("--person-text", action="append", default=[], metavar="INPUT_FOLDER")
    c.add_argument("--out", default=CHECKED)
    c.set_defaults(run=check)
    c = subs.add_parser("ask", allow_abbrev=False)
    c.add_argument("--kind", choices=sorted(LEADS), required=True)
    c.add_argument("--input", required=True)
    c.add_argument("--checked", default=CHECKED)
    c.add_argument("--out", default=QUESTION)
    c.set_defaults(run=ask)
    c = subs.add_parser("save", allow_abbrev=False)
    c.add_argument("--as", dest="how", choices=("person", "order", "written", "video"), required=True)
    c.add_argument("--text")
    c.add_argument("--yes")
    c.add_argument("--go-ahead")
    c.add_argument("--video")
    c.add_argument("--person-text", action="append", default=[], metavar="INPUT_FOLDER")
    c.add_argument("--min-words", type=int, default=60)
    c.add_argument("--brief", default="brief.json")
    c.add_argument("--checked", default=CHECKED)
    c.add_argument("--out", default=NOTE)
    c.set_defaults(run=save)
    c = subs.add_parser("text", allow_abbrev=False)
    c.add_argument("--typed", required=True)
    c.add_argument("--note", default=EARLIER_NOTE)
    c.add_argument("--min-words", type=int, default=60)
    c.add_argument("--out", required=True)
    c.set_defaults(run=text)
    a = p.parse_args(argv)
    if a.command == "save":
        needs = {"person": [a.text], "order": [None], "video": [a.video], "written": [a.yes, a.go_ahead]}[a.how]
        given = [x for x in (a.text, a.yes, a.go_ahead, a.video) if x]
        if given != [x for x in needs if x] or (a.how != "order" and len(given) != 1):
            raise Stop("--as person needs --text, --as video needs --video, --as written needs --yes or --go-ahead, "
                       "--as order needs none of them")
    return a.run(a)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")       # an old Windows console cannot print every letter of an address
    try:
        code = main(sys.argv[1:])
    except Stop as err:
        print("error: %s" % err, file=sys.stderr)
        code = err.code
    except Exception:  # noqa: BLE001 - one fixed line, never a traceback
        print("error: unexpected failure", file=sys.stderr)
        code = 1
    sys.exit(code)
