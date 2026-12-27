# b-script

Helps a bot that writes a reel's script itself. It checks the draft (length, no headings or markup, a source for every number), puts the whole script into a question for the person, and saves the agreed words for the next step.

## What it does

```text
the bot: look up facts, write work/script_draft.json
   |
   v
check --> work/script_checked.json          every problem is listed in one go
   |
   v
ask   --> needs_input.json                  the whole script and the pages it used, in one question
   |      (the person says yes, sends their own script, or says what to change)
   v
save  --> saves/script_note.json            the words, where they came from, the facts, the pages
   |
   v
text  --> work/script.txt                   for the step that needs the words
```

The bot does the looking up and the writing, with its own tools, on its own computer. `SKILL.md` says how. This script does not search, write or judge. It keeps the bot to three rules: a number has a source, the person sees the words before they are used, and an old yes is not a yes to a new script.

## Interface

One entry point: `scripts/script_note.py` (Python 3.9 or newer, standard library only). Run it from the work folder. Every path is inside that folder.

| Command | Reads | Writes |
|---|---|---|
| `check --min-words N --max-words N [--person-text inputs/ID ...]` | `work/script_draft.json`, `brief.json`, the typed inputs named with `--person-text` | `work/script_checked.json` |
| `ask --kind approve --input ID` or `ask --kind film --input ID` | `work/script_checked.json` | `needs_input.json` |
| `save --as person --text inputs/ID` | the script the person typed | `saves/script_note.json` |
| `save --as order [--person-text inputs/ID ...]` | `intent` in `brief.json` | `saves/script_note.json` |
| `save --as written --yes inputs/ID` | the checked draft and the person's answer | `saves/script_note.json` |
| `save --as written --go-ahead inputs/ID` | the checked draft and a choice that says `go_ahead` | `saves/script_note.json` |
| `save --as video --video inputs/ID` | a folder with exactly one file that is not text, and the checked draft when there is one | `saves/script_note.json` |
| `text --typed inputs/ID --out FILE` | the typed input and `prior/script_note.json` | `FILE` |

| Option | Default | Meaning |
|---|---|---|
| `--draft`, `--checked`, `--brief` | `work/script_draft.json`, `work/script_checked.json`, `brief.json` | Other names for these files |
| `--out` | see the table above | Where to write |
| `--min-words` (`save` and `text`) | 60 | From this many words on, a typed text is a script. A shorter one is an answer |
| `--person-text` (`check` and `save`) | none | What the person typed so far. `check` takes its numbers as known. `text` does not take it for a newer script, also when they send the same words again: it then prints what to run. Name the folder, not a file in it |
| `--note` (`text`) | `prior/script_note.json` | The note to read |

Exit codes: `0` done | `1` a rule failed, and nothing was written | `2` bad usage, a file that cannot be read, or an unsafe path. It has no exit 3: it needs no tool, key or model.

A typed input is one `.md` or `.txt` file, or a `.json` file with `text`. Two text files for one input are refused.

## The draft

```json
{ "script": "Every word that is spoken, and nothing else.",
  "facts": [ { "says": "The app was first released in 2019", "source": "https://example.com/history", "title": "Example history" } ] }
```

`source` is `brief`, `brand`, `person`, or the https address of a page with its `title`.

## What `check` finds, and what it cannot

| It finds | It cannot find |
|---|---|
| A script that is too short or too long. Words are counted by the spaces between them | The length of a script in a language written without spaces |
| Brackets, formatting marks, list marks, part names such as `HOOK:`, web addresses | A stage direction written as plain words |
| A number in digits that is not in the brief, the person's words or a listed fact | A number written as a word, or stuck to letters that are not a currency (`MP3`). A size word it does not know (`5 juta`). The same number used for something else (5 shops, 5 years). A made-up name, a false claim |
| A fact said to come from the brief or the person, with a number they never gave | Whether a page really says it, or whether the brand's notes do. The bot opens the page, or the notes, and reads the line. `--go-ahead` cannot find it either |
| A page the brief does not name. Its fact then needs the person's yes | |
| An answer with no letter or digit, or one that starts with a plain no in a common language | A no said another way, or a wish for a change. The bot reads every answer first |

Digits in a web address, a handle, a tag or a long mixed code do not count as facts. A number is read whole: `12,000`, `12.000`, `12 000`, `12k` and `12 thousand` are one number, `2,50,000` is 2.5 lakh, `1,5` is 1.5 and `5½` is 5.5. `RM50`, `Rs500` and `@50` hold a number too. A date such as `24.12.2026` in a source also gives its day, month and year. A bare number in `brief.json` counts.

The words it knows for size are dozen, hundred, thousand (`k`, grand), lakh (lac, `5L`), million (`m`, `mm`, `mn`, `mln`, `mio`), crore (`cr`), billion (`b`, `bn`, milliard, `mrd`) and trillion (`tn`, `5T`). When a mark can mean two things, it takes the size: `5 m` is 5 million, so write `5 metres`.

## The note

```json
{ "note_version": 1, "from": "written", "script": "...", "words": 100, "seconds": 40,
  "facts": [ { "says": "...", "source": "brief" } ],
  "pages": [ { "title": "...", "address": "example.com/history", "in_brief": false } ],
  "answer": "Yes, looks good!", "person_text": [ "..." ] }
```

- `from` is `person`, `order`, `written` or `video`. For `video` with no script from the bot, `script` is `null`.
- `seconds` is a guess at 150 words a minute.
- `person_text` holds what the person typed for this order, so a later check still knows their numbers.

## Safety

- It reads and writes only inside the work folder. A link anywhere in a path is refused, and so is a named pipe.
- Each file is written under a temporary name first. A failed run leaves the last good file as it was.
- It opens no connection, starts no program and reads no key.
- The question is refused when it passes CFW's 1,000 characters. It is never cut.
- Text is data. It is never run, and an error message never repeats it. A failed check names only the numbers and page addresses to fix.

## Network

None. The bot's own search and page reading happen outside this script. `SKILL.md` says what never to send.

## Tools and versions

| Tool | Version | Notes |
|---|---|---|
| Python | 3.9 or newer; run with 3.9.6, 3.13.13, 3.14.4 and 3.15.2 | Standard library only |
| A web search and a page reader | the bot's own, optional | With none, the bot writes from the brief and the brand's notes |

## Used by

- `r-reels-faceless`: steps 0 and 1. The bot writes the script when the person sent only a topic.
- `r-reels-spotlight`: step 0. The bot writes a script to film when the person sent no video.

A recipe calls this block as `../../blocks/b-script/scripts/script_note.py`.

## Proof

| What | Status | Detail |
|---|---|---|
| Automated tests | 74 tests, as of 2026-12-27 | `python3 -I -m unittest discover -s blocks/b-script/test -v`, from the repository root |
| Run on which operating systems | macOS only; Windows and Linux not run | The tests ran on macOS with Python 3.9.6, 3.13.13, 3.14.4 and 3.15.2 |
| Run with a real provider account | no provider | No key, no account |
| Used in a real start-to-finish recipe run | no | The two recipes' tests run its commands from the step pages. No real order has used it yet |

## Tests

No account, no network, no extra tool.

```sh
python3 -I -m unittest discover -s blocks/b-script/test -v
```

Run from the repository root. The tests for links and named pipes are skipped, by name, where the system has none.

## Sources

None. This block was written for CFW Studio. It uses no outside code or text.
