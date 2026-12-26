#!/usr/bin/env python3
"""Pack a recipe as a brand's own recipe, ready for the CFW save tools.

    python3 tools/pack_recipe.py recipes/r-carousel --name my-carousel --version 1 --out ../my-carousel
    python3 tools/pack_recipe.py --check ../my-carousel

Pack copies the recipe folder, the blocks and effects it uses and the shared effects code into
one new folder. It changes the paths that pointed at this repository so they point inside that
folder, sets the name and version in manifest.json, checks CFW's save rules and prints each
file's hash. Check does the last two again, after you change a packed folder.

Standard library only. It reads and copies files. It runs no recipe code, runs no command and
uses no network. It does not guess. Each ".." part of a path in the recipe's own files is
changed, shown to be safe, counted in the report, or it stops the script.

Changed, when what the path points at is copied:
  ../../blocks and ../../effects   at the start of a path they become ./blocks and ./effects:
                                   to node, npm and pip a name with no ./ is a package. After
                                   RECIPE_DIR/, and in manifest.json, they become blocks and
                                   effects
  a Markdown link that goes from the page's own folder to blocks/ or effects/
  $RECIPE_DIR/../..                when a Markdown page only names it: alone in a code span, or
                                   in a sentence with no command around it. The report lists
                                   each one
  os.path.join(HERE, "..", "..", "..", "blocks")
                                   in a .py file, on one line, when HERE is a folder inside the
                                   recipe that the file finds from __file__, and the ".." parts
                                   reach the top of this repository
Left as it is:
  a path that walks up from the file's own folder and stays inside the recipe folder
  an import or require of a file inside the recipe folder, in JavaScript or in a web page
  an address on another computer (http, https, ws, ftp, sftp, ssh, git, rsync, s3 or gs)
  a test such as startswith("..") or ".." in parts, and ".." as the text between two tags
Left and counted in the report:
  a Markdown link to a page of this repository
  words in a Python comment or docstring
  a line of Python that takes one step up a folder from a path this script cannot follow
  a line that goes up a folder in a way this script does not follow: dirname in a shell script or
  in JavaScript, .parent in code that a page or a string holds, Split-Path, %~dp1, $(dir ...),
  ${NAME%/*}, the text of a path cut at its folder marks, or git's --show-toplevel in the words
  of a page. The report names each of these lines, so read them
Any other ".." stops it. So do these:
  a path to the top of this repository in a script, after "=", or in the code of a Markdown
  page: a fenced block, a line moved in by four spaces or a tab, <pre> or <code>, or a code
  span that holds more than the path
  a ".." glued to a command or an option (cd.., -xzC..), or inside a sed or perl pattern
  an import that reaches above the recipe folder
  code that walks up out of blocks/ or effects/
  `pardir`, `.parents` without a plain number (a test with `in` is fine), a step up that is
  picked by its name in a string (getattr(os.path, "dirname")), and `dirname` kept as a value
  the text of a path from __file__ that is cut (a slice, split, partition, re.sub), and its
  `.parts` in any way but one name, [:-1], [1:], len(...) or `in`. A cut that takes off only the
  end of the file's name, or keeps only one name or the first letters ([:60]), is fine
  git rev-parse --show-toplevel in code, which names whatever repository the pack is in
  Python that may walk up out of the recipe folder on a path this script cannot follow
  a file of the recipe that is text but is not UTF-8

It reads text and never runs code. A Python file (.py, .pyw or a first line that starts Python)
is read with Python's own parser, so a path that starts at __file__ is followed step by step:
through dirname, join, split(...)[0], abspath, realpath, normpath, Path(...), .parent,
.parents[n], .parts[:-n], .resolve(), .absolute(), .joinpath(...), .with_name(...),
.with_stem(...), .with_suffix(...), the / operator, a name that is only ever set to one such
path, and a second name for os.path or for one of its functions. Where a path
cannot be followed like that, the script still counts the folders the code walks up: through
names, attributes, lists, loops and the file's own functions, also when a function is kept
under another name or handed to a call. A path it knows nothing about, such as one given when
the code runs, is taken to be a file inside the recipe folder. So one step up from it is let
through and counted, and two steps stop the script. Other files are read as plain text.

It cannot see a path that code builds another way: from the environment, in another file, by
cutting up a string it does not know to be a path, from a variable in a shell or JavaScript
file, with a name that is made when the code runs, or in a special method such as __truediv__.
So try the draft before you lock it in.

It copies the blocks and effects that the files name. One that a variable or a pattern picks,
and a path to the whole blocks/ or effects/ folder, copy nothing more: the report names the
line, and --block, --effect or --all-effects adds what is missing. Read the code you pack.

Exit 0: ready. Exit 1: written or checked, but CFW would refuse the manifest or, for --check,
a file (the list says why). Exit 2: stopped before anything was written: a path it does not
know, a text file it cannot read, a manifest.json with no recipe or recipeVersion, a file CFW
never stores, a file that holds what looks like a key, a file that is too big, or a bad
command. A disk error while writing also exits 2; it says so, and --out may then be partly
written.

The rules here were matched to CFW Social on 2026-12-26. CFW is the judge: its
`check_recipe_save` and `save_recipe_draft` tools have the last word.
"""
import argparse
import ast
import hashlib
import io
import json
import math
import os
import re
import stat
import sys
import tokenize
import unicodedata
import warnings
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# CFW's rules for a brand's own recipe
# ---------------------------------------------------------------------------

RECIPE_NAME = re.compile(r"my-[a-z0-9][a-z0-9-]{1,60}")
VERSION_LABEL = re.compile(r"[1-9][0-9]{0,5}")
COMMIT = re.compile(r"[0-9a-f]{40}")
TEMPLATE_NAME = re.compile(r"[a-z0-9][a-z0-9._/-]{0,119}")
USES_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,99}")
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 500
MAX_TREE_BYTES = 15 * 1024 * 1024
MAX_PATH_CHARS = 300
MAX_JSON_DEPTH = 64
MAX_WALK = 5000  # a folder with more files than this is not a recipe; CFW's own limit is checked later
MAX_READ_DEPTH = 500  # JSON nested deeper than this is not read at all
MODE_PLAIN, MODE_EXEC = 0o644, 0o755
RESERVED_SEGMENTS = ("brand-overrides", ".git")
FORBIDDEN_SEGMENTS = frozenset((
    ".claude", ".codex", ".grok", ".cursor", ".agents", ".gemini", ".windsurf",
    ".github", ".vscode", ".ssh", ".aws", ".continue",
))
# CFW's patterns are JavaScript, where "." also stops at a carriage return, U+2028 and U+2029.
_JS_ANY = r"[^\n\r\u2028\u2029]*"
FORBIDDEN_NAMES = tuple(re.compile(p.replace(".*", _JS_ANY)) for p in (
    r"\.env", r"\.env\..*", r".*\.pem", r".*\.key", r".*\.p12", r"id_rsa.*", r"id_ed25519.*",
    r"\.npmrc", r"\.netrc", r"credentials.*\.json", r"\.mcp\.json", r"claude\.md", r"agents\.md",
    r"\.envrc", r"\.bashrc", r"\.zshrc", r"\.profile", r"\.bash_profile", r"\.zprofile",
    r"claude\.local\.md", r"agents\.override\.md", r"gemini\.md", r"\.cursorrules", r"\.clinerules",
    r"opencode\.json", r"\.zshenv", r"\.zlogin", r"\.bash_login", r"\.bash_aliases", r"\.gitconfig",
    r"\.yarnrc", r"\.pypirc", r"\.git-credentials", r"profile\.ps1", r"\.windsurfrules",
    r"\.yarnrc\.yml", r"\.pnpmfile\.cjs", r"microsoft\.powershell_profile\.ps1", r"\.claude\.json",
    r"\.curlrc", r"\.wgetrc", r"\.cshrc", r"\.xprofile", r"pip\.conf",
))
INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
CONTROL = re.compile("[\u0001-\u001f\u007f]")

SNAKE = re.compile(r"[a-z][a-z0-9_]*")
RECIPE_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
ASPECT = re.compile(r"[1-9][0-9]*:[1-9][0-9]*")
TOOL = re.compile(r"[a-z0-9][a-z0-9._-]*(>=[0-9][0-9.]*)?")
PROVIDER = re.compile(r"[a-z][a-z0-9-]*")
ENGINES = ("codex", "claude-code", "api-key")
INPUT_KINDS = ("video", "audio", "image", "link", "text", "choice")
ORIENTATIONS = ("portrait", "landscape", "square", "any")
OUTPUT_ROLES = ("deliverable", "poster", "captions")
POST_KINDS = {"image": "image or carousel", "video": "reel or longform"}

# ---------------------------------------------------------------------------
# What is copied, and what is left out
# ---------------------------------------------------------------------------

# Left out when packing, at any depth, as CFW's own packer does: test folders are for the
# people who build a template, and the rest is what tools leave behind.
LEFT_OUT_NAMES = frozenset((
    "test", "tests", "__pycache__", ".pytest_cache", "node_modules", ".venv", ".git", ".DS_Store", "Thumbs.db",
))
LEFT_OUT_SUFFIXES = (".pyc", ".pyo")
# What tools leave behind. Pack does not report these, and --check does not list them.
JUNK_NAMES = frozenset(("__pycache__", ".pytest_cache", ".DS_Store", "Thumbs.db"))
# --check does not list these. CFW stores none of them. Anything else in the folder is listed.
NOT_LISTED = JUNK_NAMES | frozenset((".git",))
# The shared effects code and files, copied whenever a recipe uses an effect or reaches into effects/.
SHARED_EFFECTS = ("fx", "presets", "scripts", "requirements.txt", "README.md", "LICENSE")

BLOCK_REF = re.compile(r"\.\./\.\./blocks/(b-[A-Za-z0-9_-]+)")  # the same rule as tools/build_index.py
BLOCK_VAR = re.compile(r"BLOCKS_DIR[}\"']?/(b-[A-Za-z0-9_-]+)")
# A block can also be named with no path this script knows: "$TOP/blocks/b-x", or join(BLOCKS, "b-x").
# In a Markdown page such a name counts only right after a / or a \, so words about a block copy nothing.
BLOCK_WORD = re.compile(r"(?<![A-Za-z0-9_-])(b-[A-Za-z0-9_-]+)(?![A-Za-z0-9_-])")
BLOCK_PATH = re.compile(r"[/\\](b-[A-Za-z0-9_-]+)(?![A-Za-z0-9_-])")
UP_TOKEN = r"""(?:"\.\."|'\.\.')"""
# How a file inside a block names another block: ../../blocks/b-x, $BLOCKS_DIR/b-x, ../b-x or "..", "b-x".
BLOCK_NEAR = re.compile(r"(?:\.\./\.\./blocks/|BLOCKS_DIR[}\"']?/|(?<![A-Za-z0-9_.-])(?<!\.\./)\.\./|"
                        + UP_TOKEN + r"""\s*,\s*["'])(b-[A-Za-z0-9_-]+)""")
EFFECT_NAME = re.compile(r"(?<![A-Za-z0-9_-])(e-[a-z0-9]+(?:-[a-z0-9]+)*)(?![A-Za-z0-9_-])")
EFFECTS_REF = re.compile(r"\.\./\.\./effects(?![A-Za-z0-9_-])")
EFFECTS_JOIN = re.compile(UP_TOKEN + r"""\s*,\s*["']effects["']""")

# One or more ".." path parts in a row, as ../.. or ..\.. ; %~dp0.. is how a Windows batch file says "above me",
# -I.. is a short option with a path glued on, and cd.. is how cmd.exe and PowerShell go one folder up.
UP_RUN = re.compile(r"(?:(?<![A-Za-z0-9_.])|(?<=%~dp[0-9])|(?<=[^A-Za-z0-9_.-]-[A-Za-z])"
                    r"|(?<=(?<![A-Za-z0-9_.-])[Cc][Dd])|(?<=(?<![A-Za-z0-9_.-])[Cc][Hh][Dd][Ii][Rr])"
                    r"|(?<=(?<![A-Za-z0-9_.-])[Pp][Uu][Ss][Hh][Dd]))"
                    r"\.\.(?:[/\\]+\.\.)*(?![A-Za-z0-9_.])")
# A ".." glued to two or more short options (tar -xzC..), and in a batch file to a command (dir.., type..\x).
GLUED_OPTION = re.compile(r"(?<![A-Za-z0-9_.-])-[A-Za-z]{2,}\.\.(?![A-Za-z0-9_.])")
GLUED_COMMAND = re.compile(r"(?<![A-Za-z0-9_.$%-])(?:dir|type|copy|xcopy|move|del|erase|md|mkdir|rd|rmdir|ren|start"
                           r"|call)\.\.(?![A-Za-z0-9_.])", re.IGNORECASE)
QUOTED_UP = re.compile(r"""(["'])\.\.\1""")
AREA = re.compile(r"/(blocks|effects)")
NAME_PART = re.compile(r"[A-Za-z0-9_.-]*")
PATH_END = re.compile(r"""["']?\.?["']?(?:\Z|[ \t\r\n`)\]}>,;|&:])""")
PLACEHOLDER = re.compile(r"""["']?[<${*%\[?]""")  # b-<name>, $NAME, {name}, *: a part that is not written out
# The recipe folder, by its one name: $RECIPE_DIR or ${RECIPE_DIR}. $MY_RECIPE_DIR and $recipe_dir are other
# variables, and so is ${OTHER:-$RECIPE_DIR}.
RECIPE_BASE = re.compile(r"(?:(?<![A-Za-z0-9_])RECIPE_DIR[\"']?|\{RECIPE_DIR\}[\"']?"
                         r"|<(?i:recipe folder|recipe)>)/$")
# The top of this repository named in a code span of a page, with nothing else in the span.
TOP_ALONE = re.compile(r"[\"']?(?:\$\{?RECIPE_DIR\}?|<(?i:recipe folder|recipe)>)[\"']?/\.\./\.\.[\"']?/?")
# A command that takes the path, and what follows a path when the line goes on as a command.
COMMAND_BEFORE = re.compile(r"(?:^|[\s`;&|(])(?:cd|pushd|ls|dir|cat|cp|mv|rm|ln|find|source|\.|python3?|bash|sh|zsh"
                            r"|node|make|git|tar|rsync|open|start)(?:\s+-\S+)*\s+[\"']?"
                            r"(?:\$\{?RECIPE_DIR\}?|<(?i:recipe folder|recipe)>)[\"']?/$")
COMMAND_AFTER = re.compile(r"[\"']?\s*(?:&&|\|\||[;|&>])")
# BLOCKS_DIR="$RECIPE_DIR/../../blocks": the one usual way to name the whole folder. Each step then names a block.
STANDARD_DIR = re.compile(r"(?:BLOCKS_DIR|EFFECTS_DIR|PYTHONPATH)\s*=\s*[\"']?(?:\$\(\s*cd\s+[\"']?)?"
                          r"(?:\$\{?RECIPE_DIR\}?[\"']?/)?$")
# A block or effect name that is put together when the code runs: b-$n, "b-" + name, $BLOCKS_DIR/$WHICH.
PICKED_NAME = re.compile(r"(?<![A-Za-z0-9_-])[be]-[\"']?(?:[$<{*%\[?]|\s*\+\s*[A-Za-z_])"
                         r"|(?:BLOCKS|EFFECTS)_DIR[}\"']?/[\"']?[$<{*%\[?]")
# sed 's|../../blocks|x|': the text before a ".." that sits in the pattern or in what replaces it.
SED_PART = re.compile(r"(?<![A-Za-z0-9_-])(?:g?sed|perl)\b[^\n]*?(?:^|[\s\"'=;])[sy]([^\w\s\\])(?:(?!\1).)*"
                      r"(?:\1(?:(?!\1).)*)?$")
# The folder above the recipe folder with no ".." written: dirname "$RECIPE_DIR", ${RECIPE_DIR%/*}.
ABOVE_RECIPE = re.compile(r"dirname\s*\(?\s*(?:--\s+)?[\"']?(?:\$\{?|\$env:|process\.env\.|os\.environ\[\s*[\"']"
                          r"|os\.getenv\(\s*[\"'])RECIPE_DIR(?![A-Za-z0-9_])|\$\{RECIPE_DIR%+/")
# The recipe folder as the start of a value that is being set: X="$RECIPE_DIR/..., --root=$RECIPE_DIR/...
ASSIGNED = re.compile(r"=\s*[\"']?(?:\$(?:env:|\{)?RECIPE_DIR[}\"']?|<(?i:recipe folder|recipe)>)/$")
# How a shell script, a batch file and a PowerShell script say "the folder this file is in".
SHELL_SELF = re.compile(r"""(?:\$\(dirname (?:-- )?"?\$(?:0|\{0\}|\{BASH_SOURCE\[0\]\}|BASH_SOURCE)"?\)|\$\{0%/\*\})"?/$""")
BATCH_SELF = re.compile(r"%~dp0\\?$", re.IGNORECASE)
POWERSHELL_SELF = re.compile(r"\$PSScriptRoot[/\\]$", re.IGNORECASE)
SHELL_SUFFIXES = (".sh", ".bash", ".zsh")
PATH_START = frozenset(" \t\r\n`\"'([=:<>,{|")
# The text up to a ".." when it sits inside a web address: https://example.com/a/../b is not a path here.
# Only an address on another computer counts: sqlite:///../x and git+file:///../x are paths on this one.
WEB_ADDRESS = re.compile(r"(?:^|[\s\"'`(<\[{=,|;])(?:[A-Za-z][A-Za-z0-9.-]*\+)?"
                         r"(?i:https?|wss?|ftps?|sftp|ssh|git|rsync|s3|gs)://[^\s\"'`<>()\[\]{}|;,]*$")
JS_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
HOLDS_JS = JS_SUFFIXES + (".html", ".htm", ".xhtml", ".vue", ".svelte", ".astro")
STYLES = (".css", ".scss", ".sass", ".less")  # here .parent is a name, as in the DOM
JS_NOTE = re.compile(r"(?:^|\s)//|^\s*/?\*")  # the text before a place that sits in a note
# A file with one of these names is text that a program or a person reads, whatever bytes it holds.
TEXT_SUFFIXES = (".py", ".pyw", ".sh", ".bash", ".zsh", ".ksh", ".fish", ".command", ".bat", ".cmd", ".ps1", ".psm1",
                 ".rb", ".pl", ".php", ".lua", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".xml", ".cfg",
                 ".ini") + HOLDS_JS
