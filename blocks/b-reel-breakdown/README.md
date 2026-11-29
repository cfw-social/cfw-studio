# b-reel-breakdown

Takes the shape of a reference reel, as numbers and fixed labels, and writes it down in layers.

The block measures a video (cuts, motion, spoken words per shot), saves three frames of every shot for the bot to look at, then joins the numbers with the bot's answers into `breakdown.json` and a short report you can read from the top down. It keeps numbers and labels only. It never keeps a word of the reel.

```text
reference.mp4 + words.json (b-audio)
        |
        v   measure_shots.py     cuts, motion, speech counts, 3 frames per shot, storyboard
   shots.json + frames/
        |
        v   make_looks.py        the questions and the allowed labels
   looks.json
        |
        v   the bot opens the frames and answers      shot_answers.json, pattern_answers.json (layout_answers.json)
        |
        v   finalize_breakdown.py    checks every label, then writes
   breakdown.json   +   breakdown_report.md  (card, overview, timeline, shots, layers, word budget)
```

This block is a template. A recipe calls it by path, for example `../../blocks/b-reel-breakdown/scripts/measure_shots.py`. The frames, the storyboard, `looks.json` and the word times are working files: the calling recipe deletes them. The block does not.

## Interface

Plain Python 3 and ffmpeg. Standard library only. Each script prints one plain line on failure and never a traceback.

```sh
python3 scripts/measure_shots.py --input-dir inputs/reference_reel --words ref/words.json --outdir work
python3 scripts/make_looks.py
python3 scripts/finalize_breakdown.py
```

| Script | Flags (default) |
|---|---|
| `measure_shots.py` | `--input-dir` (required, a folder holding exactly one video), `--words` (required, a `b-audio` words file), `--outdir` (required), `--scene-threshold` (0.30), `--soft-threshold` (0.18, must be lower), `--frame-width` (540), `--tile-width` (180), `--workdir` (the current folder) |
| `make_looks.py` | `--shots` (`work/shots.json`), `--out` (`work/looks.json`), `--workdir` |
| `finalize_breakdown.py` | `--shots` (`work/shots.json`), `--answers` (`work/shot_answers.json`), `--layout` (`work/layout_answers.json`, optional), `--pattern` (`work/pattern_answers.json`), `--words` (`ref/words.json`, read only when an answer holds `split_at_s`), `--out` (`saves/breakdown.json`), `--report` (`saves/breakdown_report.md`), `--workdir` |
| `breakdown_schema.py` | Not a command. The fixed-keys check that `finalize_breakdown.py` runs, and that a recipe can run again on a saved `breakdown.json` |
| `brb_common.py` | Not a command. Path safety, safe writes and word helpers shared by the scripts. A copy of `r-inspired-reel/scripts/rs_common.py`, kept in sync by hand |

Exit codes follow the block rules: 0 done, 1 failed (a check refused the answers, the media could not be read), 2 bad usage or an unsafe path, 3 a tool is missing.

### How the cuts are found

Hard cuts come from ffmpeg scene detection above the scene threshold. Soft cuts (a dissolve or a fast move) come from the lower threshold and are kept only when more than 0.4 s from a hard cut. A cut that would leave a shot shorter than 0.25 s is dropped, and cuts in the first and last 0.2 s are ignored. The shots run from 0 to the end with no gap (1 to 400 shots). A cut the measuring misses is fixed in the answers, never in `shots.json`: the bot adds `split_at_s` to that shot's answer and `finalize_breakdown.py` makes two shots (ids numbered again, motion copied, spoken words counted again for each half).

### What the bot answers

For every shot, twelve keys: `shot_type`, `made_with`, `confidence`, `camera_move`, `shot_size`, `presenter_visible`, `media_kind`, `on_screen_text` (counts only: `{role, words, highlight}`), `text_animates`, `narrative_job`, `transition_in`, `flags`. The narrative job is one of five: `grab_attention`, `add_information`, `show_evidence`, `conclude`, `call_to_action`. The `made_with` label has eight values (`filmed`, `screen_capture`, `screen_recording`, `motion_graphics`, `illustration`, `ai_generated`, `mixed`, `unknown`). The allowed labels for each key are written into `work/looks.json`. Confidence is at most 0.9: one look at three frames is never certain, so 1.0 is refused. The beats (`hook`, `item_1` to `item_9`, `close`) must tile the shots in order. Their times are taken from their first and last shot.

## Outputs

| File | What |
|---|---|
| `work/shots.json` | Numbers and frame paths per shot. No word of the transcript. |
| `work/frames/SNN_first.jpg`, `_mid.jpg`, `_last.jpg` | Three frames per shot (0.05 s in, the middle, 0.15 s before the end) |
| `work/storyboard.jpg` | The middle frame of every shot, six to a row (labelled when ffmpeg has `drawtext`) |
| `work/looks.json` | The bot's work list: frames, questions, allowed labels, label rules |
| `saves/breakdown.json` | The reel as numbers and fixed labels only. Every key is on a fixed list. |
| `saves/breakdown_report.md` | The layered report, below |

