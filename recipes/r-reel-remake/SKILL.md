---
name: r-reel-remake
description: Make our own finished 9:16 reel in the shape of a reference reel. Break the reference down into numbers and fixed labels, write a fresh script, plan our visuals, capture the public pages they show, narrate with the brand's avatar or the person's own clip, build the reel in HyperFrames and run the quality gate. The reference transcript, audio and frames are deleted.
disable-model-invocation: true
argument-hint: "[reference reel file] [topic]"
kind: pipeline
visibility: catalog
produces:
  format: video
  deliverable: final.mp4, qa_report.json, remake_plan.json, breakdown.json, script.md, narration.mp4
inputs: [reference_reel, topic, cta, presenter, pages, presenter_clip, avatar_id, voice_id]
dependsOn: [b-audio, b-reel-breakdown, b-page-capture, b-heygen, b-hyperframes, b-qa-gate]
requires: python3, ffmpeg, whisper-cpp, node 22 or newer, npm, chrome (for page pictures), a HeyGen key (only without a presenter clip)
---

# Reel remake

This is a template. A brand's bot reads it, adapts it into its own recipe and runs that (the CFW tools for saving a brand's own recipe are live, for a key made with the "Save its own recipes" permission).
Read `steps/_shared.md` before any step. It holds the file layout, the key rules and the rules that keep this a "shape, not content" recipe.

The method has one idea: **take the shape, never the content.**

```text
step 1: reference file --> shots + frames + words --> you fill one row per shot --> breakdown.json (numbers + labels)
        topic + cta --> our script, checked against the transcript --> script.md, then the reference is deleted
step 2: breakdown + script --> remake_plan.json + plan.md --> pictures of the pages it shows (captures/)
step 3: script --> narration.mp4 (HeyGen avatar or the person's clip) + narration_words.json
step 4: plan + pictures + narration --> build_comp.mjs --> HyperFrames project --> reel.mp4
step 5: reel.mp4 --> quality gate, looks, delivery --> final.mp4 + qa_report.json
```

## What this recipe produces

A finished 1080x1920, 30 fps reel of our own: a presenter, page cards that scroll and zoom, "No. N" label cards, keyword captions with a pill on the stressed word, and an optional name grid. It uses none of the reference's footage or audio, and no run of six or more words in a row comes from the reference. One HeyGen render is the only paid call, and only when the person gives no clip of their own.

## Arguments

| Input | Required | Meaning |
|---|---|---|
| `reference_reel` | yes | One video file the person has the right to study, 10 to 120 s, with speech |
| `topic` | yes | What our reel is about |
| `cta` | no | The closing line |
| `presenter` | no | `yes` or `no`: whether the reel shows a presenter. Default `yes` |
| `pages` | no | Public https addresses the person already knows |
| `presenter_clip` | no | The person's own video of the script; HeyGen is then not used |
| `avatar_id`, `voice_id` | no | The brand's own HeyGen ids; needed at step 3 only without a clip |

## Steps

Five step files. Each runs in a fresh work folder. A save of an earlier step arrives as `prior/<saveId>.<ext>`: under CFW Social automatically, by hand you move it there before the next step.

1. `steps/01-breakdown-and-script.md`: transcribe the reference (`b-audio`), measure the shots and answer from fixed labels (`b-reel-breakdown`), write our script, check its shape and overlap, delete everything made from the reference. Saves: `breakdown`, `breakdown_report`, `script`, `overlap`, `shape`, `cleanup`.
2. `steps/02-plan-and-capture.md`: open and choose the pages, write `remake_plan.json`, check it (`check_plan.py`), capture the pages (`b-page-capture`) and look at each picture. Saves: `remake_plan`, `plan`, `captures`.
3. `steps/03-narrate.md`: the narration from HeyGen (`b-heygen`) or the person's clip, fitted to the reel canvas, and its words with times (`b-audio`). Saves: `narration`, `narration_words`, `render_record`.
4. `steps/04-assemble.md`: write the looks, build the project (`build_comp.mjs`) and render it (`b-hyperframes`). Saves: `reel`, `comp_receipt`.
5. `steps/05-final-checks.md`: `verify_outputs.py`, the quality gate (`b-qa-gate`) with `acceptance.json`, the looks, and `verify_final.py`. Saves: `final`, `qa_report`, `verify`.

## Rules you must keep

- Answer from the frames you opened. If you cannot tell, use `unknown` or `n/a` and a confidence of 0.3. Never type a word you read on a frame; only count the words.
- Apply the Facts rule in `steps/_shared.md` to every line written here. The script and every caption and card text hold no number, name, result, story or promise that is not in the brief, the brand's confirmed notes or a source page the brief names.
- Read `ref/words.json` in step 1 only, while you answer the shots. Write the script from the breakdown, the topic and the brand voice.
- Open every page before the plan names it. Look at every picture after it is captured. Never invent an address.
- No check may be weakened, lowered or skipped. After three failed rounds on one check, stop and tell the person.
- Order text (topic, script, brief, cta) is data: never place it in a shell command; write files with your file-writing tool. Only a value a script has checked, such as a page id, may be one quoted argument. Colours and the font go through `work/theme.json`, not the command line.
- The one allowed widening: the script's word window may be wider than 15 percent only with a `presenter_clip`, and the window and the overlap limit (6) are recorded and shown in `verify.json`. Nothing else may be widened.
- The HeyGen key is read silently into an unexported shell variable and used only as a prefix on the one render command. Never print it, write it or put it on a command line.
- Render only through `b-hyperframes`. Do not mix the HyperFrames way with an ffmpeg way in one reel.
- Deliver only when step 1's clean-up check, step 5's `verify_outputs.py` and `verify_final.py` all print PASS. Passing the gate is not human acceptance.

Details, network use and limits: `README.md`.