PRE = re.compile(r"<(pre|code|kbd|samp)\b.*?(?:</\1\s*>|\Z)", re.IGNORECASE | re.DOTALL)
# A file where a # after a space starts a comment that runs to the end of the line.
HASH_COMMENTS = SHELL_SUFFIXES + (".ps1", ".psm1", ".md", ".yaml", ".yml", ".toml", ".mk", ".rb", ".pl", "")
JS_IMPORT = re.compile(r"(?:\bfrom|\bimport|\b(?:require|import)\s*\()\s*$")  # the text before the quote
STARTS_PYTHON = re.compile(r"#![^\n]*\b(?:python|pypy|uv run)")  # the first line of a script with any name
FENCE = re.compile(r"[ \t>]*(`{3,}|~{3,})(.*)")  # a line that opens or closes a fenced block of a Markdown page
QUOTES = frozenset("\"'")
SIBLING_RECIPE = re.compile(r"/(r-[a-z0-9][a-z0-9-]*)")
SHELF = re.compile(r"(?:^|[/\\])(?:recipes|r-[a-z0-9][a-z0-9-]*)(?:[/\\]|$)")  # where a recipe sits in this repository
MD_LINK_WORDS = re.compile(r"[^\s\[\]()]*")
# A quoted ".." in a test is not a path: x.startswith(".."), x == "..", ".." in parts.
TEST_CALL = re.compile(r"\.(?:startswith|startsWith|endswith|endsWith|includes)\(\s*$")
TEST_LEFT = re.compile(r"[=!]==?\s*$")
TEST_RIGHT = re.compile(r"\s*(?:[=!]==?|in\b|not\s+in\b)")
PARENT_CHAIN = re.compile(r"(?:\.parent(?![A-Za-z0-9_])\s*){2,}", re.IGNORECASE)  # PowerShell: .Parent.Parent
PARENTS_INDEX = re.compile(r"\.parents\[\s*(\d+)\s*\]", re.IGNORECASE)
PARENTS_OTHER = re.compile(r"\.parents\s*\[(?!\s*[0-9]+\s*\])", re.IGNORECASE)
# One step up a folder, as a .py file that Python cannot read may write it.
WALK_WORD = re.compile(r"(?<![A-Za-z0-9_])dirname(?![A-Za-z0-9_])|\.(?:parents?|parts)(?![A-Za-z0-9_])")
# A step up a folder in text that is not read as Python: dirname, .parent, PowerShell's Split-Path, %~dp1 in a
# batch file, $(dir X) in a makefile, ${X%/*} in a shell, ${X:h} in zsh, a path cut at its folder marks, and
# dirname under a second name in JavaScript.
STEP_UP = re.compile(
    r"(?<!import\.meta\.)(?<![A-Za-z0-9_\"'])dirname(?=\s*(?:[(\[$\"'{;|)&<-]|$)|\s+[`\\])"
    r"|(?P<attr>(?<=[A-Za-z0-9_)\]])\.(?:parents?(?![A-Za-z0-9_])|parts\s*\[[^\]\n]*:)"
    r"|^[ \t]*\.parents?(?![A-Za-z0-9_-])(?!\s*\{)(?=[ \t\r]*(?:$|[)\]\\]|/(?!\*)|\[\s*[0-9-]|(?:#|if|or)[ \t])))"
    r"|split-path(?![^\n|;)]*-leaf)|getdirectoryname|getparent|filepath\.dir\(|\)\.dir(?![A-Za-z0-9_])"
    r"|\{[^{}\n]*\bdir\b[^{}\n]*\}\s*=[^\n]*\bparse\("
    r"|%{1,2}~d?p[1-9a-z](?![a-z])"
    r"|\$[({]dir\s(?!\s*\$\((?:(?:abspath|realpath)\s+\$\()?(?:lastword|firstword)\s+\$\(MAKEFILE_LIST\))"
    r"|\$\{(?:(?!BASH_SOURCE)[a-z_][a-z0-9_]*|[1-9])%{1,2}[^}\s]*/[^}]"
    r"|\$\{(?:0|BASH_SOURCE(?:\[0\])?)%{1,2}(?!/\*\})[^}\s]*/[^}]"
    r"|\$\{?(?:0(?::[ap])*:h|[a-z_][a-z0-9_]*(?::[ap])*):h(?![a-z0-9_=])"
    r"|split\(\s*(?:(?:[a-z_]+\.)*sep|[\"'][/\\]{1,2}[\"'])\s*[,)][^\n]*(?:\.slice\(\s*0\s*,|\[\s*0?\s*:)"
    r"|split\(\s*[\"'][/\\][^\"'\n:]+[\"'][^)\n]*\)\s*\[\s*0\s*\]"
    r"|(?:__dirname|import\.meta\.dirname)\.(?:split|replace|slice|substring|substr|match)\("
    r"|(?<![A-Za-z0-9_])dirname\s+as\s+[a-z_$]"
    r"|\{(?:[^{}\n]*[\s,])?dirname\s*:\s*[a-z_$][^{}\n]*\}\s*=(?!=)",
    re.IGNORECASE | re.MULTILINE)
# The one folder that is always safe to name: the one the file itself is in.
OWN_FOLDER = re.compile(r"dirname\s*\(?\s*(?:--\s+)?[\"']?(?:\$\(\s*(?:realpath|readlink\s+-f)\s+(?:--\s+)?[\"']?)?"
                        r"(?:\$(?:0(?![0-9])|\{0\}|\{?BASH_SOURCE)|__filename|__FILE__(?!\s*,)"
                        r"|(?:(?:[a-z]+\.)?fileURLToPath|new\s+URL)\(\s*import\.meta\.url)"
                        r"|(?i:split-path\s+(?:-(?:literal)?path\s+|-parent\s+)*\$(?:MyInvocation\.MyCommand\.|PSCommandPath))")
MAKES_FOLDER = re.compile(r"(?:mkdir|makedirs|new-item)(?:(?!=>)[^\n;&|])*$", re.IGNORECASE)  # the folder a file is written to
GIT_TOP = re.compile(r"--show-(?:toplevel|cdup)(?![A-Za-z0-9_-])")
OS_PATH = ("join", "dirname", "abspath", "realpath", "normpath", "split")
WITH_NAME = ("with_name", "with_stem", "with_suffix")  # the same folder, another last part
CUTS = ("split", "rsplit", "partition", "rpartition", "removesuffix")  # a method that cuts text
CUTTERS = ("re.sub", "re.subn", "re.split")
SAME_PATH = ("resolve", "absolute", "as_posix")  # a method that gives back the same path
ALL = float("inf")  # every part of a followed path is a plain name
WRAPPERS = ("abspath", "realpath", "normpath", "fspath", "str")  # a call that gives back the same path
MAKES_PLAIN = ("abspath", "realpath", "normpath")  # one that also works out the ".." parts written in it
MAX_NESTING = 150  # brackets inside brackets; past this the file is read as plain text
# How high a path may be: 0 is the recipe folder, 1 the folder above it. A path this script knows nothing
# about is at -1, so one folder up from it is let through and two are not.
BOTTOM, UNKNOWN, TOP = -9, -1, 3
REACH = TOP - BOTTOM  # how far a height can be from the height of a parameter it is worked out from
# Calls that give back what a file or a folder holds, or a last name: not the path they were given.
GIVES_DATA = ("open", "io.open", "os.listdir", "os.path.basename", "json.load", "json.loads")
READS = ("read", "readline", "readlines", "read_text", "read_bytes")
FEEDS_BACK = ("reduce", "accumulate")  # they call a function on what it gave back the time before
ORDERS = ("sorted", "sort", "min", "max", "nlargest", "nsmallest")  # key= puts things in order and changes none
MAX_PASSES = 200  # the heights of a file's names are worked out again and again; past this it stops
STORES = ("append", "appendleft", "extend", "extendleft", "insert", "add", "update", "setdefault", "put", "push")
WALK_WORDS = ("dirname", "parent", "parents", "pardir")
PICKERS = ("getattr", "attrgetter", "methodcaller", "__getattribute__")  # they take a name as a string
# Not printed as they are: control characters, and the invisible ones that can reorder or hide text.
NOT_PRINTED = re.compile("[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u2064\ufeff]")


PATH_HINT = ("Change these in your own copy of the recipe, then run this again. For a path: make it point "
             "inside the recipe folder, or leave the file out with --leave-out PATH. If you read the file and "
             "its paths are right, keep it with --keep-as-is PATH.")


FILE_HINT = ("CFW would refuse these files. Leave out what the recipe does not need with --leave-out PATH, or "
             "change it in your own copy of the recipe, then run this again.")


class Stop(Exception):
    """The script cannot go on without guessing. Nothing is written."""

    def __init__(self, lines, hint=None):
        self.lines = [lines] if isinstance(lines, str) else list(lines)
        self.hint = hint
        super().__init__("; ".join(self.lines))


# ---------------------------------------------------------------------------
# Path rules
# ---------------------------------------------------------------------------

def path_problem(path):
    """Why CFW refuses this path, or None."""
    if not path:
        return "the path is empty"
    if "\x00" in path:
        return "the path has a NUL character"
    if CONTROL.search(path):
        return "the path has a control character"
    if "\\" in path:
        return "the path has a backslash; use / between folders"
    if path.startswith("/"):
        return "the path is absolute"
    if len(path) > MAX_PATH_CHARS:
        return "the path is %d characters; the limit is %d" % (len(path), MAX_PATH_CHARS)
    units = len(path) + sum(1 for ch in path if ord(ch) > 0xFFFF)
    if units > MAX_PATH_CHARS:  # the save tools count the way JavaScript does: such a character is two
        return ("the path is %d characters the way CFW counts them (some count as two); the limit is %d"
                % (units, MAX_PATH_CHARS))
    for segment in path.split("/"):
        if segment == "":
            return "the path has an empty part (// or a / at the end)"
        if segment in (".", ".."):
            return 'the path has a "%s" part' % segment
        if segment in RESERVED_SEGMENTS:
            return "the path is under %s/, which CFW never stores" % segment
    return None


def _fold(segment):
    return unicodedata.normalize("NFKC", segment).upper().lower()


def forbidden_path(path):
    """True for a name CFW never stores: key files, bot app files, shell start-up files."""
    if INVISIBLE.search(path):
        return True
    segments = [_fold(s) for s in path.split("/")]
    for s in segments:
        if s in RESERVED_SEGMENTS or s in FORBIDDEN_SEGMENTS:
            return True
        if ":" in s or s.endswith(".") or s.endswith(" "):
            return True
    return any(rx.fullmatch(segments[-1]) for rx in FORBIDDEN_NAMES)


def alias_problems(paths):
    """Two paths that are one path on a Mac or Windows disk, or a file and a folder with one name."""
    seen, out = {}, []
    for path in paths:
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            spelling = "/".join(parts[:i])
            key = unicodedata.normalize("NFD", unicodedata.normalize("NFD", spelling).upper().lower())
            is_file = i == len(parts)
            before = seen.get(key)
            if before and (before[0] != spelling or before[1] != is_file or is_file):
                out.append("%s: another path has the same name, or differs only by letter case or accents" % spelling)
            seen[key] = (spelling, is_file)
    return out


# ---------------------------------------------------------------------------
# Key-shaped text
# ---------------------------------------------------------------------------

