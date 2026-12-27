# Sample run

One run of all five steps of `r-reel-remake`, on 2026-11-28, on a Mac with Apple silicon (macOS 26.5.2). An agent acted as the bot. Each step ran in its own fresh folder, and the earlier saves were copied into `prior/`, as the step files say.

**Every input is made up and ours.** No real person, no real voice, no third-party page and no real brand is in this folder or was used by this run.

```text
reference reel  (ffmpeg shapes + a say voice, 21 s, 7 hard-cut shots)
   step 1 --> 7 shots, 5 beats --> our script --> reference deleted
   step 2 --> plan (7 visuals, 5 page cards) --> 5 page pictures of 3 made-up pages
presenter clip  (say voice reads OUR script over the synthetic mannequin clip)
   step 3 --> narration.mp4 + words
   step 4 --> HyperFrames project --> reel.mp4 (24.4 s)
   step 5 --> checks + quality gate + looks --> final.mp4
```

## The inputs

| Input | What it is | Where it came from |
|---|---|---|
| `reference_reel` | 21 s, 1080x1920, seven hard-cut shots of flat colour and simple shapes (a figure, a window above a figure, a window alone), and a voice saying about 65 words about a garden | Made with ffmpeg and the Mac `say` voice (Samantha). Not kept; `make-inputs.sh` rebuilds it |
| `presenter_clip` | 24.4 s, 540x960. The Samantha voice reads our script over the synthetic mannequin clip of CFW Studio (`effects/examples/assets/synthetic_mannequin.mp4`, looped). The script was written first and the clip recorded after it, the normal order | Made with `say` and ffmpeg. Not kept; `make-inputs.sh` rebuilds it |
| `pages` | Three small pages, written for this test with made-up names ("foldwise", "tagnest", "Plumbline Labs"), served on this computer with `python3 -m http.server 8765 --bind 127.0.0.1` | The files are in [`pages/`](pages/). Each page says on it that it is made up |
| `topic`, `cta` | "How a small team keeps a project folder tidy with two free command line tools." and "Follow along for one more tip." | Written for this test |

The mannequin clip is in the CFW Studio repository, not in this recipe folder, so a saved copy of the recipe does not hold it. To make the reference reel and the presenter clip again, run this on a Mac from the top of that repository (`WORKDIR` is a new folder of yours):

```bash
bash recipes/r-reel-remake/examples/sample-run/make-inputs.sh WORKDIR \
  recipes/r-reel-remake/examples/sample-run/script.md effects/examples/assets/synthetic_mannequin.mp4
```

With only `WORKDIR` it makes the reference reel and copies the pages. With a script file it needs the clip too, and stops with a plain message when the clip is missing.

The reference is not a real reel. It only has the shape a reel has: a hook, three items, a close, with a card above a figure in the item shots. The rest of this recipe's checks were run on it exactly as on a real one.

## Versions

macOS 26.5.2 (arm64), Python 3.15.2, Node 25.9.0, ffmpeg 8.1, whisper.cpp 1.8.4 with `ggml-base.en.bin`, Google Chrome 158.0.8127.89 (the page pictures), HyperFrames 0.7.5 with GSAP 3.14.2 and its pinned headless Chrome 131.0.6778.85 (the render).

## Commands and results

`RECIPE_DIR` and `BLOCKS_DIR` pointed at this repository. Each command is the one in the step file.

| Step | Commands | Result |
|---|---|---|
| 1 | `prepare_reference.py`, `b-audio transcribe.py` | exit 0; 65 words |
| 1 | `measure_shots.py`, `make_looks.py`, `finalize_breakdown.py` | exit 0; 7 shots, 6 cuts; `BREAKDOWN: 7 shots, 5 beats, 21.0 s` |
| 1 | `check_script_shape.py --receipt saves/shape.json`, `check_overlap.py` | `SHAPE: PASS (68 words, 5 beats)`, window 0.15; `OVERLAP: PASS (longest shared run 3 words, limit 6)` |
| 1 | `cleanup_reference.py`, then `--check-only` | `CLEANUP: PASS (33 items removed)` |
| 2 | `check_plan.py` | `CHECK PLAN: PASS (7 visuals, 5 pages)` |
| 2 | `capture_pages.py --allow-host 127.0.0.1` (real `b-page-capture`, Chrome 158) | `CAPTURE: done (5 of 5 pages)`; about 5 s in all |
| 3 | `check_script_shape.py --tolerance-from prior/shape.json`, `make_base_reel.py`, `b-audio transcribe.py` | `BASE_REEL: saves/narration.mp4 (24.4 s)`; 68 words, timed |
| 4 | `hf_install.py`, `fetch_gsap.py` | exit 0 (npm took 6 s) |
| 4 | `build_comp.mjs --theme work/theme.json --beat-starts work/beat_starts.json ...` | `COMP: 7 visuals, 24.4 s, 7 caption cues (1 not found in the narration)` |
| 4 | `hf_render.py --quiet` | `LOCAL_ONLY: PASS (8 files scanned)`; lint ok; validate ok with 25 contrast warnings (the allowed kind); render 47.9 s; 732 frames, 1080x1920, 24.43 s; 56 s with the checks |
| 5 | `verify_outputs.py` | `VERIFY: PASS (27 checks)`; `verify.json` records `shape_tolerance` 0.15 and `overlap_limit` 6 |
| 5 | `make_spec.py`, `b-qa-gate check.py --kind reel` | exit 4: every measured check passed, five looks owed (`PASS_WITH_LOOKS`, 10 pass) |
| 5 | looks answered, `check.py --finalize`, `verify_final.py` | `verdict: PASS pass=16 fail=0`; `DELIVERY: PASS` (`final.mp4` is 19 MB and is not kept) |

