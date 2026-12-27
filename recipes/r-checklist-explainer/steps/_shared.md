# Checklist explainer: shared rules (read before every step)

You are the bot running ONE step of `r-checklist-explainer`. You are given this file, your step's file, the order brief and the files the step lists. Do not run other steps.

This is a teaching template. It does not run for a brand by itself. A brand's own recipe is a separate copy the bot builds and saves. There is no import that makes a `my-` recipe inherit this folder.

## Where things are

`RECIPE_DIR` and `BLOCKS_DIR` are absolute paths. Set `RECIPE_DIR` once before any step. A relative path breaks because the commands run from the step workdir.

```bash
RECIPE_DIR="$(cd /path/to/the/repository/recipes/r-checklist-explainer && pwd)" || exit 1
BLOCKS_DIR="$(cd "$RECIPE_DIR/../../blocks" && pwd)" || exit 1
EFFECTS_DIR="$(cd "$RECIPE_DIR/../../effects" && pwd)" || exit 1
```

A step calls a block as `"$BLOCKS_DIR/b-<name>/..."` and a script of this recipe as `"$RECIPE_DIR/scripts/<name>.py"`. It never refers to a folder outside the workdir, this recipe, `"$BLOCKS_DIR"` or `"$EFFECTS_DIR"`.

## The step workdir

| Where | What |
|---|---|
| `inputs/script/` | Narration, plain text or `script.json` with `{"text": "..."}`. |
| `inputs/avatar_id/` | Provider avatar id as text. Absent: `avatarId` in `brief.json.brand.renderProfile.heygen` (or `brand.heygen`). |
| `inputs/voice_id/` | Provider voice id as text. Absent: `voiceId` in the same place. |
| `inputs/end_card/` | End-card button text. `end_card.txt` or `end_card.md`. |
| `inputs/cta/` | Call to action. `cta.txt` or `cta.md`, or `cta.json` with `{"text"}`, which the bot writes from the call to action saved for the brand. |
| `inputs/checklist/` | Optional items for the progress list, one per line. `checklist.txt` or `checklist.md`, or `checklist.json` with `{"items": ["...", ...]}`. |
| `inputs/word/` | Optional limelight word. `word.txt` or `word.md`. Absent: the first long word of the narration. |
| `inputs/comment/` | Optional typed comment. `comment.txt` or `comment.md`. |
| `inputs/app/` | Optional names for the app card: the owner on the first line, the project name on the second. `app.txt` or `app.md`, or `app.json` with `{"owner", "name"}`. |
| `inputs/matte/` | Optional person matte video, white = subject, same timing as the avatar. |
| `brief.json` | `brand.palette` when the brand overrides navy-amber. `brand.renderProfile.heygen`, where CFW puts the brand's saved ids, or `brand.heygen`, when the input folders are absent. |
| `prior/` | Saves from earlier steps. |
| `saves/` | This step's saves. |
| `work/` | Scratch. Do not write outside `work/`, `saves/` and the renderer folders a block makes. |
| `needs_input.json` | Written only when a listed input is missing. Then stop with no other output. |

If you run every step in one folder, copy saves forward yourself: `mkdir -p prior && cp saves/* prior/`.

## Palette

Default is the navy-amber preset. A brand override is `brief.json.brand.palette`, shaped `{bg, fg, accent}` or `{primary, secondary, accent}`. `scripts/palette_resolve.py` loads `effects/fx/palette.py` and writes `work/palette.json`. Do not type a colour into a shell command. Do not invent a palette.

## Copy

Avatar id, voice id, end-card text, CTA, checklist lines, the limelight word, the comment and the app-card names are parameters. This folder does not contain them. No end-card text means the follow button keeps the effect's own default label. No CTA means no done-label is set. Never invent a handle, a name or a line of copy.

## Safety

Only step 0 uses a provider key. The key is a plain unexported shell variable for that one command. It is never read from a file, never printed, never written. Order text and brand text go into files the scripts read. They are never placed in a shell command.

Latin script only. A missing tool is a failure, not a guess at another tool.

## Facts rule

Facts rule: caption, on-screen and voiceover text may state only what is seen or heard in the footage, or what is written in the brand's confirmed notes (brand DNA and confirmed knowledge), this order's brief and the person's own inputs (typed script, topic, call to action), or a public source page named in the brief, with the source cited. Do not add numbers, prices, names, places, dates, results, reviews, personal stories, "I tested it" claims, claims about who made or owns something ("I built", "I just dropped", "our tool"), or promises (a series, a free offer, a price) that are not there. A voice note such as "use real numbers" means the real numbers you were given, not new ones. If a line needs a missing fact, leave the line out. If the piece cannot work without it, ask the person instead of guessing.

Where a step cannot ask the person, leave the line out; if the piece cannot work without the fact, stop and name the missing fact.

How to cite: name a source page in the note sent with the piece, not as a long URL in a reel caption.

This rule covers every step that writes text: scripts, voice-over, captions, on-screen cards, headlines, quotes, calls to action and post captions. A brand recipe built from this template must keep it in those steps.
