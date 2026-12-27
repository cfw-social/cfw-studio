# Sample run

One real run of the recipe, on 2026-11-28, on macOS (Apple silicon), by an agent acting as the bot. Each step ran in its own fresh folder, with the earlier saves copied into `prior/`, as the per-step folder contract says. The recipe had three steps then. The step that draws the pages was added on 2026-12-26 and run on the same plan (see "What was redone after the run").

```text
step 1: our own reel --> 19 shots, 135 whisper entries --> agent fills the answers --> breakdown.json
        agent writes our script --> shape and overlap checks --> reference deleted --> cleanup.json
step 2: prior/breakdown.json + prior/script.md --> agent writes the plan --> check_plan.py --> remake_plan.json, plan.md, scene_plan.json
then:   prior/* --> verify_outputs.py --> verify.json                              (today this is step 4)
later:  prior/remake_plan.json + prior/script.md --> draw_plan.py --> page_1.png ... page_5.png, pages.json   (today this is step 3)
```

## The input

- **Reference:** one of our own reels, made with HyperFrames and a scratch voice. It is 45.6 s, 1080x1920, 30 fps, with sound. We have the right to publish it. Its presenter area is a grey placeholder card ("your footage goes here"), not a person, so the presenter answers describe that card.
- **Topic:** "five free video effects from CFW Studio that make a reel look pro".
- **cta:** "link in bio". **presenter:** yes.
- **The reference is on the same topic as our version.** That is a limit of this sample: it shows the pipeline run, not topic separation. The reel's captions on the frames name the same kind of things our script talks about.

## What ran

The step files' own bash blocks, in order, in three scratch work folders outside this repository, with `RECIPE_DIR` and `BLOCKS_DIR` pointing at this repository.

| Step | What ran | Result |
|---|---|---|
| 1 | `prepare_reference.py`, then `b-audio` with the real whisper.cpp 1.8.4 and `ggml-base.en.bin` (a model path, outside the work folder) | 135 whisper entries |
| 1 | `measure_shots.py` | 19 shots, 18 cuts, 3.95 cuts per 10 s, 57 frames and a storyboard |
| 1 | `make_looks.py`, the agent's answers, `finalize_breakdown.py` | `BREAKDOWN: 19 shots, 7 beats, 45.6 s`; the report's word budget gives a script range of 115 to 155 words and a budget for each beat |
| 1 | the agent's script, `check_script_shape.py`, `check_overlap.py` | `SHAPE: PASS (134 words, 7 beats)`, `OVERLAP: PASS (longest shared run 3 words, limit 6)` |
| 1 | `cleanup_reference.py` (and `--check-only`) | `CLEANUP: PASS (86 items removed)`. The agent had made five contact sheets under `work/`; they were deleted with the rest |
| 2 | the agent's plan, then `check_plan.py` | `PLAN: PASS`; scene plan checked by `b-broll-sync`'s `validate-scene-plan.js` (node present): `OK: 18 scenes covering 45.6s`; `CHECK PLAN: PASS (19 visuals, 18 scenes, scene plan checked)` |
| last | `verify_outputs.py`, on `prior/` only | `VERIFY: PASS (15 checks, scene plan validator: ok)` |

No speech model was downloaded. No network call was made by the recipe's scripts.

Word counts: 135 is the number of whisper entries (`video.word_count` in the breakdown). The overlap receipt counts normalised tokens, so it says 137 reference words and 134 script words. They are different counts of the same speech.

## What was redone after the run

The run was made when the breakdown scripts were still inside this recipe. They have since moved into the block `b-reel-breakdown`, and its report is now layered. So, on the same day and with no new media work:

- `breakdown_report.md` was built again from the run's own `breakdown.json` with the block's `finalize_breakdown.py` report writer (the answers, the frames and the transcript were not used, and are gone).
- `plan.md` was built again with `check_plan.py` from the run's own plan, which now ends with a "Pages to capture" list (none here). `remake_plan.json` and `scene_plan.json` came out byte for byte the same, and the scene plan passed `b-broll-sync`'s validator again.
- `captures.json` was added by `capture_pages.py` (status `none`), and `verify_outputs.py` was run again on the nine saves: `VERIFY: PASS (17 checks, scene plan validator: ok)`.
- `overlap.json` and `cleanup.json` are from the original run and were not made again. The clean-up scan did not run on the new report.

On 2026-12-26, on macOS with Google Chrome 158 and `b-page-capture`: `draw_plan.py` drew the saved plan and script as five pages in about 5 seconds. The brief gave a name and no colours, so the pages use the plain dark set. Each page passed the measured checks of `b-qa-gate`, and an agent looked at all five. A review then found that the shoot list, and so page 1, named only two of the nine visuals that need the presenter on camera: it left out the split screens. `plan.md` and the pages were made again with the corrected scripts. Only the shoot list, page 1 and `pages.json` changed. Then `verify_outputs.py` ran on all the saves: `VERIFY: PASS (22 checks, scene plan validator: ok)`.

On 2026-12-27 steps 2 to 4 ran again on the same saved plan and script, after the scripts were corrected once more. Only `plan.md`, page 1 and `pages.json` changed. `verify_outputs.py` passed with the same 22 checks.

## How the answers were filled

By the agent's own vision. The agent opened the three frames of every shot (as one side-by-side sheet for each group of four or fewer shots, so every frame was seen) and three full-size frames to measure the layout boxes and sample three colours. It wrote `work/shot_answers.json`, `work/pattern_answers.json` and `work/layout_answers.json`. It counted words on the frames and did not type any. No shot showed two different pictures, so no `split_at_s` was needed here. A different bot may answer differently: the labels are a judgement, with confidence at most 0.8 here.

The agent did not open the transcript at any point. It had seen the frames, which show the reel's captions; the overlap check compares what is said, not what is on screen.

It chose five effects from `effects/` (`e-stamp`, `e-pullback`, `e-countdown-behind`, `e-scribble-outline`, `e-glass-card`) and one visual for each reference shot, with the reference's beat lengths.

## What is in this folder

| File | What |
|---|---|
| `breakdown.json`, `breakdown_report.md` | The reference as numbers and labels, and the layered report made from it: card, overview, timeline, shots, layers, word budget (step 1) |
| `script.md`, `overlap.json`, `shape.json`, `cleanup.json` | Our script and the three receipts (step 1). `shape.json` records the word window (0.15) and was made again on 2026-11-28 from the saved breakdown and script, because the recipe now saves it |
| `remake_plan.json`, `plan.md` | Our plan, visual by visual, with a shoot list and a build list (step 2) |
| `scene_plan.json` | The scene plan in `b-broll-sync`'s format. The reference's fourth shot lasts 0.97 s, so its visual (V04) was merged into the one before it (step 2) |
| `captures.json` | The page capture receipt (step 2). Our plan names no page, so nothing was captured and the status is `none` |
| `page_1.png` to `page_5.png`, `pages.json` | The plan as pages, and the list of them (step 3). Page 1 and the list are from 2026-12-27, the other pages from 2026-12-26 |
| `verify.json` | The final check (step 4). Made again on 2026-12-26, and with the same result on 2026-12-27, from the saves in this folder: it also shows the word window (0.15) and the overlap limit (6), and passed (22 checks, scene plan validator ok) |
| `storyboard.jpg` | The middle frame of every shot of our own reel, six to a row. Step 1 deletes the storyboard, so this is the one `measure_shots.py` made in the same step 1 run, copied out before the clean-up |

Left out on purpose: the transcript, the audio, the frames, `looks.json`, the contact sheets and the answer files. Step 1 deleted the first five and checked they were gone.

## Not shown by this run

A capture of a web page (the plan names none), brand colours on the pages, a reference reel made by someone else, a different topic from the reference, a real presenter, a missed cut fixed with `split_at_s`, Windows, Linux, a run through CFW Social, and a bot other than this one.