## What the agent looked at

- **The reference:** the storyboard, and a sheet of all 21 frames (three for each shot). The frames inside a shot are the same, so the labels were easy. It copied no word, because there are no words on the frames.
- **Every page picture:** a half-height slice of three of the five. Each shows the page that was meant, not an error page.
- **The rendered reel:** a sheet of 20 frames, one every 1.2 s, and four single frames at 360 px wide. See `sheet-20-tiles.jpg`.
  - Good: the mannequin is inside the card of every split visual and fills the frame in the hook and the close. Each page card shows a named region (the top of the repository page, then the docs page's "Dry run" box, then the tagnest page). "No. 1" and "No. 2" cards carry the name from `looks.json`. Frame 0 is a drawn cover with no half-made caption.
  - Not good: the paragraph text of a page is small at phone size; headings and code lines are sharp. The narration is a computer voice, and its sound ends at 22.2 s while the clip runs to 24.4 s, so the last two seconds of the close are silent. The "sorts each file" caption cue appears at the planned time with only its first word, because the voice says "sorts each new file".
- The five LOOK rows of the gate were answered "yes" by the same agent that built the reel (`looks-answers.json`). That is a self-check. It is not review and not human acceptance.

## Every deviation from the step files

1. **Step 1 ran twice.** The first script did not follow the "Aim for about" numbers of the report, so the voice said "Number three" more than two seconds before the plan's third item began. Step 1 was run again in a fresh folder with a script that follows the numbers. It reused the first run's answer files for the shots (same reference, same frames).
2. **The hint list ruined the word times.** With the hint list (the step 3 default) whisper.cpp 1.8.4 gave the last 14 words one and the same start time. Step 3 was run again without `--hint-file`: the times came out right, and the name "Tagnest" was heard as "tainest". *Recipe change:* step 3 now says to look at the times and run again without the hint when more than five words share a start time; `verify_outputs.py` refuses such a words file; a test covers it.
3. **The beats of the voice were up to 1.1 s out from the stretched plan.** `build_comp.mjs --beat-starts` was used (3.8, 9.9, 16.8 and 20.0 s). *Recipe change:* step 4 now says to compare the beat starts and when to write the file, for a recording made after the script as well as before it.
4. **The pages are `http://127.0.0.1:8765/...`, not https.** A plan page had to be https, so this sample could not name them. *Recipe change:* the plan accepts `http://127.0.0.1:PORT` pages, and `capture_pages.py` takes `--allow-host 127.0.0.1` (step 2 and step 4 say when). No other plain http page is allowed. Tests cover both.
5. **Pages were checked by status and by their pictures,** not with a browser tool before they were named. Each page was fetched (status 200) and every picture was looked at. The pages are our own, so this is a shorter check than the step describes for pages found on the web.
6. **Two visuals share a page.** Every page-card visual needs a page with its own id, so `repo.html` and `docs.html` each appear twice in `captures.json`. That is 5 Chrome runs for 3 pages.
7. **The widened word window was not needed.** `shape.json` says tolerance 0.15 and `presenter_clip` false, because the clip did not exist when step 1 ran. Steps 3 and 5 read the same number from that file.

## A private run also passed

On the same day, 2026-11-28, the same recipe also ran once end to end on our own presenter clip and real public pages. Its media is not here: the clip shows a real face and voice and the page pictures are of pages that belong to others. Its facts: a reference reel of 45.6 s with 19 shots and 7 beats; a script of 159 words written to match a recording that already existed, so the word window was widened to 0.25 (the recording was 18 percent longer than the reference); 11 public page pictures captured in 31 s; a 61.8 s reel, 1854 frames, rendered in about 125 s with the pinned HyperFrames; `VERIFY: PASS`; and the quality gate `PASS` with pass=16 fail=0 after five looks answered "yes" by the same agent. It ran before this round of fixes (the word-window receipt, the theme file, the folder guard, the local pages). It found six faults that were fixed in the recipe at the time; they are listed in the recipe's `README.md`.

## What this sample does not show

- A HeyGen avatar, a real person's voice, a real reference reel, a real public page, a script that is a different length from the reference, Windows, Linux, any run under CFW Social, or a bot other than this one.
- Whether a person finds the reel good. No person has watched it for this sample.
- The pictures of the pages in motion: the agent looked at stills, not at the playing video.

## What is in this folder

- Step 1: `breakdown.json`, `breakdown_report.md`, `script.md`, `overlap.json`, `shape.json`, `cleanup.json`.
- Step 2: `remake_plan.json`, `plan.md`, `captures.json`.
- Step 4: `comp_receipt.json`.
- Step 5: `verify.json`, `scorecard.json` (the gate before the looks), `looks-answers.json`, `final-scorecard.json`.
- `sheet-20-tiles.jpg`: 20 frames of the final reel, one every 1.2 s.
- `sample-reel-preview.mp4`: the final reel at 540x960, crf 30, mono 64 kb/s audio, about 0.9 MB.
- `pages/`: the three made-up pages. `make-inputs.sh`: rebuilds the reference reel and the presenter clip on a Mac.

The step 3 narration, its words, the page pictures and the full-size reel are not kept, because they are large. Nothing in them is a real person or a third-party page.
