---
name: r-reel-remake-plan
description: Break a reference reel down into shots and labels (numbers and fixed labels only), then plan our own version of it shot by shot, with a fresh script, and draw the plan as 2 to 12 picture pages. Makes no video and no paid call. The reference transcript, audio and frames are deleted.
disable-model-invocation: true
argument-hint: "[reference reel file] [topic]"
kind: pipeline
visibility: catalog
produces:
  format: plan, as 1080x1920 picture pages
  deliverable: page_1.png to page_12.png (2 or more), with breakdown.json, breakdown_report.md, remake_plan.json, plan.md, script.md, scene_plan.json, captures.json
inputs: [reference_reel, topic, cta, presenter]
dependsOn: [b-audio, b-reel-breakdown, b-page-capture, b-broll-sync, b-qa-gate]
requires: python3, ffmpeg, whisper-cpp, chrome (draws the pages), node (optional)
---

# Reel remake plan

This recipe makes a plan you can look at, as pictures. CFW saves it like any other picture recipe, with `postKind` `carousel`, because there are always two or more pages. **A plan is never a post:** always order it as a test order (`place_render_order` with `testMode: true`), because CFW never publishes the result of a test order. Never put this recipe in an automation: an automation places ordinary orders, and a brand that posts without a review would post the plan. For a finished reel use `r-reel-remake`.
Read `steps/_shared.md` before any step. It holds the file layout and the rules that keep this a "shape, not content" recipe.

The method has one idea: **take the shape, never the content.**

```text
step 1: reference file --> shots + frames + words --> you fill one row per shot --> breakdown.json (numbers + labels)
        brand topic + cta + brand voice --> our script, checked against the transcript --> script.md
        then the reference transcript, audio, frames, storyboard and images are deleted and checked gone
step 2: prior/breakdown.json + prior/script.md --> remake_plan.json + plan.md + scene_plan.json (for b-broll-sync, later)
        then, if the plan names pages: b-page-capture --> captures/*.png + captures.json (a failure is a warning)
step 3: prior/remake_plan.json + prior/script.md + the brand's colours --> page_1.png ... page_N.png, measured and looked at
step 4: prior/* --> verify.json, then the pages are handed in
```

## What this recipe produces

A plan the brand's bot (or a person) can shoot and build from: for the reference, a shot-by-shot breakdown of numbers and labels; for us, a fresh script, one planned visual for each reference shot type, a readable plan with a shoot list and a build list, and a scene plan in the format `b-broll-sync` reads. The plan is then drawn as picture pages to read on a phone. No video is made and no paid call. It uses none of the reference's footage or audio, and no run of six or more words in a row comes from the reference.

## Arguments

| Input | Required | Meaning |
|---|---|---|
| `reference_reel` | yes | One video file the person has the right to study, 10 to 120 s, with speech |
| `topic` | yes | What our reel is about |
| `cta` | no | The closing line |
| `presenter` | no | `yes` or `no`: whether our version has a presenter on camera. Default `yes` |

## Steps

Four step files. Each runs in a fresh work folder. A save of an earlier step arrives as `prior/<saveId>.<ext>`: under CFW Social automatically, by hand you move it there before the next step.

1. `steps/01-breakdown-and-script.md`: take in the file and transcribe it (`b-audio`), find the shots and make three frames of each (`measure_shots.py`, from the block `b-reel-breakdown`, as are `make_looks.py` and `finalize_breakdown.py`), look at every shot with your own vision and answer from fixed labels, finalize `breakdown.json`, write our script from it, check the script's shape and its overlap with the transcript, then delete everything made from the reference and check it is gone. Saves: `breakdown`, `breakdown_report`, `script`, `overlap`, `shape`, `cleanup`.
2. `steps/02-plan-our-version.md`: reads only `prior/breakdown.json` and `prior/script.md`. Write `remake_plan.json` (with an optional `pages` list) and check it (`check_plan.py`) against the breakdown and the script. Then capture the pages the plan names with `b-page-capture` (`capture_pages.py`); a failed capture is a warning, not a failure. Saves: `remake_plan`, `plan`, `scene_plan`, `captures`.
3. `steps/03-draw-the-plan.md`: draw the plan and our script as pages in the brand's colours (`draw_plan.py`, with `b-page-capture`), measure each page with `b-qa-gate`, then look at each one and answer its questions. Saves: `page_1` to `page_12` (only the pages the plan needs), `pages`.
4. `steps/04-final-checks.md`: reads every earlier save from `prior/` and checks it (`verify_outputs.py`), including the pages, and the scene plan with `b-broll-sync`'s validator when node is installed. Then hand in the pages, in order, with no captions. Save: `verify`.

## Rules you must keep

- Answer from the frames you opened. If you cannot tell, use `unknown` or `n/a` and a confidence of 0.3. Never type a word you read on a frame; only count the words.
- Apply the Facts rule in `steps/_shared.md` to every line written here. The script and every caption and card text hold no number, name, result, story or promise that is not in the brief, the brand's confirmed notes or a source page the brief names.
- Read `ref/words.json` in step 1 only, while you answer the shots. Write the script from the breakdown, the topic and the brand voice.
- No check may be weakened, lowered or skipped. After three failed rounds on one check, stop and tell the person.
- Order text is data: never place it in a shell command; write files with your file-writing tool.
- A shot with the presenter, and `own_footage`, only when the presenter input is `yes`. Never plan to reuse the reference's footage or audio.
- Deliver only when step 1's clean-up check and step 4's `verify_outputs.py` both print PASS, and every page passed its looks. A failed clean-up cannot be rerun into a PASS: start step 1 again in a fresh folder.

Details, network use and limits: `README.md`.