### The layered report

Read it from the top down. Stop at the card for a quick look. Go on for more.

| Section | What it holds |
|---|---|
| 1 Card | Five lines: length and size, shots, cuts per 10 s, beats, and the made-with mix (share of the length) |
| 2 Overview | The beat table with each beat's job, the order inside one item, visuals per 10 s, full-frame moments and why it works |
| 3 Timeline | One row per shot: id, time, type, made with, media kind, caption words, job |
| 4 Shots | One short section per shot with every label, the motion and the spoken-word counts |
| 5 Layers | Picture (shot types, camera, framing, layout boxes; lighting is "not measured"), Packaging (text pieces and words by role, how often text moves, highlights, how cuts come in), Sound (spoken words, pace, speech span share; "Music: not measured") |
| 6 Word budget | The fewest and most words a script of the same shape may have (the reference count, give or take 15 percent) and about how many for each beat |

Numbers and labels only. No transcript word is ever written.

## Safety

- Every file it writes stays inside the work folder. A path that leaves the folder, a `..` inside a path or a link on the way is refused (exit 2). Files are written to an exclusive temporary file and renamed into place.
- ffmpeg and ffprobe run from argument lists, never through a shell, and open media with `-protocol_whitelist file`, so a crafted video cannot open a network address.
- `breakdown.json` is checked before it is written: unknown keys, free text, unknown labels, a confidence above 0.9, a shot with no answer and beats that do not tile the shots are all refused.
- The fixed-keys check removes most of the room to hide words, not all of it. A person who sets out to encode a message in the gaps between numbers could still do so. It is not proof that nothing was taken.
- The bot must never type a word it reads on a frame. The block cannot check that. It checks only that the saved files hold labels and counts.

## Network

None. No host is contacted, no key is read, nothing is downloaded.

## Tools and versions

| Tool | Version |
|---|---|
| Python 3 | 3.10 or newer. Run with 3.15 only. |
| ffmpeg and ffprobe | 6 or newer. Run with 8.1. The storyboard labels need `drawtext`; without it the script goes on without labels. |

## Used by

- `r-reel-remake-plan` (step 1): see `../../recipes/r-reel-remake-plan/`.
- `r-reel-remake` (step 1): the same step, before the plan, the capture and the render. See `../../recipes/r-reel-remake/`.

A recipe calls the scripts by path and never imports from this block. Each of the two recipes keeps its own copy of `breakdown_schema.py` next to its scripts for its checks: `recipes/r-reel-remake-plan/scripts/breakdown_schema.py` and `recipes/r-reel-remake/scripts/breakdown_schema.py`. Each copy differs from the block's by one import line (and the note at the top of the file). A test in this block checks both copies, and `r-reel-remake`'s own tests check its copy again.

## Proof

| What | Status | Detail |
|---|---|---|
| Automated tests | 56 tests, as of 2026-11-28 | `python3 -I -m unittest discover -s blocks/b-reel-breakdown/test`, from the repository root. They build small media with `ffmpeg`. |
| Run on which operating systems | macOS (Apple silicon) only; Linux and Windows not run | Python 3.15, ffmpeg 8.1 on one Mac. |
| Run with a real provider account | no provider | No network, no key. |
| Used in a real start-to-finish recipe run | yes, once, 2026-11-28 | One of our own reels (45.6 s, 19 shots) through `r-reel-remake-plan`, when the scripts still lived in that recipe; the labels were filled by an agent's own vision. The layered report in its `examples/sample-run/` was rebuilt from that run's `breakdown.json` with this block's report writer. |

## Tests

No account, no private file, no network. A made-up transcript stands in for a real one.

```sh
python3 -I -m unittest discover -s blocks/b-reel-breakdown/test -v
```

Run from the repository root. Needs `ffmpeg` and `ffprobe` on `PATH`. A test that needs them is skipped, by name, when they are missing.

## Limits and known gaps

- **The labels are the bot's judgement.** Another bot, or the same one on another day, can answer differently. Confidence is capped at 0.9 for that reason.
- **A cut threshold of 0.30 misses soft cuts.** The bot can flag `missed_cut` and add `split_at_s`; a person should check the split time.
- **Lighting and music are not measured.** The report says so. The block measures the speech, not the sound track: no beats per minute, no music label.
- **Whisper mishears names.** The spoken-word counts per shot come from a speech model and can be off by a few words. They are numbers, so a mishearing never puts a wrong word into a file.
- **Latin script and one language** are what the word counting was built for.

## Sources

Ideas only. No code was copied.

- **rea-video** (Apache-2.0 licence): the loop in which tools measure and then the agent looks and answers; the three-layer teardown (picture, packaging, sound); the narrative line (grab attention, add information, show evidence, conclude, call to action); the made-with list with a cap on confidence; and the remake plan that keeps the camera, pacing and transitions and swaps the content.
- **The videomd specification**: the idea of a layered video report, a short card first, then more detail below it.