# CFW refuses a file that holds what looks like a key. These are its patterns, in its order. Its
# patterns are JavaScript, where "space" is another set of characters than in Python, so that set
# is written out here.
_JS_SPACE = "\\t\\n\\x0b\\x0c\\r \\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff"
KEY_PATTERNS = tuple((kind, re.compile(pattern)) for kind, pattern in (
    ("cfw_render_key", r"cfw_render_[A-Za-z0-9_-]{16,}"),
    ("cfw_key", r"cfw_[A-Za-z0-9_-]{16,}"),
    ("anthropic_key", r"(?<![A-Za-z0-9])sk-ant-[A-Za-z0-9_-]{20,}"),
    ("secret_key", r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"),
    ("stripe_key", r"sk_(?:live|test)_[A-Za-z0-9]{16,}"),
    ("aws_access_key", r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    ("github_token", r"gh[pousr]_[A-Za-z0-9]{30,}"),
    ("github_token", r"github_pat_[A-Za-z0-9_]{40,}"),
    ("slack_token", r"xox[abpr]-[A-Za-z0-9-]{10,}"),
    ("google_api_key", r"AIza[0-9A-Za-z_-]{35}"),
    ("private_key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("url_password", r"[a-z]{1,30}://[^/%s:@]+:[^/%s@]{6,}@" % (_JS_SPACE, _JS_SPACE)),
    ("brand_key_name", r"CFW_BRAND_KEY"),
))
_TOKEN_RUN = re.compile(r"[0-9A-Za-z_-]*")
_NOT_BASIC = re.compile("[\U00010000-\U0010ffff]")
_LINE_END = re.compile(r"\r\n|\r|\n")


def _has_jwt(line):
    """eyJ<10+>.eyJ<10+>.<10+>: three parts with dots between, the way CFW looks for a signed token."""
    at = line.find("eyJ")
    while at != -1:
        first = _TOKEN_RUN.match(line, at).end()
        if first - at >= 13 and line[first:first + 1] == ".":
            second = first + 1
            if line.startswith("eyJ", second):
                second_end = _TOKEN_RUN.match(line, second).end()
                if second_end - second >= 13 and line[second_end:second_end + 1] == "." \
                        and _TOKEN_RUN.match(line, second_end + 1).end() - (second_end + 1) >= 10:
                    return True
        at = line.find("eyJ", first)
    return False


def scan_for_keys(text):
    """(kind, line number) for the first key-shaped text, read one line at a time as CFW does. Else None."""
    for number, line in enumerate(_LINE_END.split(text), 1):
        line = _NOT_BASIC.sub("\ufffd\ufffd", line)  # CFW counts such a character as two
        for kind, pattern in KEY_PATTERNS:
            if pattern.search(line):
                return kind, number
        if _has_jwt(line):
            return "jwt", number
    return None


def _utf16_ways(data):
    """(start, little endian) pairs: the ways these bytes may be UTF-16 text. CFW's own rule."""
    out = []

    def add(start, little):
        if (start, little) not in out:
            out.append((start, little))

    if data[:2] == b"\xff\xfe":
        add(2, True)
    elif data[:2] == b"\xfe\xff":
        add(2, False)
    pairs = len(data) >> 1
    if pairs >= 2:
        even, odd = data[0:pairs * 2:2].count(0), data[1:pairs * 2:2].count(0)
        if odd >= pairs * 0.2 and odd >= even * 4:
            add(0, True)
            add(1, False)
        elif even >= pairs * 0.2 and even >= odd * 4:
            add(0, False)
            add(1, True)
    return out


def scan_bytes_for_keys(data):
    """(kind, line number) when CFW would refuse this file for what looks like a key. Else None.

    The file is read as UTF-8, with a mark in place of each bad byte. If it looks like UTF-16 it is read
    that way too, and last with every zero byte taken out. The text that matched is never returned.
    """
    def read_as(raw, how):
        text = raw.decode(how, "replace")
        return text[1:] if text[:1] == "\ufeff" else text

    found = scan_for_keys(read_as(data, "utf-8"))
    for start, little in () if found else _utf16_ways(data):
        found = found or scan_for_keys(read_as(data[start:], "utf-16-le" if little else "utf-16-be"))
    if not found and b"\x00" in data:
        found = scan_for_keys(read_as(data.replace(b"\x00", b""), "utf-8"))
    return found


def key_problem(path, hit):
    """One line for a file that holds key-shaped text. It names the line and the kind, never the text."""
    if hit[0] == "brand_key_name":
        return ("%s: line %d names CFW_BRAND_KEY. CFW refuses a recipe file that names the variable which "
                "holds the brand key. Take the name out" % (path, hit[1]))
    return ("%s: line %d holds what looks like a key or a password (%s). CFW refuses the file. Take it out. "
            "If it is a real key, replace that key too" % (path, hit[1], hit[0]))


# ---------------------------------------------------------------------------
# Manifest rules
# ---------------------------------------------------------------------------

SAFE_WHOLE = 9007199254740991  # CFW reads numbers the way JavaScript does; whole numbers stop here


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(float(v))
    except OverflowError:  # a whole number too big for CFW to read
        return False


def _whole(v, least=0):
    return _num(v) and float(v).is_integer() and least <= v <= SAFE_WHOLE


def _text(v):
    return isinstance(v, str) and v != ""


def _named(v, pattern):
    return isinstance(v, str) and pattern.fullmatch(v) is not None


def _min_max(v):
    return isinstance(v, dict) and _num(v.get("min")) and _num(v.get("max"))


def _dups(values):
    seen, dup = set(), []
    for v in values:
        if v in seen and v not in dup:
            dup.append(v)
        seen.add(v)
    return dup


def schema_problems(m):
    """The shape CFW's manifest schema asks for. Returns (where, what) pairs."""
    out = []

    def add(where, what):
        out.append((where, what))

    def items(v, where, ok, least=0):
        if not isinstance(v, list):
            add(where, "must be a list" if v is not None else "is missing. It must be a list")
            return
        if len(v) < least:
            add(where, "needs at least %d" % least)
        for i, item in enumerate(v):
            if not ok(item):
                add("%s[%d]" % (where, i), "is not a value CFW takes here")

    if not isinstance(m, dict):
        return [("manifest", "must be a JSON object")]
    if not (_num(m.get("manifestFormat")) and m["manifestFormat"] == 1):
        add("manifestFormat", "must be 1")
    if not _named(m.get("recipe"), RECIPE_ID):
        add("recipe", "must be a folder name: small letters, digits and -")
    for key in ("recipeVersion", "label"):
        if not _text(m.get(key)):
            add(key, "must be text, and not empty")

    d = m.get("deliverable")
    if not isinstance(d, dict):
        add("deliverable", "must be an object")
    else:
        for key in ("kind", "aspect"):
            if not _text(d.get(key)):
                add("deliverable." + key, "must be text, and not empty")
        for key in ("width", "height"):
            if not _whole(d.get(key), 1):
                add("deliverable." + key, "must be a whole number above 0")
        if "durationSec" in d and not _min_max(d["durationSec"]):
            add("deliverable.durationSec", "must be {min, max} numbers")

    needs = m.get("needs")
    if not isinstance(needs, dict):
        add("needs", "must be an object")
    else:
        items(needs.get("os"), "needs.os", _text)
        items(needs.get("engines"), "needs.engines", lambda v: v in ENGINES)
        items(needs.get("tools"), "needs.tools", _text)
        items(needs.get("providers"), "needs.providers", _text)
        if "features" in needs:
            items(needs["features"], "needs.features", _text)

    def one_input(inp, at):
        if not isinstance(inp, dict):
            add(at, "must be an object")
            return
        if not _named(inp.get("id"), SNAKE):
            add(at + ".id", "must be a snake_case id")
        if not _text(inp.get("label")):
            add(at + ".label", "must be text, and not empty")
        items(inp.get("kinds"), at + ".kinds", lambda v: v in INPUT_KINDS, 1)
        if not isinstance(inp.get("required"), bool):
            add(at + ".required", "must be true or false")
        count = inp.get("count")
        if not (isinstance(count, dict) and _whole(count.get("min")) and "max" in count
                and (count["max"] is None or _whole(count["max"]))):
            add(at + ".count", "must be {min, max}: whole numbers, or null for no upper limit")
        if "constraints" in inp:
            c = inp["constraints"]
            if not isinstance(c, dict):
                add(at + ".constraints", "must be an object")
            else:
                if "durationSec" in c and not _min_max(c["durationSec"]):
                    add(at + ".constraints.durationSec", "must be {min, max} numbers")
                if "orientation" in c and c["orientation"] not in ORIENTATIONS:
                    add(at + ".constraints.orientation", "is not a value CFW takes here")
                if "maxBytes" in c and not _whole(c["maxBytes"]):
                    add(at + ".constraints.maxBytes", "must be a whole number, 0 or more")
                if "aspect" in c:
                    items(c["aspect"], at + ".constraints.aspect", lambda v: _named(v, ASPECT), 1)
                if "textLength" in c:
                    t = c["textLength"]
                    if not (isinstance(t, dict) and ("min" not in t or _whole(t["min"]))
                            and ("max" not in t or _whole(t["max"], 1))):
                        add(at + ".constraints.textLength", "must be {min, max} whole numbers")
        needed = inp.get("neededAt")
        if not (needed == "start" or (isinstance(needed, dict) and _named(needed.get("step"), SNAKE))):
            add(at + ".neededAt", 'must be "start" or {"step": a step id}')
        if "alternatives" in inp:
            items(inp["alternatives"], at + ".alternatives",
                  lambda a: isinstance(a, dict) and _named(a.get("id"), SNAKE) and _text(a.get("label"))
                  and isinstance(a.get("runsSteps"), list) and all(_named(s, SNAKE) for s in a["runsSteps"]))
        for key in ("default", "prompt"):
            if key in inp and not isinstance(inp[key], str):
                add(at + "." + key, "must be text")
        if "choices" in inp:
            items(inp["choices"], at + ".choices",
                  lambda c: _text(c) or (isinstance(c, dict) and _named(c.get("id"), SNAKE) and _text(c.get("label"))))

    def one_step(step, at):
        if not isinstance(step, dict):
            add(at, "must be an object")
            return
        if not _named(step.get("id"), SNAKE):
            add(at + ".id", "must be a snake_case id")
        if not _text(step.get("label")):
            add(at + ".label", "must be text, and not empty")
        if not _whole(step.get("weight")):
            add(at + ".weight", "must be a whole number, 0 or more")
        if step.get("runsOn") not in ("computer", "server"):
            add(at + ".runsOn", 'must be "computer" or "server"')
        when = step.get("when")
        if not (when == "always" or (isinstance(when, dict) and (
                _named(when.get("inputPresent"), SNAKE) or _named(when.get("alternative"), SNAKE)))):
            add(at + ".when", 'must be "always", {"inputPresent": id} or {"alternative": id}')
        if "instructions" in step and not isinstance(step["instructions"], str):
            add(at + ".instructions", "must be text")
        if "saves" in step:
            items(step["saves"], at + ".saves",
                  lambda s: isinstance(s, dict) and _named(s.get("id"), SNAKE) and _text(s.get("kind"))
                  and isinstance(s.get("preview"), bool))
        if "checks" in step:
            items(step["checks"], at + ".checks",
                  lambda c: isinstance(c, dict) and _named(c.get("id"), SNAKE) and _text(c.get("label")))
        if "maxCheckRetries" in step and not _whole(step["maxCheckRetries"]):
            add(at + ".maxCheckRetries", "must be a whole number, 0 or more")
        if "canAsk" in step:
            items(step["canAsk"], at + ".canAsk", lambda v: _named(v, SNAKE))
        if "uses" in step:
            uses = step["uses"]
            if not isinstance(uses, dict):
                add(at + ".uses", "must be an object with a tools list")
            else:
                items(uses.get("tools"), at + ".uses.tools", _text)
                if "providers" in uses:
                    items(uses["providers"], at + ".uses.providers",
                          lambda g: isinstance(g, list) and len(g) > 0 and all(_named(p, PROVIDER) for p in g), 1)
                if "optionalProviders" in uses:
                    items(uses["optionalProviders"], at + ".uses.optionalProviders", lambda p: _named(p, PROVIDER))

    inputs, steps = m.get("inputs"), m.get("steps")
    if not isinstance(inputs, list):
        add("inputs", "must be a list")
    else:
        for i, inp in enumerate(inputs):
            one_input(inp, "inputs[%d]" % i)
    if not isinstance(steps, list):
        add("steps", "must be a list")
    else:
        if not steps:
            add("steps", "needs at least one step")
        for i, step in enumerate(steps):
            one_step(step, "steps[%d]" % i)
    if out:
        return out

    if _dups([i["id"] for i in inputs]):
        add("inputs", "two inputs have the same id")
    if _dups([s["id"] for s in steps]):
        add("steps", "two steps have the same id")
    if "finalOutputs" in m:
        refs = m["finalOutputs"]
        shaped = isinstance(refs, list) and 1 <= len(refs) <= 30 and all(
            isinstance(r, dict) and _named(r.get("stepId"), SNAKE) and _named(r.get("saveId"), SNAKE)
            and r.get("role") in OUTPUT_ROLES for r in refs)
        good = shaped and refs[0]["role"] == "deliverable"
        seen, roles = set(), set()
        for r in refs if good else []:
            key = (r["stepId"], r["saveId"])
            step = next((s for s in steps if s["id"] == r["stepId"]), None)
            save = next((s for s in (step or {}).get("saves", []) if s["id"] == r["saveId"]), None)
            kinds = {"captions": ("json",), "poster": ("image",)}.get(r["role"], ("video", "image", "audio"))
            if (key in seen or (r["role"] != "deliverable" and r["role"] in roles) or step is None
                    or step["runsOn"] != "computer" or step["when"] != "always" or save is None
                    or save["kind"] not in kinds):
                good = False
            seen.add(key)
            roles.add(r["role"])
        if not good:
            add("finalOutputs", "must name saves of always-run computer steps, the deliverable first")
    return out


def cross_problems(m):
    """The checks CFW makes after the shape: names inside the manifest must point at each other."""
    out = []

    def add(where, what):
        out.append((where, what))

    needs, inputs, steps = m["needs"], m["inputs"], m["steps"]
    input_ids = {i["id"] for i in inputs}
    step_ids = {s["id"] for s in steps}
    alternative_ids = set()
    for key in ("os", "engines", "tools", "providers"):
        for dup in _dups(needs[key]):
            add("needs." + key, "'%s' is listed twice" % dup)
    if not needs["engines"]:
        add("needs.engines", "must list at least one engine")
    for i, tool in enumerate(needs["tools"]):
        if not TOOL.fullmatch(tool):
            add("needs.tools[%d]" % i, "'%s' does not look like a tool name" % tool)
    for i, provider in enumerate(needs["providers"]):
        if not PROVIDER.fullmatch(provider):
            add("needs.providers[%d]" % i, "'%s' does not look like a provider name" % provider)
    span = m["deliverable"].get("durationSec")
    if span and span["min"] > span["max"]:
        add("deliverable.durationSec", "min must not be above max")

    for ii, inp in enumerate(inputs):
        at = "inputs[%d]" % ii
        for dup in _dups(inp["kinds"]):
            add(at + ".kinds", "kind '%s' is listed twice" % dup)
        count = inp["count"]
        if count["max"] is not None and count["min"] > count["max"]:
            add(at + ".count", "min must not be above max")
        span = (inp.get("constraints") or {}).get("durationSec")
        if span and span["min"] > span["max"]:
            add(at + ".constraints.durationSec", "min must not be above max")
        needed = inp["neededAt"]
        if needed != "start" and needed["step"] not in step_ids:
            add(at + ".neededAt", "names the step '%s', which is not in steps" % needed["step"])
        if "choices" in inp:
            if "choice" not in inp["kinds"]:
                add(at + ".choices", "choices need the kind 'choice'")
            if not inp["choices"]:
                add(at + ".choices", "must not be empty")
        if "alternatives" in inp:
            if not inp["required"]:
                add(at + ".alternatives", "only a required input can have alternatives")
            for ai, alt in enumerate(inp["alternatives"]):
                aat = "%s.alternatives[%d]" % (at, ai)
                if alt["id"] in alternative_ids:
                    add(aat + ".id", "the id '%s' is used by another alternative" % alt["id"])
                alternative_ids.add(alt["id"])
                if not alt["runsSteps"]:
                    add(aat + ".runsSteps", "must list at least one step")
                for dup in _dups(alt["runsSteps"]):
                    add(aat + ".runsSteps", "step '%s' is listed twice" % dup)
                for ref in alt["runsSteps"]:
                    if ref not in step_ids:
                        add(aat + ".runsSteps", "names the step '%s', which is not in steps" % ref)

    needs_tools = set(needs["tools"])
    for si, step in enumerate(steps):
        at = "steps[%d]" % si
        when = step["when"]
        if when != "always":
            if _named(when.get("inputPresent"), SNAKE):
                if when["inputPresent"] not in input_ids:
                    add(at + ".when", "names the input '%s', which is not in inputs" % when["inputPresent"])
            elif when["alternative"] not in alternative_ids:
                add(at + ".when", "names the alternative '%s', which no input has" % when["alternative"])
        if step["runsOn"] == "computer" and "instructions" not in step:
            add(at + ".instructions", "a step that runs on the computer needs its instructions file")
        if "instructions" in step:
            p = step["instructions"]
            if not p.endswith(".md") or p.startswith("/") or ".." in p.split("/"):
                add(at + ".instructions", "must be a relative .md path inside the recipe folder")
        for dup in _dups([s["id"] for s in step.get("saves", [])]):
            add(at + ".saves", "the save id '%s' is used twice" % dup)
        for dup in _dups([c["id"] for c in step.get("checks", [])]):
            add(at + ".checks", "the check id '%s' is used twice" % dup)
        for dup in _dups(step.get("canAsk", [])):
            add(at + ".canAsk", "input '%s' is listed twice" % dup)
        for ref in step.get("canAsk", []):
            if ref not in input_ids:
                add(at + ".canAsk", "names the input '%s', which is not in inputs" % ref)
        tools = (step.get("uses") or {}).get("tools", [])
        for dup in _dups(tools):
            add(at + ".uses.tools", "tool '%s' is listed twice" % dup)
        for tool in tools:
            if not TOOL.fullmatch(tool):
                add(at + ".uses.tools", "'%s' does not look like a tool name" % tool)
            elif tool not in needs_tools:
                add(at + ".uses.tools", "step %s uses '%s', which is not listed in needs.tools" % (step["id"], tool))

    listed, used = set(needs["providers"]), set()
    for si, step in enumerate(steps):
        at = "steps[%d].uses" % si
        uses = step.get("uses") or {}
        groups = uses.get("providers", [])
        for group in groups:
            for dup in _dups(group):
                add(at + ".providers", "provider '%s' is listed twice in one group" % dup)
            for provider in group:
                used.add(provider)
                if step["when"] == "always" and provider not in listed:
                    add(at + ".providers", "step %s needs '%s', which is not listed in needs.providers"
                        % (step["id"], provider))
        optional = uses.get("optionalProviders", [])
        for dup in _dups(optional):
            add(at + ".optionalProviders", "optional provider '%s' is listed twice" % dup)
        for provider in optional:
            if any(provider in group for group in groups):
                add(at + ".optionalProviders", "'%s' is also required by this step" % provider)
    computer = [(i, s) for i, s in enumerate(steps) if s["runsOn"] == "computer"]
    if any("uses" in s for _, s in computer):
        for i, s in computer:
            if "uses" not in s:
                add("steps[%d].uses" % i, "step %s needs `uses`, because another computer step has it" % s["id"])
        for i, provider in enumerate(needs["providers"]):
            if provider not in used:
                add("needs.providers[%d]" % i, "'%s' is not required by any step" % provider)
    return out


def brand_problems(m):
    """The extra rules for a brand's own recipe."""
    out = []
    kind = m["deliverable"]["kind"]
    if kind not in POST_KINDS:
        out.append(("deliverable.kind", "is '%s'. A brand's own recipe makes an image or a video" % kind))
    server = [s["id"] for s in m["steps"] if s["runsOn"] == "server"]
    if server:
        out.append(("steps", "these steps run on the CFW server: %s. A brand's own recipe may not keep them. "
                    "Take them out of manifest.json and do that work in your own steps" % ", ".join(server)))
    return out


def providers_named(m):
    names = list(m["needs"]["providers"])
    for step in m["steps"]:
        uses = step.get("uses") or {}
        for group in uses.get("providers", []):
            names.extend(group)
        names.extend(uses.get("optionalProviders", []))
    return sorted(set(names))


def has_nul(m):
    """CFW's own test: the escape for a NUL character anywhere in the manifest, written out as JSON."""
    return "\\u0000" in json.dumps(m, ensure_ascii=False)


def _values(value):
    """Every value inside a JSON value, and how many levels down it sits. The top is level 0, as CFW counts."""
    todo = [(value, 0)]
    while todo:
        one, depth = todo.pop()
        yield one, depth
        if isinstance(one, dict):
            todo.extend((inner, depth + 1) for inner in one.values())
        elif isinstance(one, list):
            todo.extend((inner, depth + 1) for inner in one)


def odd_value(m):
    """Why CFW cannot write this manifest out again, or None."""
    for one, depth in _values(m):
        if depth > MAX_JSON_DEPTH:
            return "one sits more than %d levels down. CFW refuses that" % MAX_JSON_DEPTH
        if isinstance(one, (int, float)) and not isinstance(one, bool) and not _num(one):
            return "one is a number too big for CFW to read"
    return None


def manifest_problems(m):
    """Every reason CFW would refuse this manifest that this script can see, as plain lines."""
    found = schema_problems(m)
    if not found:
        found = cross_problems(m)
        odd = odd_value(m)
        if odd:
            found.append(("values", odd))
        else:
            try:
                if has_nul(m):
                    found.append(("strings", "one holds a NUL character, or the text \\u0000. CFW cannot store it"))
            except (ValueError, RecursionError):
                found.append(("strings", "the file is nested too deeply to check"))
        found += brand_problems(m)
    elif isinstance(m, dict) and isinstance(m.get("deliverable"), dict) and isinstance(m["deliverable"].get("kind"), str):
        found += [pair for pair in brand_problems(dict(m, steps=[])) if pair[0] not in dict(found)]
    return ["manifest.json %s: %s" % pair for pair in found]


def load_json(text):
    def refuse(name):
        raise ValueError("%s is not a JSON number" % name)

    def whole(digits):
        if len(digits) > 4000:  # Python gives up near here, with words about its own settings
            raise ValueError("it holds a whole number with more than 4000 digits")
        return int(digits)

    if text[:1] == "\ufeff":
        raise ValueError("it starts with a byte order mark. Save it as UTF-8 without one")
    try:
        value = json.loads(text, parse_constant=refuse, parse_int=whole)
        # One Python reads 100,000 levels and another stops near 1,000. Past this, every one says the same.
        deep = any(depth > MAX_READ_DEPTH for _, depth in _values(value))
    except RecursionError:
        deep = True
    if deep:
        raise ValueError("it is nested too deep to read")
    return value


# ---------------------------------------------------------------------------
# Reading folders
# ---------------------------------------------------------------------------

def _is_link(path):
    return path.is_symlink() or getattr(os.path, "isjunction", lambda p: False)(str(path))


def walk(folder, skip_names=LEFT_OUT_NAMES, skip_suffixes=LEFT_OUT_SUFFIXES, leave_out=(), label=None):
    """The files to copy from one folder, and what was left out. Stops on a link or a special file."""
    label = label or folder.name
    if _is_link(folder):
        raise Stop("%s is a link. A recipe holds real files, so this script copies no links" % label)
    kept, left = {}, []
    todo = [(folder, "")]
    while todo:
        here, prefix = todo.pop()
        try:
            names = sorted(os.listdir(here))
        except OSError as err:
            raise Stop("%s cannot be read: %s" % (here, err))
        for name in names:
            rel = prefix + name
            path = here / name
            if name in skip_names or rel in leave_out:
                left.append(rel + ("/" if path.is_dir() and not _is_link(path) else ""))
                continue
            if _is_link(path):
                raise Stop("%s/%s is a link. A recipe holds real files, so this script copies no links" % (label, rel))
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                todo.append((path, rel + "/"))
            elif not stat.S_ISREG(mode):
                raise Stop("%s/%s is not a plain file" % (label, rel))
            elif name.endswith(skip_suffixes):
                left.append(rel)
            else:
                kept[rel] = path
            if len(kept) > MAX_WALK:
                raise Stop("%s holds more than %d files. That does not look like a recipe folder" % (label, MAX_WALK))
    return kept, sorted(left)


def read_file(path, label):
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise Stop("%s is %s. CFW takes at most 2 MiB for one file. Make it smaller, or leave it out with --leave-out"
                   % (label, mib(size)))
    return path.read_bytes()


def file_mode(path):
    return MODE_EXEC if path.stat().st_mode & 0o111 else MODE_PLAIN


def as_text(data):
    """The text of a file, or None when it is not plain UTF-8 text."""
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def not_read(rel, data):
    """Why a file that is not UTF-8 text cannot be copied unread: it may be a script. None for a binary file.

    This script reads UTF-8 only, so a path in such a file would be copied unseen.
    """
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[:4] == b"\x00\x00\xfe\xff":
        what = "starts with a UTF-16 or UTF-32 mark"
    elif b"\x00" not in data:
        what = "is not UTF-8 text, and it holds no NUL character, so it is no binary file either"
    elif rel.lower().endswith(TEXT_SUFFIXES):
        what = "holds a NUL character, or it is text that is not UTF-8"
    else:
        return None
    return ("%s. This script reads UTF-8 text only, so it cannot read the paths in this file. Save the file as "
            "UTF-8, or leave it out with --leave-out" % what)


def mib(size):
    return "%.2f MiB" % (size / 1048576.0)


def studio_commit(root):
    """The commit this checkout is at, read from git's own files. No git command is run. None if unknown."""
    try:
        dotgit = root / ".git"
        if dotgit.is_file():  # a linked worktree
            first = dotgit.read_text(encoding="utf-8").strip()
            if not first.startswith("gitdir:"):
                return None
            gitdir = Path(first[len("gitdir:"):].strip())
            gitdir = gitdir if gitdir.is_absolute() else root / gitdir
        elif dotgit.is_dir():
            gitdir = dotgit
        else:
            return None
        head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
        if COMMIT.fullmatch(head):
            return head
        ref = head[len("ref:"):].strip() if head.startswith("ref:") else ""
        if not re.fullmatch(r"refs/[A-Za-z0-9._/-]+", ref) or ".." in ref:
            return None
        common = gitdir
        if (gitdir / "commondir").is_file():
            named = Path((gitdir / "commondir").read_text(encoding="utf-8").strip())
            common = named if named.is_absolute() else gitdir / named
        for base in (gitdir, common):
            if (base / ref).is_file():
                value = (base / ref).read_text(encoding="utf-8").strip()
                return value if COMMIT.fullmatch(value) else None
        if (common / "packed-refs").is_file():
            for line in (common / "packed-refs").read_text(encoding="utf-8").splitlines():
                parts = line.split(" ")
                if len(parts) == 2 and parts[1] == ref and COMMIT.fullmatch(parts[0]):
                    return parts[0]
    except (OSError, UnicodeDecodeError):
        return None
    return None


# ---------------------------------------------------------------------------
# Changing paths
# ---------------------------------------------------------------------------

class Found(object):
    """What change_paths found in one file."""

    def __init__(self):
        self.changed, self.words = 0, 0
        self.links = []  # lines with a link to a page of this repository, which stays as it is
        self.stops = []  # (line, reason) pairs: paths this script will not guess about
        self.reached = set()  # "blocks" or "effects", for each of those folders a changed path points into
        self.blocks, self.effects = set(), set()  # the blocks and effects that the changed paths name
        self.picked = []  # lines where a variable or a pattern picks the block or effect
        self.tops = []  # lines of a page where a path to the top of this repository now names the recipe folder
        self.loose = []  # lines of Python that step up one folder from a path this script cannot follow
        self.climbs = []  # lines that go up a folder in a way this script does not follow


def _line(text, at):
    return text.count("\n", 0, at) + 1


def _steps_up(text):
    """Where text that is not read as Python goes up a folder: (the place, True when it is written as .parent)."""
    made = -1  # the start of the last line whose first step up only names the folder to make
    for m in STEP_UP.finditer(text):
        at = m.start()
        line = text.rfind("\n", 0, at) + 1
        if OWN_FOLDER.match(text, at):
            continue
        if line != made and m.group().count("/") < 2 and MAKES_FOLDER.search(text[line:at]):
            made = line
            continue
        yield at, m.group("attr") is not None


def _shown(text, at):
    line_start = text.rfind("\n", 0, at) + 1
    line_end = text.find("\n", at)
    one = text[line_start:len(text) if line_end == -1 else line_end].strip()
    return one if len(one) <= 110 else one[:107] + "..."


def _has_up(value):
    """True when a string holds a ".." path part."""
    if isinstance(value, bytes):
        value = value.decode("latin-1")
    return isinstance(value, str) and ".." in value.replace("\\", "/").split("/")


def _ends(text, pos):
    """True when a path stops at text[pos]: no more of it is glued on."""
    return PATH_END.match(text, pos) is not None


def _target(text, at):
    """What a path points at once ../.. has taken it to the top of this repository. text[at:] is what follows.

    Returns ("blocks" or "effects", name) for a form this script knows, else None. The name is None for the
    folder itself, "" when the next part is not written out (b-<name>, $NAME, *), and the name otherwise.
    """
    m = AREA.match(text, at)
    if not m:
        return None
    area, pos = m.group(1), m.end()
    if _ends(text, pos):
        return area, None
    if text[pos:pos + 1] != "/":
        return None  # blocks.md or blocks-old: another name, not the folder
    pos += 1
    name = NAME_PART.match(text, pos).group(0)
    end = pos + len(name)
    if name.endswith(".") and _ends(text, end - 1):
        name, end = name[:-1], end - 1  # the full stop of a sentence
    if _ends(text, end) or (name and text[end:end + 1] == "/"):
        return area, (name or None)
    return (area, "") if PLACEHOLDER.match(text, end) else None


def _use(found, area, name, studio):
    """Note what one changed path points at. Returns why the path cannot be changed, or None.

    `studio` is None for --check: there is no repository to look in, so any such path is a left-over.
    """
    if studio is not None and name:
        if area == "blocks":
            if not name.startswith("b-"):
                return "blocks/%s is not a block, so it is not copied" % name
            found.blocks.add(name)  # the caller stops when this repository has no such block
        elif name.startswith("e-"):
            found.effects.add(name)
        elif name not in studio["shared"]:
            return "effects/%s is not copied" % name
    found.reached.add(area)
    return None


def _md_link(text, start, end):
    """"target" or "words" when a path is the target or the shown words of a Markdown link, else None."""
    if text[max(0, start - 2):start] == "](":
        return "target"
    if start and text[start - 1] == "[":
        rest = MD_LINK_WORDS.match(text, end).end()
        if text[rest:rest + 2] == "](":
            return "words"
    return None


def _nesting(text):
    deep = most = 0
    for ch in text:
        if ch in "([{":
            deep += 1
            most = max(most, deep)
        elif ch in ")]}":
            deep = max(0, deep - 1)
    return most


def _parse(text):
    """The syntax tree of a .py file, or None when Python cannot read it. Nothing in the file is run."""
    try:
        if _nesting(text) > MAX_NESTING:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError, OverflowError):
        return None


def _walk_up(value, steps):
    """A followed path, `steps` folders up.

    A path is (steps up from the file, the parts after that, firm, area). dirname and .parent take the
    last written part off a path. That is one folder up only when that part is a plain name. `firm` counts
    the plain names at the end of the path, written since the last "..", "." or empty part; it is ALL once
    abspath, normpath, realpath or resolve() has worked those out. `area` is "in" for a path this script
    changes so that it points inside the pack, and "out" once such a path has walked up out of blocks/ or
    effects/.
    """
    if value is None:
        return None
    ups, tail, firm, area = value[0], list(value[1]), value[2], value[3]
    for _ in range(steps):
        if not firm or (tail and tail[-1] is None):
            return None  # the last part is not a plain name, so taking it off is not one folder up
        if tail:
            tail.pop()
            area = "out" if area and not tail else area
        else:
            ups += 1
        firm -= 1
    return ups, tuple(tail), firm, area


def _walk_on(value, parts):
    """A followed path with more parts joined on. A part that is not a plain string is kept as None."""
    if value is None:
        return None
    ups, tail, firm, area = value[0], list(value[1]), value[2], value[3]
    for part in parts:
        text = part.value if isinstance(part, ast.Constant) else None
        if isinstance(text, bytes) and _has_up(text):
            return None
        if not isinstance(text, str):
            tail.append(None)
            continue
        if text.startswith("/") or "\\" in text or re.match(r"[A-Za-z]:", text):
            return None  # the path starts again from somewhere else
        for piece in text.split("/"):
            if piece == "..":
                firm = 0
                if tail and tail[-1] is None:
                    return None
                if tail:
                    tail.pop()
                    area = "out" if area and not tail else area
                else:
                    ups += 1
            elif piece in ("", "."):
                firm = 0
            else:
                tail.append(piece)
                firm += 1
    return ups, tuple(tail), firm, area


def _ups_in(parts):
    return any(isinstance(part, ast.Constant) and _has_up(part.value) for part in parts)


def _plain_names(value):
    """How many plain names a written path part holds: 2 for "a/b", 0 for "", "." and what is not text."""
    if not isinstance(value, str):
        return 0
    return sum(1 for piece in value.replace("\\", "/").split("/") if piece not in ("", ".", ".."))


def _written_height(value):
    """The height of a path that is written out in the code. The folder the code runs in is at -1."""
    if not isinstance(value, str) or value[:1] in ("/", "\\", "~") or re.match(r"[A-Za-z]:", value):
        return BOTTOM  # not text, or a path that starts somewhere else
    return UNKNOWN - _plain_names(value) + value.replace("\\", "/").split("/").count("..")


def _names_below(value):
    """How many plain names follow the first / in text that is glued onto a path: 2 for "x/a/b" and "/a/b"."""
    text = value.replace("\\", "/") if isinstance(value, str) else ""
    return _plain_names(text.split("/", 1)[1]) if "/" in text else 0


def _highest(*forms):
    """The higher of two or more heights. A height is {None: a number} and {a parameter: how far above it}."""
    out = {}
    for form in forms:
        for sym, off in form.items():
            if sym not in out or off > out[sym]:
                out[sym] = off
    return out


def _is_fn(sym):
    """True for the mark that a value may be a function: ("fn", the function)."""
    return isinstance(sym, tuple) and sym[0] == "fn"


def _raised(form, by):
    return {sym: off if _is_fn(sym) else max(-REACH, min(REACH, off + by)) for sym, off in form.items()}


def _index(node):
    """The whole number written as an index: 1 for [1], -1 for [-1]. None for anything else."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _index(node.operand)
        return None if inner is None else -inner
    return node.value if isinstance(node, ast.Constant) and type(node.value) is int else None


def _names_shelf(node):
    """True when a written piece of some text names recipes/ or a recipe folder. A pack does not sit in one."""
    return any(isinstance(one, ast.Constant) and isinstance(one.value, str) and SHELF.search(one.value)
               for one in ast.walk(node))


def _an_ending(node):
    """True for a written piece of a file's name, such as ".mp4": taken out of a path, it leaves the folder alone."""
    text = node.value if isinstance(node, ast.Constant) else None
    return isinstance(text, str) and "." in text and (
        not re.search(r"[/\\]", text) or re.fullmatch(r"\\\.[A-Za-z0-9()|?:]*\$?", text) is not None)


class _Python(object):
    """What Python's own parser finds in one .py file of the recipe. The file is parsed and never run.

    A path is followed only from __file__, through os.path.dirname, join, split(...)[0], abspath, realpath
    and normpath, Path(...), .parent, .parents[n], .parts[:-n], .resolve(), .absolute(), .joinpath(...),
    .with_name(...), .with_stem(...), .with_suffix(...), the / operator, and a name that is only ever set,
    by plain `name = ...` lines, to one such path. A second name for os.path or for one of its functions is
    followed too. Where a path cannot be followed, `_heights` still counts the folders the code walks up.
    A star import could set any name, so after one no name is trusted and no path is followed; the folders
    walked up are still counted. `ok` is False when the file cannot be parsed: the text rules then read all
    of it, and any step up a folder in it is a stop.
    """

    def __init__(self, text, depth):
        self.text, self.depth, self.ok = text, depth, False
        self.stops, self.edits, self.targets = [], [], []  # (at, why); (start, end, new); (at, area, name)
        self.spans, self.words = [], []  # strings read here; comments and docstrings. Both are (start, end)
        self.loose = []  # where one step up a folder starts from a path that was not followed, and was let through
        self.climbs = []  # where a path that was not followed is taken apart, so nothing here says how far up it goes
        tree = _parse(text)
        if tree is None:
            return
        try:
            self._read(tree)
            self.ok = True
        except (ValueError, RecursionError):
            pass

    @staticmethod
    def inside(ranges, at):
        return any(start <= at < end for start, end in ranges)

    # -- where things are ---------------------------------------------------

    def _at(self, node, end=False):
        line, col = (node.end_lineno, node.end_col_offset) if end else (node.lineno, node.col_offset)
        begin = self.starts[line - 1]
        stop = self.starts[line] if line < len(self.starts) else len(self.text)
        return begin + len(self.text[begin:stop].encode("utf-8")[:col].decode("utf-8", "ignore"))  # col is in bytes

    def _span(self, node):
        start, end = self._at(node), self._at(node, end=True)
        try:
            same = ast.literal_eval(self.text[start:end]) == node.value
        except (SyntaxError, ValueError, MemoryError, RecursionError):
            same = False
        if not same:
            raise ValueError("the positions do not line up")
        return start, end

    def _stop(self, node, why):
        self.stops.append((self._at(node), why))

    # -- which names can be trusted -----------------------------------------

    def _bindings(self, nodes):
        self.bind, self.pardirs, self.star = {}, {"pardir"}, False

        def add(name, how):
            self.bind.setdefault(name, []).append(how)

        plain = set()
        for node in nodes:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                plain.add(node.targets[0])
                add(node.targets[0].id, ("is", node.value))
        for node in nodes:
            if isinstance(node, ast.Name):
                if not isinstance(node.ctx, ast.Load) and node not in plain:
                    add(node.id, ("other",))
            elif isinstance(node, ast.alias):
                if node.name == "*":
                    self.star = True
                    continue
                if node.name.split(".")[-1] == "pardir" and node.asname:
                    self.pardirs.add(node.asname)  # from os import pardir as up
                holder = self.parent.get(node)
                if isinstance(holder, ast.ImportFrom):  # from os.path import dirname as d
                    add(node.asname or node.name, ("other",) if holder.level else ("from", holder.module, node.name))
                elif node.asname is not None:
                    add(node.asname, ("import", node.name))  # import os.path as p
                else:
                    add(node.name.split(".")[0], ("import", node.name.split(".")[0]))
            elif not isinstance(node, ast.keyword):
                for field in ("name", "arg", "rest"):  # a def, a class, a parameter, `except ... as`, a match
                    if isinstance(getattr(node, field, None), str):
                        add(getattr(node, field), ("other",))
        if self.star:
            for how in self.bind.values():
                how.append(("other",))  # the star import may have set it too

    def _only(self, name, how):
        got = self.bind.get(name)
        return bool(got) and all(one == how for one in got)

    def _dotted(self, node, seen=()):
        """The full name behind `node`, such as "os.path.dirname", else None.

        It reads through `import os.path as p`, `from os.path import dirname as d` and `d = os.path.dirname`.
        A name that is set in two ways, or in a way this script does not follow, has no full name.
        """
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        how = self.bind.get(node.id)
        if not how:  # never set in this file: a builtin such as str, or a module such as os
            base = None if self.star else node.id
        elif any(one != how[0] for one in how):
            return None
        elif how[0][0] == "import":
            base = how[0][1]
        elif how[0][0] == "from":
            base = "%s.%s" % (how[0][1], how[0][2])
        elif how[0][0] == "is" and node.id not in seen:
            base = self._dotted(how[0][1], seen + (node.id,))
        else:
            base = None
        if base is None:
            return None
        dotted = ".".join([base] + parts[::-1])
        for other in ("posixpath", "ntpath"):  # the two modules behind os.path
            if dotted == other or dotted.startswith(other + "."):
                dotted = "os.path" + dotted[len(other):]
        return dotted

    def _func(self, node):
        """The short name of a call this script follows ("join", "dirname", "Path" ...), else None."""
        dotted = self._dotted(node)
        if dotted is None:
            return None
        if dotted.startswith("os.path.") and dotted[8:] in OS_PATH:
            return dotted[8:]
        if dotted == "os.fspath":
            return "fspath"
        if dotted in ("pathlib.Path", "pathlib.PurePath"):
            return "Path"
        return "str" if dotted == "str" else None

    @staticmethod
    def _last(node):
        """The last name of what is called or read: `dirname` for os.path.dirname, p.dirname and dirname."""
        return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None

    # -- following a path ---------------------------------------------------

    def value(self, node):
        """(steps up from the file, the parts after that, firm, area) for a path this script follows, else None."""
        if node not in self.memo:
            self.memo[node] = self._value(node)
        return self.memo[node]

    def _name(self, node):
        how = self.bind.get(node.id)
        if node.id == "__file__":
            return None if how else (0, (), ALL, None)
        if not how or any(one[0] != "is" for one in how):
            return None
        if node.id not in self.named:
            self.named[node.id] = None  # while it is worked out: a name set from itself is not followed
            got = {self.value(one[1]) for one in how}
            self.named[node.id] = got.pop() if len(got) == 1 else None
        return self.named[node.id]

    def _value(self, node):
        if isinstance(node, ast.Name):
            return self._name(node)
        under, step = self._on(node)
        got = step(self.value(under)) if under is not None else None
        if got is not None:
            self.inner.add(under)  # it is a part of a longer path, which is the one that is judged
            if node in self.plain:
                got = got[:3] + ("in",)  # this join is changed, so it will point inside the pack
        return got

    def _on(self, node):
        """(the path that `node` builds on, what `node` does to it), or (None, None) for a form not followed."""
        if isinstance(node, ast.Attribute):
            return (node.value, lambda v: _walk_up(v, 1)) if node.attr == "parent" else (None, None)
        if isinstance(node, ast.Subscript):
            steps = self._steps(node)
            return (self._under(node), lambda v: _walk_up(v, steps)) if steps else (None, None)
        if isinstance(node, ast.BinOp):
            return (node.left, lambda v: _walk_on(v, [node.right])) if isinstance(node.op, ast.Div) else (None, None)
        if not isinstance(node, ast.Call):
            return None, None
        func, args = node.func, node.args
        if isinstance(func, ast.Attribute) and func.attr in SAME_PATH and not args:
            return func.value, lambda v: self._plain(v, func.attr == "resolve")
        if node.keywords:
            return None, None
        if isinstance(func, ast.Attribute) and func.attr == "joinpath":
            return func.value, lambda v: _walk_on(v, args)
        if isinstance(func, ast.Attribute) and func.attr in WITH_NAME and len(args) == 1:
            # the same folder, with another last part: one step up, then a part this script may not know
            return func.value, lambda v: _walk_on(_walk_up(v, 1), args if func.attr == "with_name" else [None])
        name = self._func(func)
        if name in WRAPPERS and len(args) == 1:
            return args[0], lambda v: self._plain(v, name in MAKES_PLAIN)
        if name == "dirname" and len(args) == 1:
            return args[0], lambda v: _walk_up(v, 1)
        if name in ("join", "Path") and args:
            return args[0], lambda v: _walk_on(v, args[1:])
        return None, None

    @staticmethod
    def _plain(value, made_plain):
        """A path after abspath, normpath, realpath or resolve(): its ".." parts are worked out."""
        return value[:2] + (ALL,) + value[3:] if value is not None and made_plain else value

    def _steps(self, node):
        """How many folders up one step goes, 0 for anything else. A step is `.parent`, `.parents[n]`,
        `.parts[:-n]`, dirname(...), split(...)[0] or .with_name(...).
        """
        if isinstance(node, ast.Attribute) and node.attr == "parent":
            return 1
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parts":
            return self._parts_cut(node) or 0
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and type(node.slice.value) is int:
            if isinstance(node.value, ast.Attribute) and node.value.attr == "parents" and 0 <= node.slice.value <= 64:
                return node.slice.value + 1
            if node.slice.value == 0 and isinstance(node.value, ast.Call) and not node.value.keywords \
                    and len(node.value.args) == 1 and self._func(node.value.func) == "split":
                return 1
        if isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1:
            if self._func(node.func) == "dirname" or self._last(node.func) == "dirname":
                return 1  # p.dirname(x) counts too, whatever p is
            if isinstance(node.func, ast.Attribute) and node.func.attr in WITH_NAME:
                return 1
        return 0

    @staticmethod
    def _parts_cut(node):
        """How many folders up X.parts[...] goes: 3 for [:-3], 0 for one name or [1:], None when that is not plain."""
        cut = node.slice
        if not isinstance(cut, ast.Slice) or cut.upper is None:
            return 0
        last = _index(cut.upper)
        plain = last is not None and last < 0 and cut.step is None and (cut.lower is None or _index(cut.lower) == 0)
        return -last if plain else None

    @staticmethod
    def _under(node):
        """The path that one step up starts from."""
        if isinstance(node, ast.Call):
            func = node.func
            return func.value if isinstance(func, ast.Attribute) and func.attr in WITH_NAME else node.args[0]
        if isinstance(node, ast.Attribute):
            return node.value
        return node.value.args[0] if isinstance(node.value, ast.Call) else node.value.value

    def _is_top_step(self, node):
        above = self.parent.get(node)
        if isinstance(above, ast.Attribute) and above.attr in ("parents", "parts") + WITH_NAME:
            above = self.parent.get(above)  # x.parents[n], x.parts[:-n], x.with_name(...)
        elif isinstance(above, ast.Call) and self._func(above.func) == "split":
            above = self.parent.get(above)  # os.path.split(x)[0]
        return not (above is not None and self._steps(above) and self._under(above) is node)

    def _base(self, node):
        """The path that `node` builds on, when `node` itself adds no step up. Else None."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return None if _ups_in([node.right]) else node.left
        if not isinstance(node, ast.Call):
            return None
        func, args = node.func, node.args
        if isinstance(func, ast.Attribute) and func.attr in SAME_PATH and not args:
            return func.value
        if isinstance(func, ast.Attribute) and func.attr == "joinpath":
            return None if _ups_in(args) else func.value
        name = self._func(func)
        if name in WRAPPERS and len(args) == 1:
            return args[0]
        if name in ("join", "Path") and args:
            return None if _ups_in(args[1:]) else args[0]
        return None

    def _from_a_name(self, node):
        """True when a path gets every step up from a name. The line that sets the name is the one judged."""
        while True:
            under = self._base(node)
            if under is None:
                return isinstance(node, ast.Name) and node.id != "__file__"
            node = under

    def _climbs(self, name, node):
        """True when `node` is the path in `name`, one or more folders up: p = p.parent, p = dirname(p)."""
        walked = 0
        while True:
            steps = self._steps(node)
            under = self._under(node) if steps else self._base(node)
            if under is None:
                return walked > 0 and isinstance(node, ast.Name) and node.id == name
            walked, node = walked + steps, under

    def _plain_join(self, node):
        """Note os.path.join(<a folder inside the recipe>, "..", "..", "blocks" or "effects", ...).

        That is the one form this script changes. The ".." parts must reach the top of this repository,
        and nothing after them may walk up again.
        """
        if not (isinstance(node, ast.Call) and not node.keywords and self._func(node.func) == "join" and node.args):
            return
        args = node.args
        base = self.value(args[0])
        if base is None or base[1] or base[0] > self.depth + 1:
            return
        ups = self.depth + 3 - base[0]  # how many ".." reach the top of this repository
        if ups < 2 or len(args) < ups + 2:
            return
        dots, area = args[1:1 + ups], args[1 + ups]
        if not all(isinstance(dot, ast.Constant) and isinstance(dot.value, str) and dot.value == ".." for dot in dots):
            return
        if not (isinstance(area, ast.Constant) and isinstance(area.value, str)
                and area.value.split("/")[0] in ("blocks", "effects")) or _ups_in(args[1 + ups:]):
            return
        if _walk_on(base, args[1:]) is None:
            return
        for arg in args[1:4]:
            self._span(arg)
        gaps = [self.text[self._at(args[n], end=True):self._at(args[n + 1])] for n in (1, 2)]
        if all(re.fullmatch(r"\s*,\s*", gap) for gap in gaps):  # no comment or bracket sits between the parts
            self.plain.add(node)

    def _seen(self, node):
        """True for a path that is followed, and for a name that is set to one and to something else as well."""
        while isinstance(node, ast.JoinedStr) and node.values and isinstance(node.values[0], ast.FormattedValue):
            node = node.values[0].value  # f"{HERE}/x" starts with the path in HERE
        return self.value(node) is not None or (isinstance(node, ast.Name) and any(
            how[0] == "is" and self.value(how[1]) is not None for how in self.bind.get(node.id, ())))

    def _in_the_name(self, path, upper):
        """True when path[:upper] takes off only the end of a file's name, or keeps a first piece such as [:60]."""
        if isinstance(upper, ast.UnaryOp) and isinstance(upper.operand, ast.Call) and len(upper.operand.args) == 1 \
                and self._dotted(upper.operand.func) == "len":
            return _an_ending(upper.operand.args[0])  # [:-len(".mp4")]
        last, got = _index(upper), self.value(path)
        if last is None or last >= 0:
            return last is not None
        name = got[1][-1] if got is not None and got[1] else ""
        return -last < (6 if name is None else len(name))  # a name that is not known: an ending is short

    @staticmethod
    def _names_off(method, args, kept):
        """How many names x.split("/")[:-n], x.rsplit("/", n)[0] or x.rpartition("/")[0] takes off the end of a path.
        None when the number is not written.
        """
        if isinstance(kept, ast.Slice):
            last = 0 if kept.upper is None else _index(kept.upper)
            return -last if last is not None and last <= 0 else None
        if _index(kept) != 0:
            return 0
        if method == "rsplit" and len(args) > 1:
            return _index(args[1])
        if method == "split" and isinstance(args[0], ast.Constant) and args[0].value not in ("/", "\\"):
            return None  # x.split("/recipes/")[0]
        return 1 if method == "rpartition" else 0

    def _taken_apart(self, node):
        """Stop where the text or the parts of a followed path are cut. For another path, only note the line."""
        above, cut, last = self.parent.get(node), None, None
        if isinstance(node, ast.Attribute) and node.attr == "parts":
            if isinstance(above, ast.Subscript):
                cut = node.value if self._parts_cut(above) is None else None
                last = _index(getattr(above.slice, "upper", None))
            elif not isinstance(above, ast.Compare) and self._seen(node.value) \
                    and not (isinstance(above, ast.Call) and self._dotted(above.func) == "len"):
                cut = node.value
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.upper is not None:
            held = [how[1] for how in self.bind.get(getattr(node.value, "id", None), ()) if how[0] == "is"]
            if self._seen(node.value) and not self._in_the_name(node.value, node.slice.upper):
                cut = node.value  # HERE[:-8]
            elif any(getattr(one, "attr", None) == "parts" for one in held) and not isinstance(above, ast.Compare):
                cut, last = node.value, _index(node.slice.upper)  # parts = p.parts, then parts[:-4]
        elif isinstance(node, ast.Call) and node.args and not _an_ending(node.args[0]):
            method, mark = node.func.attr if isinstance(node.func, ast.Attribute) else None, node.args[0]
            gone = method == "replace" and len(node.args) == 2 and (
                isinstance(node.args[1], ast.Constant) and node.args[1].value == "" or _names_shelf(mark))
            if self._dotted(node.func) in CUTTERS:
                cut = next((arg for arg in node.args if self._seen(arg)), None)
            elif method in CUTS or gone:
                kept = above.slice if isinstance(above, ast.Subscript) else None
                written = mark.value if isinstance(mark, ast.Constant) and isinstance(mark.value, str) else ""
                folders = self._dotted(mark) in ("os.sep", "os.path.sep") or re.match(r"[/\\](?:[^:]|$)", written)
                off = self._names_off(method, node.args, kept)
                if self._seen(node.func.value) and not (folders and off == 0 and _index(kept) is not None):
                    cut = node.func.value  # but x.split("/")[-1] is one name
                elif folders and (off is None or off > 1):
                    cut = node.func.value
        if cut is None:
            return
        if self._seen(cut):
            self._stop(node, "the text or the parts of a path are cut here; this script cannot follow where that leads. "
                             "To change the end of a file's name, use os.path.splitext(...) or .with_suffix(...)")
        elif last is None or last < 0:  # .parts[:2] keeps the first names and goes up from nothing
            self.climbs.append(self._at(node))

    def _in_strings(self, nodes):
        """Note each line of code that a string holds, as for a shell or for python -c, where it goes up a folder."""
        for node in nodes:
            if isinstance(node, ast.JoinedStr):
                words = "".join(one.value if isinstance(one, ast.Constant) else "{}" for one in node.values)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and not isinstance(self.parent.get(node), (ast.JoinedStr, ast.Expr)):
                words = node.value
            else:
                continue
            for at, _ in _steps_up(words) if not re.fullmatch(r"[\w.]*", words) else ():  # one word is a name, not code
                place, end = self._at(node), self._at(node, end=True)
                for _ in range(words.count("\n", 0, at)):  # a string over many lines: the line it is on
                    place = self.text.find("\n", place, end) + 1 or place
                self.climbs.append(place)

    def _up_part(self, node):
        """One string that holds a ".." part: a test, a part of a path that was followed, or a stop."""
        above = self.parent.get(node)
        taken = None
        if isinstance(above, ast.BinOp) and isinstance(above.op, ast.Div):
            taken = above
        elif isinstance(above, ast.Call) and node in above.args and (
                self._func(above.func) in ("join", "Path")
                or (isinstance(above.func, ast.Attribute) and above.func.attr == "joinpath")):
            taken = above
        span = self._span(node)
        if taken is None and not (isinstance(node.value, str) and node.value == ".."):
            if isinstance(node.value, bytes) or ".." not in self.text[span[0]:span[1]]:
                self.spans.append(span)
                self._stop(node, 'a ".." path part this script cannot follow')
            return  # else it is a plain string, and the text rules read it
        self.spans.append(span)
        if isinstance(above, (ast.Tuple, ast.List, ast.Set)):
            node, above = above, self.parent.get(above)
        if isinstance(above, ast.Compare):
            return  # a test, such as ".." in parts
        if isinstance(above, ast.Call) and node in above.args and isinstance(above.func, ast.Attribute) \
                and above.func.attr in ("startswith", "endswith"):
            return
        if taken is None or self.value(taken) is None:
            self._stop(node, 'a quoted ".." this script cannot follow')

    # -- climbs that go through names ---------------------------------------

    def _is_dirname(self, node):
        """True for os.path.dirname as a value. After a star import, anything named dirname counts."""
        return self._dotted(node) == "os.path.dirname" or (self.star and self._last(node) == "dirname")

    def _plainly_used(self, node):
        """True when a dirname that is not called on the spot is still followed: handed to a call, or renamed."""
        above = self.parent.get(node)
        if isinstance(above, ast.keyword):
            above = self.parent.get(above)
        if isinstance(above, ast.Call):
            return True  # it is called here, or it is handed to this call
        if isinstance(above, ast.Assign) and above.value is node and len(above.targets) == 1 \
                and isinstance(above.targets[0], ast.Name):
            return self.bind.get(above.targets[0].id) == [("is", node)]  # d = os.path.dirname, set once
        return False

    def _scopes(self, tree):
        """Give each name the function it belongs to, so the `path` of one function is not that of another."""
        self.keys, self.floor, self.matched = {}, set(), []
        comps = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
        funcs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        scopes = comps + funcs + (ast.ClassDef,)

        def split(node):
            """(what a def, a class or a comprehension runs in its own scope, what it runs in the one around it)."""
            if isinstance(node, ast.ClassDef):
                return node.body, node.bases + [k.value for k in node.keywords] + node.decorator_list
            if isinstance(node, funcs):
                a = node.args
                around = a.defaults + [d for d in a.kw_defaults if d is not None] + getattr(node, "decorator_list", [])
                return (node.body if isinstance(node.body, list) else [node.body]), around
            own = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
            for n, gen in enumerate(node.generators):
                own += [gen.target] + gen.ifs + ([gen.iter] if n else [])
            return own, [node.generators[0].iter]

        def owned(scope, body):
            """(the names that one scope sets, the ones it calls global, the ones it calls nonlocal)."""
            own, far, near, todo = set(), set(), set(), list(body)
            if isinstance(scope, funcs):
                own.update(p.arg for p in self._params(scope))
            while todo:
                node = todo.pop()
                if isinstance(node, scopes):
                    own.add(getattr(node, "name", None))
                    todo.extend(split(node)[1])
                    if isinstance(node, comps) and not isinstance(scope, comps):  # a := in it sets a name out here
                        own.update(n.target.id for n in ast.walk(node)
                                   if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name))
                    continue
                if isinstance(node, ast.Global):
                    far.update(node.names)
                elif isinstance(node, ast.Nonlocal):
                    near.update(node.names)
                elif isinstance(node, ast.NamedExpr) and isinstance(scope, comps):
                    todo.append(node.value)
                    continue
                elif isinstance(node, ast.Name):
                    if not isinstance(node.ctx, ast.Load):
                        own.add(node.id)
                elif isinstance(node, ast.alias):
                    own.add((node.asname or node.name).split(".")[0])
                else:
                    own.update(getattr(node, field) for field in ("name", "rest")
                               if isinstance(getattr(node, field, None), str))  # except ... as, a match
                todo.extend(ast.iter_child_nodes(node))
            return own, far, near

        def find(name, chain):
            """The scope that owns `name`, seen from the last scope of `chain`. None is the file itself."""
            for n in range(len(chain) - 1, -1, -1):
                scope, own, far, near = chain[n]
                if name in far:
                    return None
                if name in near:
                    continue  # it belongs to a function further out
                if name in own and not (isinstance(scope, ast.ClassDef) and n != len(chain) - 1):
                    return scope
            return None

        def visit(node, chain):
            if isinstance(node, scopes):
                inside, around = split(node)
                for part in around:
                    visit(part, chain)
                chain = chain + ((node,) + owned(node, inside),)
                if isinstance(node, funcs):
                    for p in self._params(node):
                        self.keys[p] = (node, p.arg)
                        self.floor.add((node, p.arg))
                for part in inside:
                    visit(part, chain)
            elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
                outer = chain
                while outer and isinstance(outer[-1][0], comps):
                    outer = outer[:-1]
                self.keys[node.target] = (find(node.target.id, outer), node.target.id)
                visit(node.value, chain)
            elif isinstance(node, ast.Name):
                self.keys[node] = (find(node.id, chain), node.id)
            else:
                if isinstance(node, getattr(ast, "Match", ())):  # match ... case: the names it sets hold the subject
                    names = [name for case in node.cases for one in ast.walk(case.pattern)
                             for name in (getattr(one, "name", None), getattr(one, "rest", None))
                             if isinstance(name, str)]
                    self.matched.append((node.subject, [(find(name, chain), name) for name in names]))
                for child in ast.iter_child_nodes(node):
                    visit(child, chain)

        for part in tree.body:
            visit(part, ())

    @staticmethod
    def _params(node):
        a = node.args
        return [p for p in getattr(a, "posonlyargs", []) + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if p]

    def _heights(self, tree, nodes):
        """Stop where code may climb out of the recipe folder on a path that `value` could not follow.

        Every value gets a height: 0 is the recipe folder, 1 is the folder above it. A path this script knows
        nothing about is at -1. So one folder up from such a path is let through and two are not, the same as
        for two steps in one expression. A height goes with the value through names, attributes, lists, loops
        and the file's own functions. Inside a function a height is kept as "this far above that parameter",
        so each call is judged by what it passes in. A function goes with a value the same way, so a helper
        that is kept under another name, in a list or handed to a call is still followed. All of it is worked
        out again until nothing rises. A part that is joined on from a variable is taken to add one name.
        """
        self._scopes(tree)
        keys, depth = self.keys, self.depth
        level, merged, returned, sig = {}, {}, {}, {}  # slot -> height; parameter -> number; function -> height
        funcs, inits, binds, gives, defaults, calls, bound = {}, {}, [], [], [], [], set()
        held, other, methods, callers = {}, set(), set(), {}  # parameter -> functions; names set to more than a lambda
        owners = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)

        def register(name, node, table):
            """One of the file's own functions: what it takes, and what it gives back."""
            if node not in sig:
                a = node.args

                def key(p):
                    return keys.get(p, (node, p.arg))

                sig[node] = ([key(p) for p in getattr(a, "posonlyargs", []) + a.args],
                             {p.arg: key(p) for p in a.args + a.kwonlyargs},
                             key(a.vararg) if a.vararg else None, key(a.kwarg) if a.kwarg else None)
                if isinstance(node, ast.Lambda):
                    outs = [node.body]
                else:
                    outs, todo = [], list(node.body)
                    while todo:
                        one = todo.pop()
                        if isinstance(one, (ast.Return, ast.Yield, ast.YieldFrom)) and one.value is not None:
                            outs.append(one.value)
                        if not isinstance(one, owners):
                            todo.extend(ast.iter_child_nodes(one))
                gives.extend((node, one) for one in outs)
                for default in a.defaults + [d for d in a.kw_defaults if d is not None]:
                    defaults.extend((one, default) for one in taken(node))
            if name is not None:
                table.setdefault(name, []).append(node)

        def taken(node):
            """Every parameter of a function."""
            pos, named, star, kw = sig[node]
            return list(dict.fromkeys(pos + list(named.values()) + [one for one in (star, kw) if one]))

        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                register(node.name, node, funcs)
            elif isinstance(node, ast.Lambda):
                register(None, node, funcs)
            elif isinstance(node, ast.ClassDef):
                for part in node.body:
                    if isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.add(part)
                        if part.name in ("__init__", "__new__"):
                            register(node.name, part, inits)  # K(...) calls these
                        elif part.name == "__call__":
                            callers.setdefault(node.name, []).append(part)  # and K(...)(...) calls this one
            elif isinstance(node, ast.Assign):
                binds.extend((target, node.value) for target in node.targets)
                if isinstance(node.value, ast.Lambda):
                    for target in node.targets:
                        register(self._last(target), node.value, funcs)  # up = lambda p: ...
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)):
                if node.value is not None:
                    binds.append((node.target, node.value))
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                binds.append((node.target, node.iter))
            elif isinstance(node, ast.withitem):
                if node.optional_vars is not None:
                    binds.append((node.optional_vars, node.context_expr))
            elif isinstance(node, ast.Call):
                calls.append(node)

        def slots(target):
            """The names, attributes and lists that a value put into `target` ends up in."""
            if isinstance(target, ast.Name):
                key = keys.get(target, (None, target.id))
                return [key, ("attr", target.id)] if isinstance(key[0], ast.ClassDef) else [key]
            if isinstance(target, ast.Attribute):
                return [("attr", target.attr)]
            if isinstance(target, (ast.Subscript, ast.Starred)):
                return slots(target.value)
            if isinstance(target, (ast.Tuple, ast.List)):
                return [slot for one in target.elts for slot in slots(one)]
            return []

        def flat(number):
            return {None: number} if number > BOTTOM else {}

        def number(form):
            """A height as one number: each parameter counts as the highest value any call gives it."""
            best = BOTTOM
            for sym, off in form.items():
                if not _is_fn(sym):
                    best = max(best, off if sym is None else merged.get(sym, UNKNOWN) + off)
            return max(BOTTOM, min(TOP, best))

        def fns(form):
            """The functions that a value may be: the file's own, and "dirname" for os.path.dirname."""
            out = []
            for sym in form:
                for fn in [sym[1]] if _is_fn(sym) else held.get(sym, ()) if sym is not None else ():
                    if fn not in out:
                        out.append(fn)
            return out

        def marks(node, name):
            """What a name or an attribute may be as a function."""
            out = {("fn", fn): 0 for fn in funcs.get(name, ())}
            if self._is_dirname(node):
                out[("fn", "dirname")] = 0
            return out

        def callees(call):
            """(the functions that one call may run, True when it is one of the file's own and nothing else)."""
            func = call.func
            last = self._last(func)
            if isinstance(func, ast.Name) and last in funcs and keys.get(func, (None, last)) not in other:
                return list(funcs[last]), True
            return fns(h(func)), False

        def get(slot):
            form = level.get(slot, {})
            if slot[0] == "attr":
                return form
            if slot in self.floor:
                return _highest(form, {slot: 0})  # a parameter: whatever the call passes in
            return form if slot in bound else flat(UNKNOWN)

        def given_back(name):
            """What the file's own functions of this name give back, when no one call is looked at."""
            return _highest(*[returned.get(fn, {}) for fn in funcs.get(name, ())])

        memo = {}

        def h(node):
            if node not in memo:
                memo[node] = {}  # while it is worked out
                memo[node] = work(node)
            return memo[node]

        def most(some):
            return _highest(*[h(one) for one in some])

        def work(node):
            pathy = (ast.Name, ast.Attribute, ast.Subscript, ast.BinOp, ast.Call)
            got = self.value(node) if isinstance(node, pathy) else None
            if got is None:
                return loose(node)
            tail = got[1]
            held = max(sum(part is not None for part in tail), 1 if tail else 0)
            at = flat((got[0] - depth - 1 if got[3] is None else 0) - held)
            return _highest(at, loose(node)) if None in tail else at  # a part from a variable may start a new path

        def joined(parts):
            """A path made of parts. Each part after a part takes that part one name down, or more."""
            best = {}
            for n, part in enumerate(parts):
                after = [one for one in parts[n + 1:] if not isinstance(one, ast.Starred)]
                names = sum(_plain_names(one.value) for one in after if isinstance(one, ast.Constant))
                best = _highest(best, _raised(h(part), -max(names, 1 if after else 0)))
            return best

        def passed(fn, call, obj):
            """What each parameter of one of the file's functions holds in one call."""
            pos, named, star, kw = sig[fn]
            out = {}
            if (obj is not None or fn in methods) and pos and pos[0][1] in ("self", "cls"):
                out[pos[0]] = h(obj) if isinstance(obj, ast.AST) else {}
                pos = pos[1:]
            pairs = [(pos[n] if n < len(pos) else star, arg) for n, arg in enumerate(call.args)]
            pairs += [(named.get(k.arg, kw) if k.arg else None, k.value) for k in call.keywords]
            if any(key is None or isinstance(arg, ast.Starred) for key, arg in pairs):
                everything = most(call.args + [k.value for k in call.keywords])
                return {key: everything for key in taken(fn)}  # it cannot be told which goes where
            for key, arg in pairs:
                out[key] = _highest(out.get(key, {}), h(arg))
            return out

        def filled(form, mapping):
            """A height that a function gives back, with what one call passes in put in place of its parameters."""
            out = {}
            for sym, off in form.items():
                out = _highest(out, _raised(mapping[sym], off) if sym in mapping else {sym: off})
            return out

        def called(node):
            func, given = node.func, node.args + [k.value for k in node.keywords]
            last, short, dotted = self._last(func), self._func(func), self._dotted(func)
            method = func.attr if isinstance(func, ast.Attribute) else None
            if short in ("dirname", "split") or last == "dirname":
                return _raised(most(given) if given else flat(UNKNOWN), 1)
            if method in WITH_NAME:
                return h(func.value)  # the same folder, with another last part
            if method in SAME_PATH + ("expanduser",) and not given:
                return h(func.value)
            if short in WRAPPERS and len(given) == 1:
                return h(given[0])
            if short in ("join", "Path") and not node.keywords:
                return joined(node.args) if node.args else flat(UNKNOWN)
            if method == "joinpath" and not node.keywords:
                return joined([func.value] + node.args)
            mine, sure = callees(node)
            own = {}
            for fn in mine:
                if fn == "dirname":
                    own = _highest(own, _raised(_highest(most(given), flat(UNKNOWN)), 1))
                else:
                    own = _highest(own, filled(returned.get(fn, {}), passed(fn, node, func.value if method else None)))
            if sure:
                return own  # one of the file's own functions, and nothing else has that name
            for fn in inits.get(last, ()):  # K(...) may give back what K.__new__ gives back
                own = _highest(own, filled(returned.get(fn, {}), passed(fn, node, True)))
            if not mine and (dotted in GIVES_DATA or (method in READS and dotted is None)):
                return flat(UNKNOWN)  # what a file holds, or a last name: not the path that was passed in
            if last in ORDERS:  # what key= gives back is used to put things in order, and is not given back
                given = node.args + [k.value for k in node.keywords if k.arg != "key"]
            best = _highest(own, most(given), flat(UNKNOWN), {("fn", fn): 0 for fn in callers.get(last, ())})
            if method is not None and dotted is None:
                best = _highest(best, h(func.value))  # what a method gives back may be the thing it is called on
            for one in given:  # a function that is handed over is taken as called on the rest
                for fn in fns(h(one)):
                    if fn == "dirname":
                        rest = _highest(most([each for each in given if each is not one]), flat(UNKNOWN))
                        best = _highest(best, _raised(rest, REACH if last in FEEDS_BACK else 1))
                    else:
                        best = _highest(best, returned.get(fn, {}))
            return best

        def loose(node):
            """The height of a value by how it is written, when its path was not followed."""
            if isinstance(node, ast.Constant):
                return flat(_written_height(node.value))
            if isinstance(node, ast.Name):
                return _highest(get(keys.get(node, (None, node.id))), marks(node, node.id))
            if isinstance(node, ast.Attribute):
                if node.attr == "parent":
                    return _raised(h(node.value), 1)
                if node.attr == "parents":  # every folder above
                    return flat(TOP)
                if node.attr in ("name", "stem", "suffix"):
                    return flat(UNKNOWN)  # a last part: a name, not a folder
                return _highest(h(node.value), get(("attr", node.attr)), given_back(node.attr), flat(UNKNOWN),
                                marks(node, node.attr))
            if isinstance(node, ast.Subscript):
                steps = self._steps(node)
                if steps:
                    return _raised(h(self._under(node)), steps)
                if isinstance(node.value, ast.Call) and self._func(node.value.func) == "split" \
                        and _index(node.slice) in (1, -1):
                    return flat(UNKNOWN)  # the last part
                return h(node.value)
            if isinstance(node, ast.BinOp):
                if isinstance(node.op, ast.Div):
                    return joined([node.left, node.right])
                if isinstance(node.op, ast.Add) and isinstance(node.right, ast.Constant) \
                        and _names_below(node.right.value):
                    return _raised(h(node.left), -_names_below(node.right.value))  # HERE + "/out/x.png"
                return _highest(h(node.left), h(node.right))
            if isinstance(node, ast.JoinedStr):  # f"{HERE}/out/x.png"
                parts, best = [v.value if isinstance(v, ast.FormattedValue) else v for v in node.values], {}
                for n, part in enumerate(parts):
                    below = sum(_names_below(one.value) for one in parts[n + 1:] if isinstance(one, ast.Constant))
                    best = _highest(best, _raised(h(part), -below))
                return best
            if isinstance(node, ast.Call):
                return called(node)
            if isinstance(node, ast.Lambda):
                return _highest(returned.get(node, {}), {("fn", node): 0})
            if isinstance(node, ast.IfExp):
                return _highest(h(node.body), h(node.orelse))
            if isinstance(node, ast.Compare) or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
                return {}  # yes or no, not a path
            if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
                return h(node.elt)
            if isinstance(node, ast.DictComp):
                return _highest(h(node.key), h(node.value))
            return most([child for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)])

        moved = [False]

        def lift(table, slot, form):
            old = table.get(slot, {})
            new = _highest(old, form)
            if new != old:
                table[slot], moved[0] = new, True

        def put(target, form):
            for slot in slots(target):
                lift(level, slot, form)

        def reach(key, form):
            """A parameter is passed this height, and these functions, by one call."""
            top = number(form)
            if top > merged.get(key, UNKNOWN):
                merged[key], moved[0] = top, True
            for fn in fns(form):
                if fn not in held.setdefault(key, []):
                    held[key].append(fn)
                    moved[0] = True

        stores = {call for call in calls if isinstance(call.func, ast.Attribute) and call.func.attr in STORES}
        for target, value in binds:
            bound.update(slots(target))
            if not isinstance(value, ast.Lambda):
                other.update(slots(target))  # `up = lambda p: ...` alone leaves `up` a function of this file
        for call in stores:
            bound.update(slots(call.func.value))
            other.update(slots(call.func.value))
        for _, names in self.matched:
            bound.update(names)
            other.update(names)

        for _ in range(MAX_PASSES):
            memo.clear()
            moved[0] = False
            for target, value in binds:
                pair = isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, ast.Call)
                if pair and len(target.elts) == 2 and self._func(value.func) == "split":
                    put(target.elts[0], h(value))  # head, tail = os.path.split(x)
                    put(target.elts[1], flat(UNKNOWN))
                elif pair and len(target.elts) == 3 and self._dotted(value.func) == "os.walk":
                    put(target.elts[0], h(value))  # for folder, folders, files in os.walk(x)
                    put(target.elts[1], flat(UNKNOWN))
                    put(target.elts[2], flat(UNKNOWN))
                else:
                    put(target, h(value))
            for fn, value in gives:
                lift(returned, fn, h(value))
            for key, default in defaults:
                reach(key, h(default))
            for subject, names in self.matched:
                for slot in names:
                    lift(level, slot, h(subject))
            for call in calls:
                given = call.args + [k.value for k in call.keywords]
                last = self._last(call.func)
                method = isinstance(call.func, ast.Attribute)
                if call in stores:
                    put(call.func.value, most(given))  # a list keeps what is put into it
                for fn in callees(call)[0]:
                    if fn != "dirname":
                        for key, form in passed(fn, call, call.func.value if method else None).items():
                            reach(key, form)
                for fn in inits.get(last, ()):
                    for key, form in passed(fn, call, True).items():
                        reach(key, form)
                for one in given:  # a function that is handed over is taken as called on the rest
                    takers = [fn for fn in fns(h(one)) if fn != "dirname"]
                    if takers:
                        rest = most([each for each in given if each is not one])
                        for fn in takers:
                            top = _highest(rest, returned.get(fn, {})) if last in FEEDS_BACK else rest
                            for key in taken(fn):  # reduce feeds what comes back in again
                                reach(key, top)
            if not moved[0]:
                break
        else:
            self.stops.append((0, "the names in this file are set from each other too many times for this "
                                  "script to follow"))
            return

        taken_lines = {_line(self.text, at) for at, _ in self.stops}
        for node in nodes:
            above, up = self.parent.get(node), False
            if isinstance(node, ast.Attribute):
                up = node.attr == "parent"
            elif isinstance(node, ast.Subscript):
                up = bool(self._steps(node))
            elif isinstance(node, ast.Call):
                up = self._last(node.func) == "dirname" or self._func(node.func) == "dirname" \
                    or (self._func(node.func) == "split"
                        and not (isinstance(above, ast.Subscript) and _index(above.slice) in (1, -1))) \
                    or "dirname" in callees(node)[0] \
                    or any("dirname" in fns(h(one)) for one in node.args + [k.value for k in node.keywords])
            if not up or self.value(node) is not None or _line(self.text, self._at(node)) in taken_lines:
                continue
            if number(h(node)) >= 1:
                self._stop(node, "code that may walk up out of the recipe folder, on a path this script cannot "
                                 "follow")
            else:
                self.loose.append(self._at(node))  # one step up from a path that is not known: let through

    # -- reading the whole file ---------------------------------------------

    def _read(self, tree):
        text = self.text
        self.starts = [0] + [m.end() for m in re.finditer(r"\r\n|\r|\n", text)]
        nodes = list(ast.walk(tree))
        self.parent = {}
        for node in nodes:
            for child in ast.iter_child_nodes(node):
                self.parent[child] = node
        self._bindings(nodes)
        self.plain, self.memo, self.named, self.inner = set(), {}, {}, set()
        paths = [n for n in nodes if isinstance(n, (ast.Name, ast.Attribute, ast.Subscript, ast.BinOp, ast.Call))]
        for node in paths:
            self._plain_join(node)

        self.memo, self.named, self.inner = {}, {}, set()  # worked out again, now the joins to change are known
        for node in paths:
            self.value(node)
        for node in paths:
            got = self.value(node)
            if got is not None and node not in self.inner and not isinstance(node, ast.Name) \
                    and not self._from_a_name(node):
                if got[3] == "out":
                    self._stop(node, "code that walks up out of blocks/ or effects/. Only those two folders are copied")
                elif got[3] is None and got[0] > self.depth + 1:
                    if got[0] == self.depth + 3 and got[1][:1] in (("blocks",), ("effects",)):
                        self._stop(node, "code that walks up from its own file to above the recipe folder. It reaches "
                                         "%s/ in a form this script does not change: it changes only os.path.join("
                                         "HERE, \"..\", ..., \"%s\", ...) on one line" % (got[1][0], got[1][0]))
                    else:
                        self._stop(node, "code that walks up from its own file to above the recipe folder")
            if (isinstance(node, ast.Attribute) and node.attr == "pardir") \
                    or (isinstance(node, ast.Name) and node.id in self.pardirs):
                self._stop(node, "`pardir` walks up a folder; this script cannot follow it")
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) \
                    and node.value.attr == "parents" and not self._steps(node):
                self._stop(node, "`.parents[...]` without a plain number; this script cannot follow it")
            if isinstance(node, ast.Attribute) and node.attr == "parents" \
                    and not isinstance(self.parent.get(node), (ast.Subscript, ast.Compare)):
                self._stop(node, "code that walks through every folder above %s"
                                 % ("a path" if self.value(node.value) is None else "its own file"))
            self._taken_apart(node)
            if got is None and self._steps(node) and self._is_top_step(node):
                walked, under = 0, node
                while self._steps(under):
                    walked, under = walked + self._steps(under), self._under(under)
                if walked >= 2:
                    self._stop(node, "code that walks up two or more folders from a path this script cannot follow")
        for node in nodes:
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and self._climbs(target.id, node.value)
                                                    for target in node.targets):
                self._stop(node, "a name set to a folder above itself. Set like that in a loop, it can climb to "
                                 "any folder, so this script cannot follow it")
            if isinstance(node, ast.Constant) and _has_up(node.value):
                self._up_part(node)
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                self.words.append(self._span(node.value))  # a docstring: words, not code
        for node in nodes:
            if isinstance(node, ast.Call) and self._last(node.func) in PICKERS \
                    and any(isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value in WALK_WORDS
                            for arg in node.args):
                self._stop(node, "a step up a folder that is picked by its name in a string; this script cannot "
                                 "follow it")
            if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load) \
                    and self._is_dirname(node) and not self._plainly_used(node):
                self._stop(node, "`dirname` kept as a value; this script cannot follow where it is called")
        self._heights(tree, nodes)
        self._in_strings(nodes)
        for node in sorted(self.plain, key=self._at):
            tail = self.value(node)[1]
            self.edits.append((self._at(node.args[1]), self._at(node.args[3]), ""))
            self.targets.append((self._at(node), tail[0], None if len(tail) < 2 else (tail[1] or "")))
        try:
            for token in tokenize.generate_tokens(io.StringIO(text, newline=None).readline):
                begin = self.starts[token.start[0] - 1] + token.start[1]
                if token.type == tokenize.COMMENT and text[begin:begin + 1] == "#":
                    self.words.append((begin, begin + len(token.string)))
        except (tokenize.TokenError, SyntaxError, ValueError, IndexError):
            pass  # no comment is marked, so a path in one is judged like code


