---
name: b-reel-breakdown
description: Measure a reference reel's shots, then record what the bot sees as fixed labels. Writes breakdown.json (numbers and labels only) and a layered report (card, overview, timeline, shots, layers, word budget). Takes the shape, never the words.
---

# b-reel-breakdown

Use when a recipe needs to know how a reference reel is built: where it cuts, how fast it moves, what each shot is, and what job each beat does. The block measures what a program can measure and asks the bot to look at the rest.

## The commands, in order

Run from the order's work folder. The reference video is in one folder and its word times (from `b-audio`) are in `ref/words.json`.

1. Words: run `b-audio` on the reel's sound. The block reads only the word times.
2. `python3 <blocks>/b-reel-breakdown/scripts/measure_shots.py --input-dir inputs/reference_reel --words ref/words.json --outdir work`
   Finds the cuts, measures motion and speech per shot, saves three frames per shot and a storyboard. Writes `work/shots.json`.
3. `python3 <blocks>/b-reel-breakdown/scripts/make_looks.py`
   Writes `work/looks.json`: every shot with its frames, the questions and the allowed labels.
4. `python3 <blocks>/b-reel-breakdown/scripts/finalize_breakdown.py`
   Joins the numbers with your answers, checks them, writes `saves/breakdown.json` and the layered `saves/breakdown_report.md`.

## The bot's part (between commands 3 and 4)

- Open the three frames of every shot with your own vision, one shot at a time.
- Write `work/shot_answers.json` (every shot, every key), `work/pattern_answers.json` (beats, item pattern, why it works) and, when the layout is clear, `work/layout_answers.json`. The key lists and allowed labels are in `work/looks.json`.
- Answer only with the allowed labels. If you cannot tell, use `unknown` or `n/a` and confidence 0.3. Confidence is at most 0.9.
- Never type a word you read on a frame. Only count the words.
- When a shot's first and last frame show different pictures, the measuring missed a cut: put `missed_cut` in its flags and add `split_at_s`, a time in seconds inside the shot, 0.25 s or more from each end.
- Write the files with your file-writing tool. Never put frame text, topic text or brand text into a shell command.

## What done looks like

- `finalize_breakdown.py` printed `BREAKDOWN: N shots, M beats, ...` and exited 0.
- `saves/breakdown.json` passes its fixed-keys check. `saves/breakdown_report.md` has six sections: 1 Card, 2 Overview, 3 Timeline, 4 Shots, 5 Layers, 6 Word budget.
- Exit 1 means a check failed: the line names the shot or beat to fix. Exit 2 is a bad path or argument. Exit 3 is a missing tool (`ffmpeg`, `ffprobe`). Never edit a check to get a pass. After three failed rounds on one check, stop and tell the person.

The reference's frames, words and storyboard are working files. The recipe that calls this block deletes them when it is done. Full interface: README.md.
