#!/usr/bin/env python3
"""Build INDEX.md: one list of every recipe, block and effect in this repo.

    python3 tools/build_index.py            write INDEX.md
    python3 tools/build_index.py --check    exit 1 if INDEX.md is old

Standard library only. It reads files and writes one file, INDEX.md, and only when that is a
plain file or not there yet. A stop, or a disk that is full, leaves the old one whole. It runs
no recipe code and uses no network. Every line comes from the folders. `--check` says when
INDEX.md is old, and so does a test (tests/test_index.py). Exit 2 means it stopped on a folder
or a file it does not know, and wrote nothing. It does not guess: a value written in a way it
does not read stops it.

It reads effect.yaml and the top of SKILL.md without a YAML package, so it reads a small part of
YAML: `key: value` on one line, with the key plain or in quotes, and the two lists under `needs:`.
Of a README.md it reads the title and then one paragraph of plain words.
Words from a file (a label, a summary, a first sentence) are shown as the words they are: a \\ goes
before each character that Markdown would read as a mark, so no file can add a code span, a
link, a table cell or HTML to the index.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX_NAME = "INDEX.md"
# A recipe points at a block by this path (the same rule as tests/test_repo_rules.py).
BLOCK_REF = re.compile(r"\.\./\.\./blocks/(b-[A-Za-z0-9_-]+)")
EFFECT_NAME = re.compile(r"(?<![A-Za-z0-9_-])(e-[a-z0-9]+(?:-[a-z0-9]+)*)(?![A-Za-z0-9_-])")
# Folders of a recipe that the Blocks and Effects lines do not read. A sample run or a test can name an
# effect that no step of the recipe uses. The rest is what tools leave behind, which git does not hold.
NOT_READ = {"test", "tests", "node_modules", "__pycache__"}  # at any depth, with dot-folders and *.egg-info
NOT_READ_AT_TOP = {"examples", "work", "saves", "build", "dist"}  # only as a folder at the top of a recipe
# A folder name must fit the rule that finds it in other files, or it could never show as used.
FOLDER_NAMES = {
    "recipes": (re.compile(r"r-[a-z0-9][a-z0-9-]*"), "r- then small letters, digits and -"),
    "blocks": (re.compile(r"b-[A-Za-z0-9_-]+"), "b- then letters, digits, _ and -"),
    "effects": (re.compile(r"e-[a-z0-9]+(?:-[a-z0-9]+)*"), "e- then small letters and digits, with one - between words"),
}
EFFECT_KEYS = ("id", "kind", "label", "summary", "engine", "fx_name")
# Characters the index does not print: they break a line, or change the order a line is shown in.
NOT_ON_A_LINE = re.compile("[\u0000-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufffe\uffff]")
HALF_A_PAIR = re.compile("[\ud800-\udfff]")  # half of a two-part character: JSON can hold one, a text file cannot
# The keys of a manifest that CFW reads, and `effects`, which only this repository uses. CFW drops any other key.
MANIFEST_KEYS = {
    "manifest": {"manifestFormat", "recipe", "recipeVersion", "label", "deliverable", "needs", "inputs", "steps",
                 "finalOutputs", "effects"},
    "deliverable": {"kind", "aspect", "width", "height", "durationSec"},
    "needs": {"os", "engines", "tools", "providers", "features"},
    "input": {"id", "label", "kinds", "required", "count", "constraints", "neededAt", "alternatives", "default",
              "prompt", "choices"},
    "step": {"id", "label", "weight", "runsOn", "when", "instructions", "uses", "saves", "checks",
             "maxCheckRetries", "canAsk"},
    "uses": {"tools", "providers", "optionalProviders"},  # when it is an object, and not a list of names
}
YAML_WORDS = {"null", "true", "false", "yes", "no", "on", "off", "y", "n"}  # YAML does not read these as text
# What a brand's own recipe may make. CFW Social has the rule; tools/pack_recipe.py checks it.
BRAND_KINDS = ("image", "video")
# The small part of YAML this script reads.
QUOTED = {
    '"': re.compile(r'"(?:[^"\\]|\\(?:[0abtnvfre "\\/N_LP]|x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U00(?:0[0-9A-Fa-f]|10)[0-9A-Fa-f]{4}))*"'),
    "'": re.compile(r"'(?:[^']|'')*'"),
}
COLON = re.compile(r":(?= |$)")  # YAML wants a space, or the end of the line, after the colon of a key
BLOCK_OF_TEXT = re.compile(r"[|>](?:[+-]?([1-9])?|([1-9])[+-])(?: +#.*)?")  # key: |  or  key: >
NODE_MARK = re.compile(r"(?:![^ \t]*|&[^ \t]+) *")  # a tag or a name to reuse, written before a value
DOCUMENT_MARK = re.compile(r"---(?: +#.*)?")
NEVER_FIRST = ",]}%@`|>"  # no plain key and no plain value starts with one of these
MARK_ALONE = ("- ", "? ", "* ", "& ")  # nor with one of these marks and then a space
# What YAML 1.1 reads as a date, or as a date and a time: it is not text.
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}(?:[Tt]| +)[0-9]{1,2}:[0-9]{2}:[0-9]{2}"
                       r"(?:\.[0-9]*)?(?: *(?:Z|[-+][0-9]{1,2}(?::[0-9]{2})?))?")
# The lines of a Markdown page that this script knows. Any other line that may not be plain words stops it.
HEADING = re.compile(r"#{1,6}(?:[ \t]|$)")
RULE = re.compile(r"(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,}")
UNDERLINE = re.compile(r"=+|-+")  # under a line of words, it makes that line a heading
ENDS_WORDS = re.compile(r"[-*+][ \t]+[^ \t]|1[.)][ \t]+[^ \t]|>|`{3,}[^`]*$|~{3,}")  # a list, a quote, a block of code
# A list item once more, a row of a table, HTML, a picture, and a name for a link or a note.
NOT_WORDS = re.compile(r"(?:[*+]|\d+[.)])(?:[ \t]|$)|:?-+:?[ \t]*(?:\||$)|\||<[A-Za-z/!?]|\[?!\[|\[(?:\\.|[^\]\\])*(?:\]:|$)")


class IndexError_(Exception):
    """A folder or a file is not shaped the way this script knows. It stops; it does not guess."""


def one_line(text):
    """Text for one line of a message: a character that would break the line is shown as a code."""
    return NOT_ON_A_LINE.sub(lambda m: "\\u%04x" % ord(m.group()), text)


def is_link(path):
    return path.is_symlink() or getattr(os.path, "isjunction", lambda p: False)(str(path))


def dirs(root, area, prefix):
    """The real folders of one area. A link, or a name the other rules could never find, stops the build."""
    base = root / area
    if is_link(base) or not base.is_dir():
        raise IndexError_(f"there is no real {area}/ folder in {root}. Run this from the top of the repository")
    pattern, words = FOLDER_NAMES[area]
    found = []
    for p in sorted(base.glob(prefix + "*")):
        if not p.is_dir():
            continue
        if is_link(p):
            raise IndexError_(f"{area}/{p.name} is a link. This script lists real folders only")
        if not pattern.fullmatch(p.name):
            raise IndexError_(f"{area}/{p.name}: a folder name here is {words}")
        found.append(p)
    return found


def text_of(value, what, where, code=False):
    """A value that is printed in the index. One that is not text, or that would break a line, stops the build."""
    if not isinstance(value, str):
        raise IndexError_(f"{where}: {what} is not text")
    if not value.strip():
        raise IndexError_(f"{where}: {what} is empty")
    if NOT_ON_A_LINE.search(value):
        raise IndexError_(f"{where}: {what} holds a control character. The index holds each value on one line")
    if HALF_A_PAIR.search(value):
        raise IndexError_(f"{where}: {what} holds half of a two-part character, which a text file cannot hold")
    if code and ("`" in value or "|" in value):
        raise IndexError_(f"{where}: {what} holds a ` or a |, which the index cannot show in a name")
    return value


def need_file(folder, name, where):
    """Stop when a folder has no file with this very name. A Mac or Windows disk takes skill.md for SKILL.md; Linux does not."""
    here = os.listdir(str(folder))
    if name in here and (folder / name).is_file():
        return
    other = [n for n in here if n != name and n.lower() == name.lower()]
    raise IndexError_(f"{where}: no {name}. " + (f"Change the name of {other[0]} to {name}" if other
                                                 else "Add it, or remove the folder if it is a left-over"))


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and value == value and value not in (float("inf"), float("-inf"))


def shown(text):
    """Words from a file, for a line of the index. They are shown as the words they are, never as Markdown or HTML.

    A \\ goes before each character that Markdown would read as a mark: a code span, bold, a link, a table
    cell, an HTML tag. A _ inside a word and a < or & that starts no tag are left as they are.

    A cell makes no link at all. So a \\ also goes before the : of a web address (https\\://), before the
    dot of a www. that starts a word (www\\.), before each @ and before the first : of an emoji word (:smile:).
    """
    text = re.sub(r"[\\`*\[\]~|$@]", lambda m: "\\" + m.group(), text)
    text = re.sub(r"<(?=[A-Za-z/!?])", r"\\<", text)
    text = re.sub(r"&(?=#?[A-Za-z0-9]+;)", r"\\&", text)
    text = re.sub(r":(?=//|[A-Za-z0-9_+-]+:)", r"\\:", text)
    text = re.sub(r"(?<![A-Za-z0-9])(www)\.", r"\1\\.", text, flags=re.I)
    return re.sub(r"(?<![^\W_])_|_(?![^\W_])", r"\\_", text)


def not_read(where, text):
    return IndexError_(f"{where}: a quoted value this script does not read: {text[:60]}. "
                       "It reads one line. In double quotes, write \\\\ for a \\ and \\\" for a quote, and write "
                       "each other character as itself, not as a code such as \\xE9 or \\u2014")


def odd_value(where, text):
    return IndexError_(f"{where}: a value written in a way this script does not read: {text[:60]}. "
                       "Write it on one line, in double quotes, with \\\" for each quote inside it")


def before_note(text):
    """The text before a note. A note runs from a space and a # to the end of the line."""
    return text.split(" #", 1)[0].rstrip(" ")


def scalar(text, where):
    """One YAML value written on one line, as the text YAML reads. Any other way of writing it stops the build.

    A plain value must be one that every YAML reader takes as text, so a number or `yes` needs quotes.
    """
    text = text.strip(" ")
    if text[:1] == "'":
        m = re.fullmatch(r"'((?:[^']|'')*)'(?: +#.*)?", text)
        if m:
            return m.group(1).replace("''", "'")
    elif text[:1] == '"':
        m = re.fullmatch(r'"((?:[^"\\]|\\["\\/])*)"(?: +#.*)?', text)
        if m:
            return re.sub(r'\\(["\\/])', r"\1", m.group(1))
    elif not text:
        return None  # YAML reads nothing as no value, not as empty text
    else:
        plain = before_note(text)
        if plain[0] not in "&*![{#" and plain[:2] != "- " and reads_as_text(plain):
            return plain
        raise odd_value(where, text)
    raise not_read(where, text)


def reads_as_text(text):
    """A plain value that every YAML reader takes as text, and takes whole.

    It starts with a letter and is no word for yes, no or nothing. Or it holds a space and then a letter:
    no number and no date is written like that. A colon and a space inside it would make it a key.
    """
    if COLON.search(text) or TIMESTAMP.fullmatch(text):
        return False
    if text[0].isalpha():
        return text.lower() not in YAML_WORDS
    return re.search(r" [^\W\d_]", text) is not None


def split_key(text):
    """(the key as it is written, the text after the colon) for a `key: value` line. None for any other line."""
    if text[:1] in QUOTED:
        m = QUOTED[text[0]].match(text)
        after = text[m.end():].lstrip(" ") if m else ""
        return (m.group(), after[1:]) if COLON.match(after) else None
    m = COLON.search(text)
    if not m or " #" in text[:m.start()]:
        return None
    return text[:m.start()].rstrip(" "), text[m.end():]


def unknown(where, line):
    return IndexError_(f"{where}: a line this script does not know: {line[:60]}")


def key_value(line, where):
    """One `key: value` line: (the key as YAML reads it, the text after the colon). Any other line stops the build."""
    pair = split_key(line)
    if pair is None or pair[0][0] in "&*![{":
        raise unknown(where, line)
    return (scalar(pair[0], where) if pair[0][0] in QUOTED else pair[0]), pair[1]


def tab(where, line):
    return IndexError_(f"{where}: a tab outside quotes. YAML refuses that: {line[:60]}")


def value_end(value, where):
    """Where quoted text, or a list in [ ] or { }, ends. One that goes on to the next line stops the build.

    The lines after it would be a part of it, whatever they look like, so they must not be read as keys.
    A list also stops it when a quote, a # or another mark in it leaves any doubt about where it ends.
    """
    if value[0] in QUOTED:
        m = QUOTED[value[0]].match(value)
        if not m:
            raise not_read(where, value)
        return m.end()
    closers, at, fresh = [], 0, True  # fresh: a quote here opens quoted text
    while at < len(value):
        ch, after = value[at], value[at + 1:at + 2]
        if fresh and ch in QUOTED:
            m = QUOTED[ch].match(value, at)
            if not m:
                raise not_read(where, value)
            at = m.end()
            fresh = value[at:at + 1] == ":"  # {"key":"value"} needs no space
            at += fresh
            continue
        if ch in "\"'#\t" or (fresh and ch in "?!&"):
            raise IndexError_(f"{where}: a list in [ ] or {{ }} this script does not read: {value[:60]}. "
                              "Put each word in it in double quotes, or write one on each line, after `- `")
        if ch in "[{":
            closers.append("]" if ch == "[" else "}")
        elif ch in "]}":
            if closers.pop() != ch:
                raise odd_value(where, value)
            if not closers:
                return at + 1
        if ch != " ":
            fresh = ch in "[{," or (ch == ":" and after in " ,[]{}")
        at += 1
    raise IndexError_(f"{where}: a list in [ ] or {{ }} that does not end on its line. This script reads one line. "
                      "Write a list with one item on each line, after `- `")


def value_kind(value, where):
    """What the lines below a value may add to it. A value that YAML refuses, or that runs on, stops the build.

    "open": anything, for there is no value yet. "text": it is a block of text. "words": more plain words.
    "whole": nothing.
    """
    if not value or value[0] == "#":
        return "open"
    if BLOCK_OF_TEXT.fullmatch(value):
        return "text"
    if value[0] in QUOTED or value[0] in "[{":
        if before_note(value[value_end(value, where):]):
            raise odd_value(where, value)
        return "whole"
    plain = before_note(value)
    if "\t" in plain:
        raise tab(where, value)
    if COLON.search(plain):
        raise IndexError_(f"{where}: a value that holds a colon and then a space. YAML reads a key there and "
                          f"stops, so no YAML reader can load this file: {value[:60]}. Write the value in double quotes")
    if value[0] in NEVER_FIRST or plain in ("-", "?", "*", "&", "=") or plain[:2] in MARK_ALONE:
        raise odd_value(where, value)
    return "words" if plain == value and value[0] != "*" else "whole"


def yaml_lines(numbered, path):
    """The lines of a YAML text that hold a key, a list item or more of a value: (line number, how far in, the line).

    Empty lines, notes and the lines of a block of text (`key: |` or `key: >`) are left out. A line that YAML
    refuses, or that this script cannot be sure about, stops the build: a control character, a tab outside quotes,
    a second document, a value that `value_kind` stops on, a line that does not line up with the ones above it, and
    a line that is moved in under a value that is whole. Not checked: what a tag or a name to reuse stands for, the
    words inside a list in [ ] or { }, and what a value under a key that is not shown means (a day that is in no month).
    """
    levels = [[-1, "file", "open"]]  # the maps and lists around a line: [how far in, "key" or "item", the value_kind there]
    block, started = None, False  # block: [how far in the lines of a block of text are, True when that is known]
    for n, raw in numbered:
        line, where = raw.strip(" "), f"{path}:{n}"
        indent = len(raw) - len(raw.lstrip(" "))
        if NOT_ON_A_LINE.search(raw.replace("\t", " ")):  # some YAML readers end a line at one of these
            raise IndexError_(f"{where}: a control character, which this script does not read: {line[:60]}")
        if not line:
            if block and not block[1]:
                block[0] = max(block[0], indent)  # YAML counts the spaces of an empty line above the text too
            continue
        if block:
            block = [block[0] if block[1] else max(block[0], indent), True]
            if indent >= block[0]:
                continue  # a line of that block of text
            block = None
        if line[0] == "#":
            if levels[-1][2] == "words":
                levels[-1][2] = "whole"  # no words go on after a note
            continue
        while levels[-1][0] > indent:
            levels.pop()
        if line[0].isspace():  # YAML takes only a space as a blank here
            raise IndexError_(f"{where}: something that is not a space is used to indent. This script reads spaces")
        if indent == 0 and line[:4].rstrip() in ("---", "..."):
            if started or not DOCUMENT_MARK.fullmatch(line):
                raise IndexError_(f"{where}: a line that starts or ends a YAML document: {line[:60]}. This script reads one "
                                  "document. Only a --- on its own may stand above it")
            started = True
            continue
        started = True
        if levels[-1][0] < indent and levels[-1][2] == "words":  # more plain words for the value above
            words = before_note(line)
            if "\t" in words:
                raise tab(where, line)
            if COLON.search(words):
                raise IndexError_(f"{where}: a key moved in under a value. YAML refuses that: {line[:60]}")
            levels[-1][2] = "words" if words == line else "whole"
            yield n, indent, line
            continue
        at, rest, pair = indent, line, None
        while rest and rest[0] != "#" and not pair:
            item = rest == "-" or rest[:2] == "- "
            pair = None if item or rest[0] in "[{" else split_key(rest)
            if not item and not pair:
                break
            if pair and (pair[0] in ("", "<<") or pair[0][0] in NEVER_FIRST or pair[0][:2] in MARK_ALONE or len(pair[0]) > 1000):
                raise unknown(where, line)
            if pair and "\t" in pair[0] and pair[0][0] not in QUOTED:
                raise tab(where, line)
            if pair and levels[-1][:2] == [at, "item"]:
                levels.pop()  # a list that stands right under its key ends here
            kind = "item" if item else "key"
            if levels[-1][:2] != [at, kind]:
                if levels[-1][2] != "open":
                    raise IndexError_(f"{where}: this line and the ones above it do not line up. YAML refuses that: {line[:60]}")
                levels[-1][2] = "whole"
                levels.append([at, kind, "open"])
            levels[-1][2] = "open"
            value = (rest[1:] if item else pair[1]).lstrip(" ")
            at, rest = at + len(rest) - len(value), value
        if rest and rest[0] != "#" and (at <= levels[-1][0] or levels[-1][2] != "open"):
            raise unknown(where, line)
        while NODE_MARK.match(rest):
            rest = rest[NODE_MARK.match(rest).end():]
        kind = value_kind(rest, where)
        if kind == "text":
            sure = BLOCK_OF_TEXT.fullmatch(rest).group(1) or BLOCK_OF_TEXT.fullmatch(rest).group(2)
            block = [levels[-1][0] + int(sure or 1), bool(sure)]
        levels[-1][2] = "whole" if kind == "text" else kind
        yield n, indent, line


def lines_of(path):
    """The lines of a text file. Only a real line end splits them, so an odd character stays where a check sees it."""
    text = path.read_text(encoding="utf-8")
    return text[text[:1] == "\ufeff":].split("\n")  # a byte order mark at the top is no part of the first line


def ended(text):
    """Words with a full stop after them, unless they end in one, or in a !, a ? or three dots in one character."""
    return text if text.endswith((".", "!", "?", "\u2026")) else text + "."


def first_sentence(text):
    """The first sentence of a paragraph, on one line."""
    one = " ".join(text.split())
    # A full stop ends it, unless it follows one capital letter on its own (an initial, as in "U.S.") or another stop.
    m = re.search(r"(?<=[^\s.])(?<![ .(][A-Z])(?<!^[A-Z])\.(?=\s|$)", one)
    out = one[: m.end()] if m else one
    return ended(out.rstrip(":").rstrip())


def first_paragraph(path):
    """The first paragraph of a Markdown page: the lines of plain words under its title.

    Only headings, rules and empty lines may stand above it. Anything else that comes first stops the build: a
    list, a table, code, HTML, a picture, front matter. So does a line in it that may not be plain words.
    """
    words = []
    for n, raw in enumerate(lines_of(path), 1):
        line, deep = raw.strip(" \t"), raw.expandtabs(4)[:4] == "    "
        if not line:
            if words:
                break
            continue
        if words and deep:
            odd = False  # moved in this far, a line can only go on with the words above it
        elif words and UNDERLINE.fullmatch(line):
            words = []  # the words above this line are a heading
            continue
        elif not deep and (HEADING.match(line) or RULE.fullmatch(line) and (n, line) != (1, "---")):
            if words:
                break
            continue
        elif words and ENDS_WORDS.match(line):
            break
        else:
            odd = deep or ENDS_WORDS.match(line) or NOT_WORDS.match(line)
        if odd or "<!--" in line or line[-1] == "\\" or NOT_ON_A_LINE.search(line.replace("\t", " ")):
            raise IndexError_(f"{path}:{n}: a line this script does not read: {line[:60]}. It reads the title and then "
                              "one paragraph of plain words. Put that first, with an empty line after it")
        words.append(line)
    text = " ".join(words)
    if not re.search(r"[^\W_]", text):
        raise IndexError_(f"{path}: no plain paragraph to take a summary from")
    return text


def front_matter(path):
    """The description between the two `---` lines at the top of a Markdown file: {"description": text} or {}."""
    lines = lines_of(path)
    if lines[0].rstrip() != "---":
        raise IndexError_(f"{path}: no front matter")
    ends = [n for n, line in enumerate(lines[1:], 1) if line.rstrip() == "---"]
    if not ends:
        raise IndexError_(f"{path}: front matter is not closed")
    out, last, base = {}, None, None
    for n, indent, line in yaml_lines(enumerate(lines[1:ends[0]], 2), path):
        where = f"{path}:{n}"
        base = indent if base is None else base  # YAML lets every key be moved in by the same number of spaces
        if indent > base or line == "-" or line.startswith("- "):  # it belongs to the key above
            if last == "description":
                raise IndexError_(f"{where}: description runs over more than one line. This script reads one line")
            continue
        last, value = key_value(line, where)
        if last == "description":
            if last in out:
                raise IndexError_(f"{where}: description is there twice")
            out[last] = scalar(value, where)
    return out


def one_name(where, sub, line):
    return IndexError_(f"{where}: needs.{sub} is written in a way this script does not read: {line[:60]}. "
                       "Write one name on each line, after `- `")


def effect_fields(path):
    """The few fields this index shows, read from effect.yaml without a YAML package.

    Known shape only: top-level `key: value` lines, each on one line, and `needs:` with `tools:`
    and `providers:` lists under it. Any other way of writing those stops the build.
    """
    out = {"tools": [], "providers": []}
    section, sub, key_indent, keys_seen, seen = None, None, None, 0, set()
    item_indent = None  # how far in the names of the list being read are: a line moved in more goes on with a name
    for n, indent, line in yaml_lines(enumerate(lines_of(path), 1), path):
        where = f"{path}:{n}"
        if indent == 0:
            if line == "-" or line.startswith("- "):
                if section == "needs" or section in EFFECT_KEYS:
                    raise IndexError_(f"{where}: {section} holds a list this script does not read")
                continue  # a list under a key this index does not show
            (section, value), sub, key_indent, keys_seen = key_value(line, where), None, None, 0
            if section == "needs" or section in EFFECT_KEYS:
                if section in seen:
                    raise IndexError_(f"{where}: {section} is there twice")
                seen.add(section)
            if section in EFFECT_KEYS:
                out[section] = scalar(value, where)
            elif section == "needs" and before_note(value).replace(" ", "") not in ("", "{}"):
                raise IndexError_(f"{where}: needs is written on one line. This script reads the lines under needs:")
            continue
        if section in EFFECT_KEYS:
            raise IndexError_(f"{where}: {section} runs over more than one line. This script reads one line")
        if section != "needs":
            continue
        if key_indent is None:
            key_indent = indent
        if line == "-" or line.startswith("- "):
            if not keys_seen:
                raise IndexError_(f"{where}: needs holds a list. This script reads tools: and providers: under it")
            if sub:
                item_indent = indent if item_indent is None else item_indent
                item = None if indent != item_indent or split_key(line[1:].strip(" ")) else scalar(line[1:], where)
                if not item:
                    raise one_name(where, sub, line)
                out[sub].append(item)
        elif indent == key_indent:
            key, value = key_value(line, where)
            sub, keys_seen = (key if key in {"tools", "providers"} else None), keys_seen + 1
            if sub and "needs." + sub in seen:
                raise IndexError_(f"{where}: needs.{sub} is there twice")
            seen.add("needs." + str(sub))
            item_indent = None
            if sub and before_note(value).replace(" ", "") not in ("", "[]"):
                raise one_name(where, sub, line)
        elif sub:
            raise one_name(where, sub, line)
    for key in ("id", "label", "summary"):
        if not out.get(key):
            raise IndexError_(f"{path}: no {key}")
    return out


def texts(folder):
    """The text of each of a recipe's own files. Sample runs, tests, dot-folders and what tools leave behind are not read.

    A file that holds a NUL byte is not text.
    """
    for f in sorted(folder.rglob("*")):
        parts = f.relative_to(folder).parts
        inside = parts[:-1]
        if inside and inside[0] in NOT_READ_AT_TOP:
            continue
        if any(p in NOT_READ or p.startswith(".") or p.endswith(".egg-info") for p in inside):
            continue
        if f.is_file() and not parts[-1].startswith("."):
            data = f.read_bytes()
            if b"\0" not in data:
                yield data.decode("utf-8", errors="replace")


def listed(value, what, folder):
    """A list from a manifest, or a stop: this script does not guess at another shape."""
    if not isinstance(value, list):
        raise IndexError_(f"{folder.name}: manifest.json {what} is not a list")
    return value


def load_json(text):
    def refuse(name):
        raise ValueError(f"{name} is not a JSON number")

    def whole(digits):
        if len(digits) > 4000:  # Python gives up near here, and not on every version
            raise ValueError("it holds a whole number with more than 4000 digits")
        return int(digits)
    return json.loads(text, parse_constant=refuse, parse_int=whole)


def step_words(n, step):
    return f"step {n}" + (f" ({step['id'][:60]})" if isinstance(step.get("id"), str) else "")


def only_known(value, what, folder, place=None):
    odd = sorted(set(value) - MANIFEST_KEYS[what])
    if odd:
        raise IndexError_(f"{folder.name}: manifest.json {place or what} has a key this script does not know: {odd[0][:60]}. "
                          "Correct the key. One that is new in CFW goes into MANIFEST_KEYS here")


def load_manifest(folder):
    need_file(folder, "manifest.json", f"recipes/{folder.name}")
    try:
        m = load_json((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as err:
        raise IndexError_(f"{folder.name}: manifest.json cannot be read: {str(err)[:200]}")
    if not isinstance(m, dict) or not isinstance(m.get("steps"), list) or not isinstance(m.get("inputs"), list):
        raise IndexError_(f"{folder.name}: manifest.json has no steps or inputs list")
    if not all(isinstance(s, dict) for s in m["steps"]):
        raise IndexError_(f"{folder.name}: manifest.json has a step that is not an object")
    if not all(isinstance(i, dict) and isinstance(i.get("id"), str) for i in m["inputs"]):
        raise IndexError_(f"{folder.name}: manifest.json has an input with no id")
    only_known(m, "manifest", folder, "at the top")
    for key in ("needs", "deliverable"):
        if not isinstance(m.get(key, {}), dict):
            raise IndexError_(f"{folder.name}: manifest.json {key} is not an object")
        only_known(m.get(key, {}), key, folder)
    for one in m["inputs"]:
        only_known(one, "input", folder, f"input {one['id'][:60]}")
    for n, step in enumerate(m["steps"], 1):
        uses, place = step.get("uses"), step_words(n, step)
        only_known(step, "step", folder, place)
        if isinstance(uses, dict):
            only_known(uses, "uses", folder, place + " uses")
        elif not (uses is None or (isinstance(uses, list) and all(isinstance(u, str) for u in uses))):
            raise IndexError_(f"{folder.name}: manifest.json {place} uses is not a list of names, "
                              f"or an object with {', '.join(sorted(MANIFEST_KEYS['uses']))}")
        if step.get("runsOn") not in (None, "computer", "server"):
            raise IndexError_(f"{folder.name}: manifest.json {place} runsOn is not computer or server")
    return m


def blocks_used(pages, manifest, block_names):
    """Blocks a recipe uses: the ones its files point at by path, and the ones a step lists."""
    found = set()
    for text in pages:
        found.update(BLOCK_REF.findall(text))
    for step in manifest["steps"]:
        found.update(step.get("uses") or ())
    return sorted(found & set(block_names))


def effects_used(pages, manifest, effect_names, folder):
    """Effects a recipe names: the ones its manifest lists, and the ones its files name."""
    found = {text_of(e, "a name in effects", folder.name) for e in listed(manifest.get("effects", []), "effects", folder)}
    for name in sorted(found - set(effect_names)):
        raise IndexError_(f"{folder.name}: manifest.json effects lists {name[:60]}, which is not an effect of this repository")
    for text in pages:
        found.update(EFFECT_NAME.findall(text))
    return sorted(found & set(effect_names))


def deliverable_words(d, where):
    parts = [shown(text_of(d.get("kind"), "deliverable.kind", where))]
    if d.get("aspect") is not None:
        parts.append(shown(text_of(d["aspect"], "deliverable.aspect", where)))
    size = [d.get("width"), d.get("height")]
    if size != [None, None]:
        if not all(type(v) is int and v > 0 for v in size):
            raise IndexError_(f"{where}: deliverable.width and height are not two whole numbers")
        parts.append(f"{size[0]}x{size[1]}")
    dur = d.get("durationSec")
    if dur is not None:
        if not (isinstance(dur, dict) and number(dur.get("min")) and number(dur.get("max")) and dur["min"] <= dur["max"]):
            raise IndexError_(f"{where}: deliverable.durationSec is not a min number and a max number that is not lower")
        parts.append(f"{dur['min']} to {dur['max']} seconds")
    return ", ".join(parts)


def required(one_input, where):
    value = one_input.get("required", False)
    if not isinstance(value, bool):
        raise IndexError_(f"{where}: input {one_input['id'][:60]}: required is not true or false")
    return value


def recipe_entry(folder, block_names, effect_names):
    m = load_manifest(folder)
    where = f"recipes/{folder.name}"
    if m.get("recipe") != folder.name:
        raise IndexError_(f"{folder.name}: manifest.json names {m.get('recipe')!r}")
    need_file(folder, "SKILL.md", where)
    needs = m.get("needs", {})
    providers = [text_of(p, "a name in needs.providers", where, code=True)
                 for p in listed(needs.get("providers", []), "needs.providers", folder)]
    tools = [text_of(t, "a name in needs.tools", where, code=True)
             for t in listed(needs.get("tools", []), "needs.tools", folder)]
    optional, step_tools = [], set()
    for n, step in enumerate(m["steps"], 1):
        uses, place = step.get("uses"), step_words(n, step)
        if not isinstance(uses, dict):  # an older shape: a list of blocks and effects. Or nothing
            for name in uses or ():
                if name not in block_names and name not in effect_names:
                    raise IndexError_(f"{folder.name}: manifest.json {place} lists {name[:60]} in uses, which is not a "
                                      "block or an effect of this repository. A tool goes in an object: {\"tools\": [...]}")
            uses = {}
        step_tools.update(text_of(t, "a name in a step's tools", where, code=True)
                          for t in listed(uses.get("tools", []), place + " uses.tools", folder))
        for group in listed(uses.get("providers", []), place + " uses.providers", folder):
            providers.extend(text_of(p, "a name in a step's providers", where, code=True)
                             for p in (group if isinstance(group, list) else [group]))
        optional.extend(text_of(p, "a name in a step's optionalProviders", where, code=True)
                        for p in listed(uses.get("optionalProviders", []), place + " uses.optionalProviders", folder))
    providers = sorted(set(providers))
    optional = sorted(set(optional) - set(providers))
    every = step_tools.union(tools)
    tools = list(dict.fromkeys(tools))
    # A step's plain name adds nothing to `node>=22`. Another version of it does.
    tools += [t for t in sorted(step_tools - set(tools)) if not any(o.startswith(t + ">=") for o in every)]
    deliverable, pages = m.get("deliverable", {}), list(texts(folder))
    makes = (front_matter(folder / "SKILL.md").get("description") or "").strip() or first_paragraph(folder / "README.md")
    return {
        "name": folder.name,
        "label": text_of(m.get("label"), "label", where).strip(),
        "makes": first_sentence(makes),
        "deliverable": deliverable_words(deliverable, where),
        "brand_kind": deliverable.get("kind") in BRAND_KINDS,
        "inputs": [(text_of(i["id"], "an input id", where, code=True), required(i, where)) for i in m.get("inputs", [])],
        "blocks": blocks_used(pages, m, block_names),
        "effects": effects_used(pages, m, effect_names, folder),
        "tools": tools,
        "providers": providers,
        "optional": optional,
        "steps": len(m.get("steps", [])),
        "server_steps": [text_of(s.get("id"), "a step id", where, code=True)
                         for s in m.get("steps", []) if s.get("runsOn") == "server"],
    }


def code(items):
    return ", ".join(f"`{i}`" for i in items) if items else "none"


def build(root=ROOT):
    blocks = dirs(root, "blocks", "b-")
    effects = dirs(root, "effects", "e-")
    recipes = dirs(root, "recipes", "r-")
    block_names = {b.name for b in blocks}
    effect_names = {e.name for e in effects}
    for area, folders, page in (("blocks", blocks, "README.md"), ("effects", effects, "effect.yaml")):
        for folder in folders:
            for needed in (page, "SKILL.md"):
                need_file(folder, needed, f"{area}/{folder.name}")
    entries = [recipe_entry(r, block_names, effect_names) for r in recipes]
    used_by = {}
    for e in entries:
        for n in e["blocks"] + e["effects"]:
            used_by.setdefault(n, []).append(e["name"])

    out = [
        "# CFW Studio index",
        "",
        "Every recipe, block and effect in this repository, in one place.",
        "",
        "This file is built from the folders by `python3 tools/build_index.py`. Do not edit it by hand.",
        "To check that it still matches the folders, run `python3 tools/build_index.py --check`.",
        "",
        f"Counts: {len(entries)} recipes, {len(blocks)} blocks, {len(effects)} effects.",
        "",
        "```text",
        "pick a recipe --> read its SKILL.md, manifest.json and steps/ --> read its blocks and effects",
        "      --> copy and change it --> pack it as a my- recipe --> save it with the CFW tools",
        "```",
        "",
        "## How to use this list",
        "",
        "First see what the brand already has: call `list_my_recipes`. If one of its locked `my-` recipes fits, use that.",
        "If only a draft fits, try that draft first: `AGENTS.md` says how under \"Try, change, then lock in\".",
        "",
        "1. Pick a recipe below by what it makes.",
        "2. Keep the 40-character commit you read this repository at: the pack command needs it. Then read the",
        "   recipe's `SKILL.md`, then its `manifest.json`, then each file under `steps/`. They say what to ask for",
        "   and what each step does.",
        "3. Read each block and effect the recipe uses, starting with its `SKILL.md`. Read code before you run it.",
        "4. To make your brand's own recipe, work on a copy outside this repository. Start from the recipe's",
        "   `manifest.json` and change what you need. Keep the Facts rule in every step that writes text, add a",
        "   `LEARNINGS.md` and leave `recipe.yaml` out: `AGENTS.md` says how under \"Read\" and \"Build\".",
        "5. Ask CFW for the next version label. Then `tools/pack_recipe.py` copies your recipe, its blocks and its",
        "   effects into one new folder and checks the save rules it can see. `AGENTS.md` has the full pack command.",
        "6. Save it with the CFW tools. `AGENTS.md` has the steps in order.",
        "",
        "This list says what exists and what each one needs. `AGENTS.md` and the CFW bot guide say how to work.",
        "",
        "A template teaches. It never runs for a brand. The recipe your bot saves in CFW Social is what runs.",
        "",
        "## Recipes",
        "",
        "Blocks are the ones a recipe's files point at by path (`../../blocks/b-<name>/`) or a step lists.",
        "Effects are the ones its manifest lists or its files name. A file can name an effect only as an example,",
        "so read the step before you count on it. Not read for either line: folders named `test`, `tests` or `node_modules`,",
        "and `examples/`, `work/`, `saves/`, `build/` and `dist/` at the top of a recipe.",
        "Tools and paid providers are the ones the manifest lists, for the recipe or for one of its steps.",
        "\"Required\" inputs must be given; the rest are optional.",
        "",
    ]
    for e in entries:
        inputs = ", ".join(f"`{i}`" + (" (required)" if req else "") for i, req in e["inputs"]) or "none"
        paid = code(e["providers"]) + (f"; optional: {code(e['optional'])}" if e["optional"] else "")
        out += [
            f"### {e['name']}",
            "",
            f"- Makes: {shown(e['makes'])}",
            f"- Output: {e['deliverable']}. Label: {shown(ended(e['label']))}"
            + ("" if e["brand_kind"] else " A brand's own recipe must make an image or a video."),
            f"- Inputs: {inputs}",
            f"- Blocks: {code(e['blocks'])}",
            f"- Effects: {code(e['effects'])}",
            f"- Tools: {code(e['tools'])}",
            f"- Paid providers: {paid}",
            f"- Steps: {e['steps']}"
            + (f". Steps that run on the CFW server: {code(e['server_steps'])}. A brand's own recipe may not keep them." if e["server_steps"] else ""),
            f"- Read first: `recipes/{e['name']}/SKILL.md`, then `recipes/{e['name']}/manifest.json`",
            "",
        ]
    out += ["## Blocks", "", "| Block | What it does | Used by | Read first |", "|---|---|---|---|"]
    for b in blocks:
        does = first_sentence(first_paragraph(b / "README.md"))
        out.append(f"| `{b.name}` | {shown(does)} | {code(used_by.get(b.name, []))} | `blocks/{b.name}/SKILL.md` |")
    out += ["", "## Effects", "",
            "\"Named by\" lists the recipes whose manifest or files name the effect. A file can name one only as an example.",
            "",
            "| Effect | Name | What it does | Needs | Named by | Read first |", "|---|---|---|---|---|---|"]
    for fx in effects:
        where = f"effects/{fx.name}"
        f = effect_fields(fx / "effect.yaml")
        if f["id"] != fx.name:
            raise IndexError_(f"{fx.name}: effect.yaml names {f['id']!r}")
        tools = [text_of(t, "a name in needs.tools", where, code=True) for t in f["tools"]]
        paid = [text_of(p, "a name in needs.providers", where, code=True) for p in f["providers"]]
        needs = code(tools) + (f"; paid: {code(paid)}" if paid else "")
        shared = "" if f.get("engine") == "standalone" else " Uses the shared `effects/fx` package."
        label, summary = text_of(f["label"], "label", where), text_of(f["summary"], "summary", where)
        out.append(f"| `{fx.name}` | {shown(label)} | {shown(summary)}{shared} | {needs} | {code(used_by.get(fx.name, []))} | `effects/{fx.name}/SKILL.md` |")
    return "\n".join(out) + "\n"


def write_whole(target, data):
    """Write a new file beside the old one, then put it in its place. So a full disk never leaves half a file."""
    fresh = target.with_name(f".{target.name}.{os.getpid()}.new")
    handle = open(str(fresh), "xb")
    try:
        with handle:
            handle.write(data)
        os.replace(str(fresh), str(target))
    except BaseException:
        os.remove(str(fresh))
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build INDEX.md from the recipe, block and effect folders.")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if INDEX.md is old")
    ap.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        text = build(args.root)
        data = text.encode("utf-8")  # before INDEX.md is opened: a stop must leave the old index as it is
        target = args.root / INDEX_NAME
        if is_link(target):
            raise IndexError_(f"{INDEX_NAME} is a link. This script reads and writes a real file only")
        if os.path.lexists(str(target)) and not target.is_file():
            raise IndexError_(f"{INDEX_NAME} is not a plain file")
        if args.check:
            try:
                current = target.read_text(encoding="utf-8") if target.is_file() else None
            except UnicodeDecodeError:
                current = None  # not text, so it is not the index this script builds
            if current != text:
                print(f"{INDEX_NAME} is old. Run: python3 tools/build_index.py", file=sys.stderr)
                return 1
            print(f"{INDEX_NAME} is up to date.")
            return 0
        write_whole(target, data)
        print(f"wrote {INDEX_NAME}")
        return 0
    except IndexError_ as err:
        print(f"build_index: stopped: {one_line(str(err))}", file=sys.stderr)
    except OSError as err:
        print(f"build_index: stopped: a file could not be read or written "
              f"({type(err).__name__}: {one_line(str(err))[:200]})", file=sys.stderr)
    except Exception as err:  # never exit 1 for this: 1 means "old". An error no rule above names ends here
        print(f"build_index: stopped: a file or folder is not in a shape this script knows "
              f"({type(err).__name__}: {one_line(str(err))[:200]})", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