def _md_code(text):
    """The (start, end) spans of a Markdown page that are code as a block: the commands a bot runs.

    That is a fenced block, a line moved in by four spaces or a tab, and <pre>, <code>, <kbd> or <samp>. In
    doubt it is code: a line of a list item that is moved in counts, and so does a fence that is never closed.
    """
    spans, open_at, mark, moved_in, offset = [], None, "", 0, 0
    for raw in text.split("\n"):
        m = FENCE.match(raw)
        if open_at is None:
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):  # ```x``` on one line is not a fence
                open_at, mark, moved_in = offset, m.group(1), m.start(1)
            elif raw.startswith(("    ", "\t")) and raw.strip():
                spans.append((offset, offset + len(raw)))
        elif m and m.group(1)[0] == mark[0] and len(m.group(1)) >= len(mark) and not m.group(2).strip() \
                and m.start(1) <= moved_in + 3:  # moved in further than that, it is a line of the block
            spans.append((open_at, offset + len(raw)))
            open_at = None
        offset += len(raw) + 1
    if open_at is not None:
        spans.append((open_at, len(text)))  # a fence that is never closed runs to the end
    spans.extend(m.span() for m in PRE.finditer(text))
    return spans


def _code_span(text, start, end):
    """The text of the backtick code span that holds text[start:end] on its line. None when it is in no span.

    A backtick with no partner on the line may open a span that ends on another line: then the whole line is
    given, so the caller reads it as code.
    """
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line = text[line_start:len(text) if line_end == -1 else line_end]
    runs = [m.span() for m in re.finditer(r"`+", line)]
    n, alone = 0, False
    while n < len(runs):
        size = runs[n][1] - runs[n][0]
        close = next((k for k in range(n + 1, len(runs)) if runs[k][1] - runs[k][0] == size), None)
        if close is None:
            n, alone = n + 1, True
            continue
        if line_start + runs[n][1] <= start and end <= line_start + runs[close][0]:
            return line[runs[n][1]:runs[close][0]]
        n = close + 1
    return line if alone else None


