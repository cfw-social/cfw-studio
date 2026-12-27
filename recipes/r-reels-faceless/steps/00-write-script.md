# Research and write the script

Read `_shared.md` first. This step ends with the words of the reel in `saves/script_note.json`. When the
person sent a script, it is used word for word. When they sent only a topic, you look the topic up, write the
script here on this computer and show it to the person. CFW's servers do none of this work. This step makes no
paid call.

`"$BLOCKS_DIR/b-script/SKILL.md"` says how to look things up, how to write the draft and how to ask. Read it
before part 2.

Receive `brief.json` (the request in `intent`, and the brand), optional `inputs/script/`, optional
`inputs/script_check/` (`show_me` or `go_ahead`; absent means `show_me`) and optional `inputs/cta/`.

## 1. Did the person send the words?

Take the first row that fits.

| What you find | What to do |
| --- | --- |
| `inputs/script/` holds a script: 60 words or more, written to be read aloud | `save --as person`, then the checks |
| `intent` is itself the script: 60 words or more to be read aloud, not a description of a reel | `save --as order --person-text inputs/script`, then the checks |
| `intent` holds a script and other words, such as "make a reel with this script:" | Copy only the script, word for word, to `work/order_script/script.txt`. Then `save --as person --text work/order_script --person-text inputs/script`, then the checks |
| `inputs/script/` holds any other text | It is a topic, or the answer to your question. Go to part 4 |
| None of these | Go to part 2 |

```text
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" save --as person --text inputs/script
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" save --as order --person-text inputs/script
```

`--person-text inputs/script` tells step 1 that this text is older than the script, for example directions on how to
read it.

## 2. Look it up and write it

No topic in `brief.json` or `inputs/script/`? Ask for one: `needs_input.json` with `inputId` `script` and a reason such as
"What should this reel be about? Type the topic in a sentence or two, or paste your own script." Then stop.

Otherwise follow parts 1 to 3 of the `b-script` page and write `work/script_draft.json`. Length: take
`target_seconds` (45 when absent), minus 3 seconds for the cover and the closing card, times 2.5. That is about
105 words for 45 seconds. Fewer than 80 words is too short for this reel. A script the person must see fits in
one question up to about 140 words, just under a minute. For a longer reel ask for their own script, unless they
picked `go_ahead`.

```text
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" check --min-words 80 --max-words 215 --person-text inputs/cta --person-text inputs/script
```

## 3. Show it, or go ahead

- `inputs/script_check/` says `go_ahead`, and `check` did not print `the brief does not name`:

```text
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" save --as written --go-ahead inputs/script_check
```

- In every other case, ask. This writes `needs_input.json` with the whole script in the question. Stop there,
  with no saves, and keep `work/` until the answer comes. Fetch the order's inputs again only after the person has
  answered: an old yes looks new when it is fetched again.

```text
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" ask --kind approve --input script
```

## 4. Read the answer

| The answer in `inputs/script/` | What to do |
| --- | --- |
| Yes, in any words | `save --as written --yes inputs/script` |
| Their own script, 60 words or more | Part 1, first row |
| Their own script, shorter than that | Too short for this reel. Keep their words, add lines from the brief around them, `check`, ask |
| A topic | Part 2 |
| A no, in any words | Ask what to change, or for their own script. `save` stops only an answer that starts with a plain no, so read it yourself |
| What to change, or a yes with a change | Change the draft, `check`, ask again |
| Yes, but `work/script_checked.json` is gone | Write it again, `check`, ask again. Never use words the person has not seen |

```text
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" save --as written --yes inputs/script
```

## Checks

- `script_length`: `words` in the note is 60 or more for the person's own script, and 80 to 215 for yours.
- `facts_have_sources`: `check` printed `SCRIPT: PASS` for a script you wrote, and you read each line yourself for a
  claim with no source. For the person's own script, the words are theirs.

Apply the Facts rule in `steps/_shared.md` to every line written here. A page you found yourself is not named in the
brief, so its fact may be used only in a script the person has seen and said yes to.