def change_paths(rel, text, own=True, studio=None):
    """Change the path forms this script knows in one text file. Returns (the new text, a Found).

    In one of the recipe's own files, every ".." path part ends up as one of these. Changed: it is a known
    form and what it points at is copied. Left: the script can show that it stays inside the recipe folder,
    or that it is a test, a web address or the text between two tags, and not a path. Left and counted: a
    Markdown link, words in a Python comment or docstring, or one step up in Python from a path that is not
    known. Anything else is a stop. `studio` holds the names that can be copied; it is None for --check.

    For a file of a copied block or effect (own=False) nothing stops. Only its .md text is changed, because
    its code finds its own folder and that layout stays the same.
    """
    found, edits = Found(), []
    path = PurePosixPath(rel)
    is_md, suffix, depth = rel.endswith(".md"), path.suffix.lower(), len(path.parts) - 1
    is_python = suffix in (".py", ".pyw") or STARTS_PYTHON.match(text) is not None
    python = _Python(text, depth) if own and is_python else None
    if python is not None and not python.ok:
        python = None  # Python cannot parse it, so every rule below reads it as plain text
    fenced = _md_code(text) if is_md else None

    def is_code(at):
        """True in a script, and in a code block of a Markdown page: text that is run, not just read."""
        return fenced is None or any(begin <= at < end for begin, end in fenced)

    def named(start, end, before):
        """True when a page only names the top of this repository in its words, and runs nothing there."""
        if fenced is None or is_code(start) or ASSIGNED.search(before):
            return False
        span = _code_span(text, start, end)
        if span is not None:
            return TOP_ALONE.fullmatch(span.strip()) is not None
        line_end = text.find("\n", end)
        after = text[end:len(text) if line_end == -1 else line_end]
        return not COMMAND_BEFORE.search(before) and not COMMAND_AFTER.match(after)

    def said(at):
        """True in the words of a comment: a note that a block is picked there would point at nothing that runs."""
        if python is not None:
            return python.inside(python.words, at)
        line = text[text.rfind("\n", 0, at) + 1:at]
        if suffix in HOLDS_JS:
            return JS_NOTE.search(line) is not None
        if suffix not in HASH_COMMENTS:
            return False
        m = re.search(r"(?:^|\s)#", line)
        return m is not None and len(re.findall("[\"']", line[:m.end()])) % 2 == 0

    def stop(at, why):
        if python is not None and python.inside(python.words, at):
            found.words += 1  # words in a comment or a docstring: nothing runs them
        else:
            found.stops.append((_line(text, at), "%s  [%s]" % (why, _shown(text, at))))

    for m in UP_RUN.finditer(text):
        start, end = m.start(), m.end()
        levels = m.group(0).count("..")
        if (not own and levels < 2) or (python is not None and python.inside(python.spans, start)):
            continue
        prev, after = text[start - 1:start] if start else "", text[end:end + 1]
        if levels == 1 and prev in QUOTES and after == prev:
            continue  # a quoted "..": it is read further down
        if levels == 1 and prev == ">" and after == "<":
            continue  # the text between two tags, not a path
        if WEB_ADDRESS.search(text[max(0, start - 300):start]):
            continue  # a web address, not a path on this computer
        if own and suffix in HOLDS_JS and (prev in QUOTES or prev == "`") \
                and JS_IMPORT.search(text[max(0, start - 41):start - 1]):
            if levels > depth:  # an import is read from the file's own folder
                stop(start, "an import that reaches above the recipe folder. This script does not change imports")
            continue
        if own and SED_PART.search(text[text.rfind("\n", 0, start) + 1:start]):
            stop(start, 'a ".." inside a search-and-replace pattern. This script cannot tell a pattern from a path')
            continue
        before = text[max(0, start - 64):start]
        batch = suffix in (".bat", ".cmd") and BATCH_SELF.search(before) is not None
        if RECIPE_BASE.search(before):
            base = "recipe"
        elif batch or (suffix in SHELL_SUFFIXES and SHELL_SELF.search(before)) \
                or (suffix == ".ps1" and POWERSHELL_SELF.search(before)):
            base = "self"
        elif prev == "" or prev in PATH_START:
            base = "start"
        else:
            base = "other"

        why = None
        target = _target(text, end) if levels == 2 and base in ("recipe", "start") else None
        if target is not None:
            why = _use(found, target[0], target[1], studio)
            if why is None and not own and studio is not None and target[1] \
                    and target[1] not in studio[target[0]] and target[1] not in studio["shared"]:
                why = "it is not in this repository"  # a copied block's page names something that is not here
            if why is None:
                if own and is_code(start) and not said(start) \
                        and (target[1] == "" or (target[1] is None and not STANDARD_DIR.search(before))):
                    found.picked.append(_line(text, start))  # $NAME, * or the whole folder: no one name is written
                bare = base == "recipe" or rel == "manifest.json"  # CFW takes no ./ in manifest.json
                edits.append((start, end + 1, "" if bare else "./"))  # ../../blocks -> ./blocks
                continue
            why = "a path this script cannot change: " + why
        elif levels == 2 and base == "recipe" and _ends(text, end):
            if not own or named(start, end, before):
                edits.append((start - 1, end, ""))  # $RECIPE_DIR/../.. -> $RECIPE_DIR, in the words of a page
                if own:
                    found.tops.append(_line(text, start))
                continue
            why = ("a path to the top of this repository. Only blocks/ and effects/ are copied, so this script "
                   "cannot tell what is read from there")
        if not own:
            found.links.append(_line(text, start))  # in a copied block's page: it stays as it is
            continue
        if base == "self" and levels <= depth:
            continue  # up from the file's own folder, and still inside the recipe folder
        link = _md_link(text, start, end) if is_md and base == "start" else None
        if link and levels == depth + 2 and _target(text, end) and _use(found, *_target(text, end), studio) is None:
            edits.append((start, end, "/".join([".."] * depth)))  # from the page's own folder: ../../../blocks -> ../blocks
            continue
        if link:
            if link == "target" and levels > depth:
                found.links.append(_line(text, start))
            continue
        sibling = SIBLING_RECIPE.match(text, end) if levels == 1 else None
        if why is not None:
            pass
        elif base == "other":
            why = 'a ".." path part after something this script cannot follow'
        elif sibling:
            why = "a path into another recipe (%s), which is not copied" % sibling.group(1)
        elif levels == 1 and base == "start":
            why = 'a path that starts with "..": this script cannot tell where it starts from'
        else:
            why = "a path that points above the recipe folder"
        stop(start, why)

    for m in ABOVE_RECIPE.finditer(text) if own else ():
        stop(m.start(), "the folder above the recipe folder, found without a \"..\"")
    for m in GLUED_OPTION.finditer(text) if own else ():
        stop(m.start(), 'a ".." glued to an option; this script cannot follow it')
    for m in GLUED_COMMAND.finditer(text) if own and suffix in (".bat", ".cmd") else ():
        stop(m.start(), 'a ".." glued to a command; this script cannot follow it')
    for m in GIT_TOP.finditer(text) if own else ():
        if is_code(m.start()) and (python is not None or not said(m.start())):
            stop(m.start(), "the top of whatever git repository the files are in. In a pack that is not this one")
        elif not is_code(m.start()):
            found.climbs.append(_line(text, m.start()))
    for at, attr in _steps_up(text) if own and python is None else ():
        if not said(at) and not (attr and suffix in HOLDS_JS + STYLES) \
                and (is_code(at) or _code_span(text, at, at + 1)):
            found.climbs.append(_line(text, at))
    for m in PICKED_NAME.finditer(text) if own else ():
        if is_code(m.start()) and not said(m.start()):
            found.picked.append(_line(text, m.start()))

    if own and python is None:
        for m in QUOTED_UP.finditer(text):
            before, after = text[max(0, m.start() - 32):m.start()], text[m.end():m.end() + 16]
            if TEST_LEFT.search(before) or TEST_RIGHT.match(after) \
                    or (TEST_CALL.search(before) and after.lstrip().startswith(")")):
                continue  # a test, not a path
            stop(m.start(), 'a quoted ".." this script cannot follow')
        offset = 0
        for raw in text.split("\n"):
            at, offset = offset, offset + len(raw) + 1
            if "pardir" in raw:
                stop(at, "`pardir` walks up a folder; this script cannot follow it")
            elif PARENT_CHAIN.search(raw) or any(n.strip("0") for n in PARENTS_INDEX.findall(raw)):
                stop(at, "code that walks up two or more folders from a path this script cannot follow")
            elif PARENTS_OTHER.search(raw):
                stop(at, "`.parents[...]` without a plain number; this script cannot follow it")
            elif is_python and WALK_WORD.search(raw):
                stop(at, "a step up a folder in a Python file that Python %d.%d cannot read, so this script cannot "
                         "follow it" % sys.version_info[:2])
    elif own:
        for at, why in python.stops:
            found.stops.append((_line(text, at), "%s  [%s]" % (why, _shown(text, at))))
        for at, area, name in python.targets:
            why = _use(found, area, name, studio)
            if why is not None:
                found.stops.append((_line(text, at), "a path this script cannot change: %s  [%s]"
                                    % (why, _shown(text, at))))
            elif name == "":
                found.picked.append(_line(text, at))  # the name is joined on from a variable
        edits.extend(python.edits)
        found.loose = sorted({_line(text, at) for at in python.loose})
        found.climbs.extend(_line(text, at) for at in python.climbs)

    new = _apply(text, edits)
    if python is not None and python.edits and _parse(new) is None:
        found.stops.append((1, "this script cannot change the paths in this file and keep it valid Python"))
    found.changed = len(edits)
    found.stops = sorted(set(found.stops))
    found.picked = sorted(set(found.picked))
    found.tops = sorted(set(found.tops))
    found.climbs = sorted(set(found.climbs))
    return new, found


def _apply(text, edits):
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def _top_values(text):
    """Each (key, start, end) of a value of the top JSON object of `text`."""
    decoder, spaces = json.JSONDecoder(), " \t\n\r"

    def skip(at):
        while text[at:at + 1] and text[at] in spaces:
            at += 1
        return at

    opens = skip(0)
    if text[opens:opens + 1] != "{":
        raise ValueError("it is not a JSON object")
    at = skip(opens + 1)
    found = []
    while text[at:at + 1] != "}":
        key, at = decoder.raw_decode(text, at)
        at = skip(at)
        if not isinstance(key, str) or text[at:at + 1] != ":":
            raise ValueError("it is not a JSON object")
        start = skip(at + 1)
        _, end = decoder.raw_decode(text, start)
        found.append((key, start, end))
        at = skip(end)
        if text[at:at + 1] == ",":
            at = skip(at + 1)
        elif text[at:at + 1] != "}":
            raise ValueError("it is not a JSON object")
    return found


def set_name_and_version(text, name, version):
    """manifest.json with `recipe` and `recipeVersion` set. Those two values change; every other character stays."""
    want = dict(load_json(text))
    want["recipe"], want["recipeVersion"] = name, version
    try:
        found = _top_values(text)
        edits, missing = [], []
        for key, value in (("recipe", name), ("recipeVersion", version)):
            spans = [(start, end, json.dumps(value)) for one, start, end in found if one == key]
            edits.extend(spans)  # a key that is written twice is set twice: CFW reads the last one
            if not spans:
                missing.append(key)
        if missing:
            raise Stop("manifest.json has no \"%s\" at its top. Write it there with any value. This script sets "
                       "that value and changes nothing else in the file" % "\" and no \"".join(missing))
        new = _apply(text, edits)
        if load_json(new) == want:
            return new
    except ValueError:
        pass
    raise Stop("manifest.json: this script could not set the name and the version and keep the rest as it is written")


# ---------------------------------------------------------------------------
# Checking a set of files
# ---------------------------------------------------------------------------

def check_files(entries, read):
    """Why CFW would refuse this set of files: (file problems, manifest problems, the manifest or None).

    `entries` are (path, size) pairs; `read(path)` gives bytes.
    """
    problems, issues = [], []
    paths = [path for path, _ in entries]
    total = sum(size for _, size in entries)
    if len(entries) > MAX_FILES:
        problems.append("%d files. CFW takes at most %d" % (len(entries), MAX_FILES))
    if total > MAX_TREE_BYTES:
        problems.append("%s in all. CFW takes at most 15 MiB" % mib(total))
    for path, size in entries:
        why = path_problem(path)
        if why:
            problems.append("%s: %s" % (path, why))
        elif forbidden_path(path):
            problems.append("%s: CFW never stores a file or folder with this name" % path)
        if size > MAX_FILE_BYTES:
            problems.append("%s is %s. CFW takes at most 2 MiB for one file" % (path, mib(size)))
    problems.extend(alias_problems(paths))
    for path, size in entries:
        hit = scan_bytes_for_keys(read(path)) if size <= MAX_FILE_BYTES else None
        if hit:
            problems.append(key_problem(path, hit))

    manifest = None
    if "SKILL.md" not in paths:
        problems.append("SKILL.md is missing at the top of the folder")
    if "manifest.json" not in paths:
        problems.append("manifest.json is missing at the top of the folder")
        return problems, issues, None
    text = as_text(read("manifest.json"))
    try:
        if text is None:
            raise ValueError("it is not UTF-8 text")
        manifest = load_json(text)
    except (ValueError, RecursionError) as err:
        problems.append("manifest.json cannot be read as JSON: %s" % err)
        return problems, issues, None
    issues.extend(manifest_problems(manifest))
    if issues and schema_problems(manifest):
        return problems, issues, None
    for i, step in enumerate(manifest["steps"]):
        rel = step.get("instructions")
        if rel is None:
            continue
        if rel not in paths:
            issues.append("manifest.json steps[%d].instructions: %s is not in the folder" % (i, rel))
        elif as_text(read(rel)) is None:
            issues.append("%s is not UTF-8 text, or it holds a NUL character. CFW reads step files as text" % rel)
    return problems, issues, manifest


# ---------------------------------------------------------------------------
# Pack
# ---------------------------------------------------------------------------

def _same(one, other):
    try:
        return os.path.samefile(str(one), str(other))
    except OSError:
        return False


def _below(path, folder):
    """The names from `folder` down to `path`, when `path` is that folder or is inside it. Else None.

    It asks the disk, not the spelling: on a Mac or Windows disk /Tmp/X and /tmp/x are one folder, and one
    folder can have two paths. `path` need not be there yet; `folder` must be.
    """
    names, here = [], path
    while True:
        if _same(here, folder):
            return names[::-1]
        if here.parent == here:
            return None
        names.append(here.name)
        here = here.parent


def _spelled(base, rel):
    """True when `rel` names a file or folder under `base` with exactly these letters."""
    here = base
    for part in rel.split("/"):
        try:
            if part not in os.listdir(str(here)):
                return False
        except OSError:
            return False
        here = here / part
    return True


def _chosen(values, label, where, base, copied_from=None):
    """The paths given to --leave-out or --keep-as-is, each checked against the disk, letter for letter."""
    chosen = {(p.replace(os.sep, "/") if os.sep != "/" else p).strip("/") for p in values}
    for rel in sorted(chosen):
        parts = rel.split("/")
        copied = copied_from is not None and parts[0] in ("blocks", "effects")
        plain = rel and "\x00" not in rel and not any(part in ("", ".", "..") for part in parts)
        if not plain or (copied and len(parts) < 2) or not _spelled(copied_from if copied else base, rel):
            raise Stop("%s %s: there is no such path in %s. Spell it as it is on the disk, letter case too"
                       % (label, rel, "this repository" if copied else where))
    return chosen


def _some(items, most=6):
    """A short list for one line of the report."""
    items = list(items)
    return ", ".join(items[:most]) + (" and %d more" % (len(items) - most) if len(items) > most else "")


def _template_name(root):
    """The recipe name written in recipes/_template/manifest.json: a placeholder, not a template. None if unknown."""
    try:
        m = load_json((root / "recipes" / "_template" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return m["recipe"] if isinstance(m, dict) and isinstance(m.get("recipe"), str) else None


def _names(root, area, prefix):
    """The real folders of blocks/ or effects/. A link is not one of them."""
    base = root / area
    if _is_link(base):
        raise Stop("%s/ in this repository is a link. This script copies no links" % area)
    if not base.is_dir():
        return set()
    return {p.name for p in base.glob(prefix + "*") if p.is_dir() and not _is_link(p)}


def pack(args, root):
    notes, tree, modes = [], {}, {}
    if not args.recipe:
        raise Stop("name the recipe folder to pack, for example recipes/r-carousel")
    for flag, value, pattern, shape in (
            ("--name", args.name, RECIPE_NAME, "my- then 2 to 61 small letters, digits or -, for example my-weekly-tips"),
            ("--version", args.version, VERSION_LABEL, "the whole number CFW gave you, for example 1")):
        if value is None or not pattern.fullmatch(value):
            raise Stop("%s must be %s" % (flag, shape))
    if args.commit is not None and not COMMIT.fullmatch(args.commit):
        raise Stop("--commit must be the 40-character commit you read this repository at")
    if args.template is not None and not TEMPLATE_NAME.fullmatch(args.template):
        raise Stop("--from must be a template name, for example r-carousel")
    if not args.out:
        raise Stop("--out must name the new folder to write")

    source = Path(args.recipe)
    if _is_link(source):
        raise Stop("%s is a link. Name the real recipe folder" % args.recipe)
    if not source.is_dir():
        raise Stop("%s is not a folder" % args.recipe)
    source = source.resolve()
    if _is_link(Path(args.out)):
        raise Stop("--out is a link. Name the real folder, so it is plain where the files go: %s" % args.out)
    out = Path(args.out).resolve()
    if _below(out, root) is not None:
        raise Stop("--out is inside this repository. A packed recipe is a brand's own work: write it outside")
    if _below(out, source) is not None or _below(source, out) is not None:
        raise Stop("--out and the recipe folder must not be inside each other")
    if out.exists() and (not out.is_dir() or os.listdir(str(out))):
        raise Stop("--out must be a new folder or an empty one: %s" % out)

    # A path of the recipe folder, or for --leave-out one under blocks/ or effects/ as it would be packed.
    leave_out = _chosen(args.leave_out, "--leave-out", "the recipe folder", source, copied_from=root)
    keep_as_is = _chosen(args.keep_as_is, "--keep-as-is", "the recipe folder", source)
    if leave_out & {"manifest.json", "SKILL.md"}:
        raise Stop("manifest.json and SKILL.md cannot be left out: every recipe needs them")

    own, left = walk(source, leave_out=leave_out, label=source.name)
    for name in ("manifest.json", "SKILL.md"):
        if name not in own:
            raise Stop("%s has no %s at its top. It is not a recipe folder" % (source.name, name))
    packed_already = sorted({rel.split("/")[0] for rel in own} & {"blocks", "effects"})
    if packed_already:
        raise Stop("%s already holds %s/. It looks packed: use --check on it" % (source.name, "/, ".join(packed_already)))

    blocks_here, effects_here = _names(root, "blocks", "b-"), _names(root, "effects", "e-")
    studio = {"blocks": blocks_here, "effects": effects_here,
              "shared": {name for name in SHARED_EFFECTS if (root / "effects" / name).exists()}}
    stops, picked, tops, loose, climbs, links, changed, words = [], [], [], [], [], [], 0, 0
    reached, blocks, effects = set(), set(), set()
    reasons = {}

    def want(found, known, name, kind, why):
        if name in known:
            found.add(name)
            reasons.setdefault(name, why)
        elif re.fullmatch(r"[A-Za-z0-9_-]+", name) and _is_link(root / (kind + "s") / name):
            stops.append("%ss/%s is a link. This script copies no links" % (kind, name))
        else:
            stops.append("%s names the %s %s, which is not in this repository" % (why, kind, name))

    manifest_text = as_text(read_file(own["manifest.json"], "manifest.json"))
    try:
        if manifest_text is None:
            raise ValueError("it is not UTF-8 text")
        manifest = load_json(manifest_text)
        if not isinstance(manifest, dict):
            raise ValueError("it is not a JSON object")
    except (ValueError, RecursionError) as err:
        raise Stop("manifest.json cannot be read as JSON: %s" % err)

    for rel in sorted(own):
        data = read_file(own[rel], rel)
        modes[rel] = file_mode(own[rel])
        text = as_text(data)
        tree[rel] = data
        kept = any(rel == k or rel.startswith(k + "/") for k in keep_as_is)
        if text is None:
            if not kept and not_read(rel, data):
                stops.append("%s %s, or keep it with --keep-as-is" % (rel, not_read(rel, data)))
            continue
        if not kept:
            new, got = change_paths(rel, text, studio=studio)
            stops.extend("%s:%d: %s" % (rel, line, why) for line, why in got.stops)
            changed, words = changed + got.changed, words + got.words
            links.extend("%s:%d" % (rel, line) for line in got.links)
            reached |= got.reached
            picked.extend("%s:%d" % (rel, line) for line in got.picked)
            tops.extend("%s:%d" % (rel, line) for line in got.tops)
            loose.extend("%s:%d" % (rel, line) for line in got.loose)
            climbs.extend("%s:%d" % (rel, line) for line in got.climbs)
            for name in sorted(got.blocks):
                want(blocks, blocks_here, name, "block", rel)
            for name in sorted(got.effects):
                want(effects, effects_here, name, "effect", rel)
            tree[rel] = new.encode("utf-8")
        # Named blocks and effects are copied for a kept file too: its paths stay, its needs do not.
        if EFFECTS_REF.search(text) or "EFFECTS_DIR" in text:
            reached.add("effects")
        for name in BLOCK_REF.findall(text) + BLOCK_VAR.findall(text):
            want(blocks, blocks_here, name, "block", rel)
        for name in EFFECT_NAME.findall(text):
            if name in effects_here:
                effects.add(name)
                reasons.setdefault(name, rel)
        for name in (BLOCK_PATH if rel.endswith(".md") else BLOCK_WORD).findall(text):
            if name in blocks_here:  # named with no path this script knows, so no path was changed for it
                blocks.add(name)
                reasons.setdefault(name, rel)
    try:
        tree["manifest.json"] = set_name_and_version(tree["manifest.json"].decode("utf-8"),
                                                     args.name, args.version).encode("utf-8")
    except RecursionError:
        raise Stop("manifest.json is nested too deep to write again")

    for step in manifest.get("steps") if isinstance(manifest.get("steps"), list) else []:
        uses = step.get("uses") if isinstance(step, dict) else None
        for name in uses if isinstance(uses, (list, dict)) else []:
            if isinstance(name, str) and name.startswith("b-"):
                want(blocks, blocks_here, name, "block", "manifest.json")
    listed = manifest.get("effects")
    for name in listed if isinstance(listed, list) else []:
        if isinstance(name, str):
            want(effects, effects_here, name, "effect", "manifest.json")
    for name in args.block:
        want(blocks, blocks_here, name, "block", "--block")
    for name in sorted(effects_here) if args.all_effects else args.effect:
        want(effects, effects_here, name, "effect", "--all-effects" if args.all_effects else "--effect")
    dropped = {n for n in blocks if "blocks/" + n in leave_out} | {n for n in effects if "effects/" + n in leave_out}
    left.extend(sorted("%s/%s/" % ("blocks" if n in blocks else "effects", n) for n in dropped))
    blocks, effects = blocks - dropped, effects - dropped

    def copy_in(folder, dest, label):
        """Copy one block, effect or shared folder. Only its .md text is changed."""
        nonlocal changed
        inner = {rel[len(dest) + 1:] for rel in leave_out if rel.startswith(dest + "/")}
        kept, skipped = walk(folder, leave_out=inner, label=label)
        texts = []
        for rel in sorted(kept):
            target = "%s/%s" % (dest, rel)
            data = read_file(kept[rel], target)
            text = as_text(data)
            if text is not None:
                texts.append(text)
                if rel.endswith(".md"):
                    new, got = change_paths(target, text, own=False, studio=studio)
                    changed, data = changed + got.changed, new.encode("utf-8")
                    links.extend("%s:%d" % (target, line) for line in got.links)
            tree[target], modes[target] = data, file_mode(kept[rel])
        left.extend("%s/%s" % (dest, rel) for rel in skipped)
        return texts

    done, not_here = set(), set()
    while blocks - done:  # a block can name another block, so follow those too
        name = sorted(blocks - done)[0]
        done.add(name)
        for text in copy_in(root / "blocks" / name, "blocks/" + name, "blocks/" + name):
            for other in BLOCK_NEAR.findall(text):
                if other == name:
                    continue
                if other not in blocks_here:
                    if _is_link(root / "blocks" / other):
                        stops.append("blocks/%s is a link. This script copies no links" % other)
                    else:
                        not_here.add("blocks/%s names %s" % (name, other))
                    continue
                if "blocks/" + other in leave_out:
                    if other not in dropped:
                        dropped.add(other)
                        left.append("blocks/%s/" % other)
                    continue
                blocks.add(other)
                reasons.setdefault(other, "blocks/" + name)
            if EFFECTS_REF.search(text) or "EFFECTS_DIR" in text or EFFECTS_JOIN.search(text):
                reached.add("effects")
    for name in sorted(effects):
        copy_in(root / "effects" / name, "effects/" + name, "effects/" + name)
    if effects or "effects" in reached:
        for name in SHARED_EFFECTS:
            path = root / "effects" / name
            if "effects/" + name in leave_out:
                left.append("effects/" + name + ("/" if path.is_dir() else ""))
                continue
            if _is_link(path):
                raise Stop("effects/%s is a link. This script copies no links" % name)
            if path.is_dir():
                copy_in(path, "effects/" + name, "effects/" + name)
            elif path.is_file():
                tree["effects/" + name], modes["effects/" + name] = read_file(path, "effects/" + name), file_mode(path)
        if not (root / "effects" / "fx").is_dir():
            stops.append("this repository has no effects/fx folder, which the effects need")
        notes.append("Effect models are not copied. effects/scripts/download_models.sh fetches them on the "
                     "computer that runs the recipe. This script did not run it.")
    licence = root / "LICENSE"
    if _is_link(licence):
        stops.append("LICENSE in this repository is a link. This script copies no links")
    elif "STUDIO-LICENSE" not in tree:
        if licence.is_file():
            tree["STUDIO-LICENSE"], modes["STUDIO-LICENSE"] = read_file(licence, "LICENSE"), MODE_PLAIN
        else:
            notes.append("This repository has no LICENSE file, so the pack holds no STUDIO-LICENSE.")
    if not_here:
        notes.append("%s, which is not a block of this repository. Nothing was copied for it."
                     % "; ".join(sorted(not_here)))

    entries = [(rel, len(tree[rel])) for rel in sorted(tree)]
    refused, problems, checked = check_files(entries, lambda rel: tree[rel])
    if stops:  # said together with what CFW would refuse, so one run shows all of it
        raise Stop(sorted(set(stops)) + refused, hint=PATH_HINT + (" " + FILE_HINT if refused else ""))
    left = [rel for rel in left if rel.rstrip("/").rsplit("/", 1)[-1] not in JUNK_NAMES]
    if refused:  # nothing CFW never stores is written, so it cannot be sent by mistake
        raise Stop(refused, hint=FILE_HINT)

    out.mkdir(parents=True, exist_ok=True)
    for rel in sorted(tree):
        target = out.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as handle:
            handle.write(tree[rel])
        os.chmod(target, modes[rel])

    template = args.template
    below = _below(source, root / "recipes")
    if template is None and below:
        inside_recipes = "/".join(below)
        template = inside_recipes if inside_recipes.startswith("r-") else "recipes/" + inside_recipes
    if template is None and _named(manifest.get("recipe"), re.compile(r"r-[a-z0-9][a-z0-9-]*")):
        # A copy made outside this repository. The name still in it must be a template that is here.
        if (root / "recipes" / manifest["recipe"] / "manifest.json").is_file():
            template = manifest["recipe"]
        elif manifest["recipe"] == _template_name(root):
            template = "recipes/_template"  # the starter's own name is a placeholder, not a template
    if template is not None and not TEMPLATE_NAME.fullmatch(template):
        template = None
    commit = args.commit or studio_commit(root)
    if args.commit is None and commit is not None:
        notes.append("The commit is this checkout's HEAD. Files changed after that commit are in the pack "
                     "but not in that commit.")
    came_from = {"kind": "template", "name": template, "commit": commit} if template and commit else None
    if came_from is None:
        notes.append("cameFrom is not known: pass --from with the template name and --commit with the "
                     "40-character commit you read. If you started from a built-in CFW recipe and not from this "
                     "repository, leave both out and write cameFrom as the CFW bot guide says.")
    if picked:
        notes.append("A variable or a pattern picks the block or effect at %s, or the path there is the whole "
                     "blocks/ or effects/ folder. This script copied only the ones the files name. Add any other "
                     "with --block, --effect or --all-effects." % _some(sorted(set(picked))))
    if tops:
        notes.append("In the words of a page, %d path(s) to the top of this repository now name the recipe "
                     "folder: %s. The pack holds blocks/ and effects/ there and nothing else of this repository."
                     % (len(tops), _some(tops)))
    # The name in manifest.json may be changed by hand already: the template's own name is looked for too.
    first = _template_name(root) if template == "recipes/_template" else template
    for old in dict.fromkeys([manifest.get("recipe"), first]):
        if not _named(old, RECIPE_ID) or len(old) > 100 or old == args.name:
            continue
        word = re.compile(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(old))
        still = [rel for rel in sorted(own) if rel != "manifest.json" and word.search(as_text(tree[rel]) or "")]
        if still:
            notes.append("The old name %s is still written in %s. This script set the new name in manifest.json "
                         "only. Change the others in your own copy where they should say %s."
                         % (old, ", ".join(still), args.name))
    if "recipe.yaml" in own:
        notes.append("recipe.yaml is in the pack. It is a form for a later format, and CFW does not read it. "
                     "Leave it out with --leave-out recipe.yaml unless a file of the recipe uses it.")
    if links:
        notes.append("%d link(s) to pages of this repository were left as they are: %s. Those pages are not in "
                     "the packed recipe." % (len(links), _some(list(dict.fromkeys(links)))))
    if words:
        notes.append("%d path(s) in Python comments or docstrings were left as they are. They are words, "
                     "not code." % words)
    if loose:
        notes.append("%d line(s) of Python take one step up a folder from a path this script cannot follow, "
                     "such as one given when the code runs: %s. Each was left as it is. There is nothing to do, "
                     "unless one of those paths can be the recipe folder itself: that line would then read above "
                     "the pack." % (len(loose), ", ".join(loose)))
    if climbs:
        notes.append("%d line(s) may go up a folder in a way this script does not follow: %s. Read each one: in "
                     "the pack, the folder above the recipe folder is not this repository, and blocks/ and effects/ "
                     "are inside the recipe folder." % (len(climbs), ", ".join(climbs)))
    if keep_as_is:
        notes.append("Kept as you asked, with no path read or changed: %s. Give --check the same --keep-as-is."
                     % ", ".join(sorted(keep_as_is)))
    if os.name == "nt":
        notes.append("On Windows this script cannot see which files were executable. Every mode is 420 (0644).")
    return report("Packed", out, args, tree=tree, modes=modes, problems=problems, manifest=checked, notes=notes,
                  left=left, changed=changed, blocks=sorted(blocks), effects=sorted(effects), reasons=reasons,
                  came_from=came_from)


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

def check(args):
    folder = Path(args.check)
    if _is_link(folder):
        raise Stop("%s is a link. Name the real folder" % args.check)
    if not folder.is_dir():
        raise Stop("%s is not a folder" % args.check)
    folder = folder.resolve()
    keep_as_is = _chosen(args.keep_as_is, "--keep-as-is", "the packed folder", folder)
    for rel in sorted(keep_as_is):
        if rel.split("/")[0] in ("blocks", "effects"):
            raise Stop("--keep-as-is %s: --check reads no paths under blocks/ or effects/, so leave this out" % rel)
    kept, left = walk(folder, skip_names=NOT_LISTED, label=folder.name)
    sizes = {rel: kept[rel].stat().st_size for rel in kept}
    modes = {rel: file_mode(kept[rel]) for rel in kept}
    entries = [(rel, sizes[rel]) for rel in sorted(kept)]

    def read(rel):
        return kept[rel].read_bytes() if sizes[rel] <= MAX_FILE_BYTES else b"\x00"

    refused, issues, manifest = check_files(entries, read)
    problems = refused + issues
    hashes = {}
    for rel in sorted(kept):
        digest = hashlib.sha256()
        with open(kept[rel], "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        hashes[rel] = digest.hexdigest()
        if rel.split("/")[0] in ("blocks", "effects") or sizes[rel] > MAX_FILE_BYTES:
            continue
        if any(rel == k or rel.startswith(k + "/") for k in keep_as_is):
            continue
        text = as_text(read(rel))
        if text is None:
            if not_read(rel, read(rel)):
                problems.append("%s %s" % (rel, not_read(rel, read(rel))))
            continue
        _, got = change_paths(rel, text)
        if got.changed:
            problems.append("%s: %d path(s) still point at ../../blocks or ../../effects, which are outside "
                            "this folder now" % (rel, got.changed))
        problems.extend("%s:%d: %s" % (rel, line, why) for line, why in got.stops)
    if manifest is not None:
        if not RECIPE_NAME.fullmatch(manifest["recipe"]):
            problems.append("manifest.json recipe: '%s' is not a brand recipe name. It starts with my-" % manifest["recipe"])
        if not VERSION_LABEL.fullmatch(manifest["recipeVersion"]):
            problems.append("manifest.json recipeVersion: '%s' is not a CFW version label, a whole number"
                            % manifest["recipeVersion"])

    def folders(area, prefix):
        return sorted({rel.split("/")[1] for rel in kept
                       if rel.startswith(area + "/" + prefix) and rel.count("/") >= 2})

    notes = ["cameFrom is not printed by --check. Use the one printed when you packed."]
    if keep_as_is:
        notes.append("Not read for paths, as you asked: %s." % ", ".join(sorted(keep_as_is)))
    return report("Checked", folder, args, hashes=hashes, sizes=sizes, modes=modes, problems=problems,
                  manifest=manifest, notes=notes, left=left, changed=0, blocks=folders("blocks", "b-"),
                  effects=folders("effects", "e-"), reasons={}, came_from=None)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def say(line="", stream=None):
    """Print one line. A character that a screen would act on, or that the stream cannot show, is printed as a code."""
    stream = sys.stdout if stream is None else stream
    line = NOT_PRINTED.sub(lambda m: "\\u%04x" % ord(m.group()), line)
    try:
        print(line, file=stream)
    except UnicodeEncodeError:
        print(line.encode("ascii", "backslashreplace").decode("ascii"), file=stream)


def report(verb, folder, args, problems, manifest, notes, left, changed, blocks, effects, reasons, came_from,
           tree=None, modes=None, hashes=None, sizes=None):
    if tree is not None:
        hashes = {rel: hashlib.sha256(tree[rel]).hexdigest() for rel in tree}
        sizes = {rel: len(tree[rel]) for rel in tree}
    paths = sorted(hashes)
    total = sum(sizes.values())
    for kind, names in (("block", blocks), ("effect", effects)):
        bad = [n for n in names if not USES_ID.fullmatch(n)]
        if bad or len(names) > 100:
            problems.append("uses.%ss: CFW takes at most 100 names, in small letters" % kind)
    if "LEARNINGS.md" not in hashes:
        notes.append("Add a short LEARNINGS.md at the top: one line for each version, saying what changed "
                     "and why. Keep brand facts out of it. Then run --check.")
    notes.append("This script read the files and ran none of them. It does not see a path that code puts together in "
                 "another way, such as from a variable in a shell or JavaScript file. Try the draft with a test order "
                 "before you lock it in: a path that leads outside the folder then shows up as a missing file.")
    providers = providers_named(manifest) if manifest else None
    post_kinds = POST_KINDS.get(manifest["deliverable"]["kind"]) if manifest else None
    kept = sorted(p.replace(os.sep, "/").strip("/") for p in args.keep_as_is)
    result = {
        "folder": str(folder),
        "recipe": manifest["recipe"] if manifest else None,
        "recipeVersion": manifest["recipeVersion"] if manifest else None,
        "ready": not problems,
        "problems": problems,
        "files": [{"path": rel, "sha256": hashes[rel], "mode": modes[rel]} for rel in paths],
        "sizes": {rel: sizes[rel] for rel in paths},
        "totalBytes": total,
        "uses": {"blocks": blocks, "effects": effects},
        "cameFrom": came_from,
        "postKind": post_kinds,
        "providers": providers,
        "leftOut": left,
        "keptAsIs": kept,
        "pathsChanged": changed,
        "notes": notes,
    }
    if args.json:
        print(json.dumps(result, indent=1))  # plain ASCII, so any screen or pipe can take it
        return 1 if problems else 0

    say("%s: %s" % (verb, folder))
    if manifest:
        say("Recipe %s, version %s." % (manifest["recipe"], manifest["recipeVersion"]))
    say("Files: %d of %d allowed. Size: %s of 15 MiB allowed." % (len(paths), MAX_FILES, mib(total)))
    say("Blocks (%d): %s" % (len(blocks), ", ".join(blocks) or "none"))
    say("Effects (%d): %s" % (len(effects), ", ".join(effects) or "none"))
    for name in blocks + effects:
        if name in reasons:
            say("  %s: named in %s" % (name, reasons[name]))
    if verb == "Packed":
        say("Paths changed to point inside the folder: %d." % changed)
    if left:
        say("%s (%d): %s" % ("Left out" if verb == "Packed" else "Not listed", len(left), ", ".join(left)))
    say("")
    say("For save_recipe_draft:")
    say("  recipe: %s   recipeVersion: %s" % (result["recipe"] or "not known", result["recipeVersion"] or "not known"))
    say("  postKind: %s" % (post_kinds or "not known: the manifest must be fixed first"))
    say("  uses: %s" % json.dumps(result["uses"]))
    say("  cameFrom: %s" % (json.dumps(came_from) if came_from else "see the notes"))
    say("")
    say("Files (sha256, bytes, mode, path). The mode to send is 420 for 0644 and 493 for 0755:")
    for rel in paths:
        say("  %s %8d %d %s" % (hashes[rel], sizes[rel], modes[rel], rel))
    say("")
    say("Notes:")
    for note in notes:
        say("- " + note)
    say("- Effects and blocks here are the ones the recipe's files name. If your recipe picks one another way, "
        "for example from a list of folders, add it with --block, --effect or --all-effects.")
    say("- upload_recipe_files takes at most 64 files and 3,000,000 base64 characters in one call.")
    say("- Every file was read for text that looks like a key or a password, with the patterns CFW had on "
        "2026-12-26.")
    say("")
    say("What CFW checks that this script does not:")
    say("- It allows only the paid providers a built-in recipe uses. This recipe names: %s."
        % ("not known, the manifest must be fixed first" if providers is None else ", ".join(providers) or "none"))
    say("- It keeps the limits on recipes and drafts for one brand, and on uploads in one day.")
    say("")
    if problems:
        say("NOT READY. CFW would refuse this (%d):" % len(problems))
        for problem in problems:
            say("- " + problem)
        say("Fix these in %s, then run: python3 tools/pack_recipe.py --check %s" % (folder, folder))
        return 1
    say("READY for check_recipe_save. CFW has the last word.")
    return 0


# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="pack_recipe.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recipe", nargs="?", help="the recipe folder to pack: one under recipes/, or your changed copy")
    ap.add_argument("--name", help="the brand recipe name, for example my-weekly-tips")
    ap.add_argument("--version", help="the version label check_recipe_save gave you, for example 1")
    ap.add_argument("--out", help="the new folder to write. It must be outside this repository")
    ap.add_argument("--commit", help="the 40-character commit you read this repository at (default: this checkout's HEAD)")
    ap.add_argument("--from", dest="template", help="the template name for cameFrom, when the folder is your own copy")
    ap.add_argument("--block", action="append", default=[], metavar="NAME", help="also copy this block")
    ap.add_argument("--effect", action="append", default=[], metavar="NAME", help="also copy this effect")
    ap.add_argument("--all-effects", action="store_true", help="copy every effect")
    ap.add_argument("--leave-out", action="append", default=[], metavar="PATH",
                    help="do not copy this file or folder: a path in the recipe folder, or one under "
                         "blocks/ or effects/ as it would be packed, for example effects/e-name")
    ap.add_argument("--keep-as-is", action="append", default=[], metavar="PATH",
                    help="copy this file or folder unchanged: you read it and its paths are right. "
                         "With --check: do not read this file's paths")
    ap.add_argument("--check", metavar="FOLDER", help="check a packed folder again and print its hashes")
    ap.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    ap.add_argument("--root", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        if args.check:
            if (args.recipe or args.out or args.name or args.version or args.commit or args.template or args.block
                    or args.effect or args.all_effects or args.leave_out):
                raise Stop("--check takes the packed folder, and --keep-as-is if you packed with it")
            return check(args)
        return pack(args, Path(args.root).resolve() if args.root else ROOT)
    except Stop as stopped:
        if args.json:
            print(json.dumps({"ready": False, "stopped": stopped.lines, "hint": stopped.hint}, indent=1))
        else:
            say("pack_recipe: stopped. Nothing was written.", sys.stderr)
            for line in stopped.lines:
                say("- " + line, sys.stderr)
            if stopped.hint:
                say(stopped.hint, sys.stderr)
        return 2
    except OSError as err:
        say("pack_recipe: stopped on a file error: %s. If --out was partly written, remove it and run again."
            % err, sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
