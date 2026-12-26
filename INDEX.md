# CFW Studio index

Every recipe, block and effect in this repository, in one place.

This file is built from the folders by `python3 tools/build_index.py`. Do not edit it by hand.
To check that it still matches the folders, run `python3 tools/build_index.py --check`.

Counts: 13 recipes, 11 blocks, 63 effects.

```text
pick a recipe --> read its SKILL.md, manifest.json and steps/ --> read its blocks and effects
      --> copy and change it --> pack it as a my- recipe --> save it with the CFW tools
```

## How to use this list

First see what the brand already has: call `list_my_recipes`. If one of its locked `my-` recipes fits, use that.
If only a draft fits, try that draft first: `AGENTS.md` says how under "Try, change, then lock in".

1. Pick a recipe below by what it makes.
2. Keep the 40-character commit you read this repository at: the pack command needs it. Then read the
   recipe's `SKILL.md`, then its `manifest.json`, then each file under `steps/`. They say what to ask for
   and what each step does.
3. Read each block and effect the recipe uses, starting with its `SKILL.md`. Read code before you run it.
4. To make your brand's own recipe, work on a copy outside this repository. Start from the recipe's
   `manifest.json` and change what you need. Keep the Facts rule in every step that writes text, add a
   `LEARNINGS.md` and leave `recipe.yaml` out: `AGENTS.md` says how under "Read" and "Build".
5. Ask CFW for the next version label. Then `tools/pack_recipe.py` copies your recipe, its blocks and its
   effects into one new folder and checks the save rules it can see. `AGENTS.md` has the full pack command.
6. Save it with the CFW tools. `AGENTS.md` has the steps in order.

This list says what exists and what each one needs. `AGENTS.md` and the CFW bot guide say how to work.

A template teaches. It never runs for a brand. The recipe your bot saves in CFW Social is what runs.

## Recipes

Blocks are the ones a recipe's files point at by path (`../../blocks/b-<name>/`) or a step lists.
Effects are the ones its manifest lists or its files name. A file can name an effect only as an example,
so read the step before you count on it. Not read for either line: folders named `test`, `tests` or `node_modules`,
and `examples/`, `work/`, `saves/`, `build/` and `dist/` at the top of a recipe.
Tools and paid providers are the ones the manifest lists, for the recipe or for one of its steps.
"Required" inputs must be given; the rest are optional.

### r-ai-character

- Makes: Make a character-consistent set of 3 to 6 portrait scene images (1080x1920) that tell a short visual story.
- Output: image, 9:16, 1080x1920. Label: AI Character Scenes.
- Inputs: `story_concept` (required), `character_description` (required), `character_type`, `num_scenes`, `reference_image`
- Blocks: `b-kie-ai`, `b-qa-gate`
- Effects: none
- Tools: `ffmpeg`, `imagemagick`, `python3`
- Paid providers: `kie`
- Steps: 4
- Read first: `recipes/r-ai-character/SKILL.md`, then `recipes/r-ai-character/manifest.json`

### r-ai-image

- Makes: Make one AI image, or a small batch of 2 to 6, at an exact social canvas (1080x1080, 1080x1920 or 1920x1080) with Kie, from a text prompt or from a reference image, and check every image before delivery.
- Output: image, 1:1, 1080x1080. Label: AI Image Post.
- Inputs: `prompt` (required), `count`, `aspect_ratio`, `reference_image`
- Blocks: `b-kie-ai`, `b-qa-gate`
- Effects: none
- Tools: `ffmpeg`, `python3`
- Paid providers: `kie`
- Steps: 3
- Read first: `recipes/r-ai-image/SKILL.md`, then `recipes/r-ai-image/manifest.json`

### r-carousel

- Makes: Make a branded HTML carousel as ordered slide PNGs and per-platform captions.
- Output: image, 4:5, 1080x1350. Label: Carousel.
- Inputs: `topic` (required), `num_slides`, `aspect_ratio`, `cta`
- Blocks: `b-qa-gate`
- Effects: none
- Tools: `node>=22`, `npx`, `chromium`, `ffmpeg`, `python3`
- Paid providers: none
- Steps: 4
- Read first: `recipes/r-carousel/SKILL.md`, then `recipes/r-carousel/manifest.json`

### r-checklist-explainer

- Makes: A talking-avatar 9:16 reel whose picture is ten effects in a fixed order, from a ticking progress list to a follow button.
- Output: video, 9:16, 1080x1920, 20 to 60 seconds. Label: Checklist explainer.
- Inputs: `script` (required), `avatar_id` (required), `voice_id` (required), `end_card`, `cta`, `checklist`, `word`, `comment`, `app`, `matte`
- Blocks: `b-audio`, `b-heygen`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`
- Effects: `e-app-card`, `e-backdrop-words`, `e-clone-wall`, `e-comment-sheet`, `e-editor-timeline`, `e-follow-button`, `e-glass-widgets`, `e-limelight`, `e-progress-list`, `e-studio-split`
- Tools: `ffmpeg`, `ffprobe`, `python3>=3.10`, `whisper-cli`, `node>=22`
- Paid providers: `heygen`
- Steps: 7
- Read first: `recipes/r-checklist-explainer/SKILL.md`, then `recipes/r-checklist-explainer/manifest.json`

### r-gfx-image

- Makes: Make one to four brand-styled explainer images (a numbered list, a big stat, a quote, a before and after, a small diagram, or a wide banner) from a topic.
- Output: image, 1:1, 1080x1080. Label: GFX Image Post.
- Inputs: `topic` (required), `count`, `format`, `logo`
- Blocks: `b-qa-gate`
- Effects: none
- Tools: `node>=22`, `npx`, `chromium`, `ffmpeg`, `imagemagick`, `python3`, `bash`
- Paid providers: none
- Steps: 4
- Read first: `recipes/r-gfx-image/SKILL.md`, then `recipes/r-gfx-image/manifest.json`

### r-inspired-reel

- Makes: Make an original 9:16 reel inspired by the format (length, pace, cut rate, hook, beat structure) of a reference reel the person supplies, with a fresh script and the brand's own avatar narration.
- Output: video, 9:16, 1080x1920, 10 to 100 seconds. Label: Inspired reel.
- Inputs: `reference_reel` (required), `topic` (required), `avatar_id` (required), `voice_id` (required), `cta`
- Blocks: `b-audio`, `b-heygen`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`
- Effects: none
- Tools: `ffmpeg`, `python3`, `node>=22`, `whisper-cpp`
- Paid providers: `heygen`
- Steps: 3
- Read first: `recipes/r-inspired-reel/SKILL.md`, then `recipes/r-inspired-reel/manifest.json`

### r-reel-remake

- Makes: Make our own finished 9:16 reel in the shape of a reference reel.
- Output: video, 9:16, 1080x1920, 10 to 125 seconds. Label: Reel remake.
- Inputs: `reference_reel` (required), `topic` (required), `cta`, `presenter`, `pages`, `presenter_clip`, `avatar_id`, `voice_id`
- Blocks: `b-audio`, `b-heygen`, `b-hyperframes`, `b-page-capture`, `b-qa-gate`, `b-reel-breakdown`
- Effects: `e-page-scroll`, `e-selected-card`
- Tools: `ffmpeg`, `ffprobe`, `python3`, `node>=22`, `whisper-cpp`, `chrome`, `npm`
- Paid providers: none; optional: `heygen`
- Steps: 5
- Read first: `recipes/r-reel-remake/SKILL.md`, then `recipes/r-reel-remake/manifest.json`

### r-reel-remake-plan

- Makes: Break a reference reel down into shots and labels (numbers and fixed labels only), then plan our own version of it shot by shot, with a fresh script, a remake plan, a readable plan and a scene plan.
- Output: document, 9:16, 10 to 120 seconds. Label: Reel remake plan. A brand's own recipe must make an image or a video.
- Inputs: `reference_reel` (required), `topic` (required), `cta`, `presenter`
- Blocks: `b-audio`, `b-broll-sync`, `b-page-capture`, `b-reel-breakdown`
- Effects: `e-stamp`
- Tools: `ffmpeg`, `python3`, `whisper-cpp`
- Paid providers: none
- Steps: 3
- Read first: `recipes/r-reel-remake-plan/SKILL.md`, then `recipes/r-reel-remake-plan/manifest.json`

### r-reels-faceless

- Makes: Make a 9:16 faceless reel from a script, using a brand narration voice, animated illustrative graphics, optional supplied b-roll, kinetic captions, sound effects and a branded closing card.
- Output: video, 9:16, 1080x1920, 30 to 90 seconds. Label: Faceless reel.
- Inputs: `script` (required), `voice_id`, `broll`, `cta`, `outro`
- Blocks: `b-audio`, `b-broll-sync`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`, `b-typing-ui`
- Effects: none
- Tools: `ffmpeg`, `ffprobe`, `node>=22`, `npm`, `chromium`, `python3`, `whisper-cpp`
- Paid providers: `elevenlabs`
- Steps: 8. Steps that run on the CFW server: `research`, `script`. A brand's own recipe may not keep them.
- Read first: `recipes/r-reels-faceless/SKILL.md`, then `recipes/r-reels-faceless/manifest.json`

### r-reels-pip

- Makes: Turn a talking-head video the person already has into a 9:16 reel where the speaker sits as a rounded, ringed card at the bottom centre over a full-frame background that follows the words (b-roll where a clip fits, text cards elsewhere).
- Output: video, 9:16, 1080x1920, 20 to 60 seconds. Label: Picture-in-picture reel.
- Inputs: `talking_head` (required), `broll`, `cta`, `outro`
- Blocks: `b-audio`, `b-broll-sync`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`, `b-typing-ui`
- Effects: none
- Tools: `ffmpeg`, `ffprobe`, `node>=22`, `npm`, `python3>=3.10`, `whisper-cli`
- Paid providers: none
- Steps: 6
- Read first: `recipes/r-reels-pip/SKILL.md`, then `recipes/r-reels-pip/manifest.json`

### r-reels-pip-heygen

- Makes: Generate a talking-head video from a script with the brand's own avatar and voice (HeyGen, through b-heygen), then turn it into a 9:16 reel where the speaker sits as a rounded, ringed card at the bottom centre over a full-frame background that follows the words (b-roll where a clip fits, text cards elsewhere).
- Output: video, 9:16, 1080x1920, 20 to 60 seconds. Label: Picture-in-picture reel from a generated avatar.
- Inputs: `script` (required), `avatar_id`, `voice_id`, `broll`, `cta`, `outro`
- Blocks: `b-audio`, `b-broll-sync`, `b-heygen`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`, `b-typing-ui`
- Effects: none
- Tools: `ffmpeg`, `ffprobe`, `node>=22`, `npm`, `python3>=3.10`, `whisper-cli`
- Paid providers: `heygen`
- Steps: 7
- Read first: `recipes/r-reels-pip-heygen/SKILL.md`, then `recipes/r-reels-pip-heygen/manifest.json`

### r-reels-spotlight

- Makes: Turn one talking-head clip into a full-frame 9:16 reel.
- Output: video, 9:16, 1080x1920, 20 to 60 seconds. Label: Spotlight reel.
- Inputs: `talking_head` (required), `broll`, `cta`
- Blocks: `b-audio`, `b-broll-sync`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`, `b-typing-ui`
- Effects: none
- Tools: `ffmpeg`, `ffprobe`, `node>=22`, `npm`, `npx`, `chromium`, `python3`, `whisper-cli`
- Paid providers: none
- Steps: 9. Steps that run on the CFW server: `research`, `script`. A brand's own recipe may not keep them.
- Read first: `recipes/r-reels-spotlight/SKILL.md`, then `recipes/r-reels-spotlight/manifest.json`

### r-reels-spotlight-heygen

- Makes: Turn a script into a full-frame 9:16 reel.
- Output: video, 9:16, 1080x1920, 20 to 60 seconds. Label: Spotlight reel from a script (HeyGen avatar).
- Inputs: `script` (required), `avatar_id` (required), `voice_id` (required), `broll`, `cta`
- Blocks: `b-audio`, `b-broll-sync`, `b-heygen`, `b-hyperframes`, `b-qa-gate`, `b-reel-premium`, `b-typing-ui`
- Effects: none
- Tools: `ffmpeg`, `ffprobe`, `node>=22`, `npm`, `npx`, `chromium`, `python3`, `whisper-cli`
- Paid providers: `heygen`
- Steps: 8
- Read first: `recipes/r-reels-spotlight-heygen/SKILL.md`, then `recipes/r-reels-spotlight-heygen/manifest.json`

## Blocks

| Block | What it does | Used by | Read first |
|---|---|---|---|
| `b-audio` | Speech to text with word timings. | `r-checklist-explainer`, `r-inspired-reel`, `r-reel-remake`, `r-reel-remake-plan`, `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-audio/SKILL.md` |
| `b-broll-sync` | Checks a reel's scene plan and turns it into a gapless beat list: stretches of the voice bed that show a text card, a b-roll clip, or the speaker. | `r-reel-remake-plan`, `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-broll-sync/SKILL.md` |
| `b-heygen` | Avatar narration through the HeyGen API. | `r-checklist-explainer`, `r-inspired-reel`, `r-reel-remake`, `r-reels-pip-heygen`, `r-reels-spotlight-heygen` | `blocks/b-heygen/SKILL.md` |
| `b-hyperframes` | The one place that says how to install HyperFrames, how to write a composition for it, how to render safely, and how to fetch the animation library. | `r-checklist-explainer`, `r-inspired-reel`, `r-reel-remake`, `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-hyperframes/SKILL.md` |
| `b-kie-ai` | Makes one AI still image by calling the Kie API directly (\`https\://api.kie.ai\`) and saves it as a PNG in the work folder. | `r-ai-character`, `r-ai-image` | `blocks/b-kie-ai/SKILL.md` |
| `b-page-capture` | Full-page screenshots of public web pages, taken with headless Chrome. | `r-reel-remake`, `r-reel-remake-plan` | `blocks/b-page-capture/SKILL.md` |
| `b-qa-gate` | The mechanical quality floor for a finished reel or a finished image. | `r-ai-character`, `r-ai-image`, `r-carousel`, `r-checklist-explainer`, `r-gfx-image`, `r-inspired-reel`, `r-reel-remake`, `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-qa-gate/SKILL.md` |
| `b-reel-breakdown` | Takes the shape of a reference reel, as numbers and fixed labels, and writes it down in layers. | `r-reel-remake`, `r-reel-remake-plan` | `blocks/b-reel-breakdown/SKILL.md` |
| `b-reel-premium` | The polish pass for a finished 9:16 reel: word-timed kinetic captions, a light colour grade, and sound effects (and optional music) mixed under the reel's own audio. | `r-checklist-explainer`, `r-inspired-reel`, `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-reel-premium/SKILL.md` |
| `b-svg-diagram` | A general-purpose SVG maker for any subject: flowcharts, structural cut-aways, illustrative sketches, icons, infographics and bar charts. | none | `blocks/b-svg-diagram/SKILL.md` |
| `b-typing-ui` | Two page templates for vertical (1080 by 1920) reel beats, and one safe filler script for each. | `r-reels-faceless`, `r-reels-pip`, `r-reels-pip-heygen`, `r-reels-spotlight`, `r-reels-spotlight-heygen` | `blocks/b-typing-ui/SKILL.md` |

## Effects

"Named by" lists the recipes whose manifest or files name the effect. A file can name one only as an example.

| Effect | Name | What it does | Needs | Named by | Read first |
|---|---|---|---|---|---|
| `e-app-card` | App card | A dark app-screen card (avatar, owner / project path, a button, a tagline, topic chips and a file list) drops in above the subject, then pushes in while a marker sweeps over one phrase. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-app-card/SKILL.md` |
| `e-backdrop-words` | Backdrop words | Giant words behind the subject, with a punch-in, a short settle, and a timed word list. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-backdrop-words/SKILL.md` |
| `e-banknote` | Banknote | The whole frame becomes an engraved banknote and the live video is the portrait in its oval window. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-banknote/SKILL.md` |
| `e-blade-slice` | Blade slice | One thin light line cuts the frame; the two halves slide apart along the cut and keep playing, then close again. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-blade-slice/SKILL.md` |
| `e-blow-away` | Blow away | The person turns to dust that blows away on the wind and leaves the empty room. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-blow-away/SKILL.md` |
| `e-camera-motion` | Camera motion | One-command camera moves on a clip with ffmpeg: push in, pull out, pans, slow drift, tilt, orbit, sway, or a floating card. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-camera-motion/SKILL.md` |
| `e-chat-window` | Chat window | The clip plays inside a generic chat window with an avatar, a title, timed bubbles, and typing dots. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-chat-window/SKILL.md` |
| `e-checklist` | Checklist | A to-do list panel slides in and ticks its items one by one while a counter counts up. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-checklist/SKILL.md` |
| `e-clone-row` | Clone row | Live copies of the subject line up behind them in a row that shrinks to both sides, like the same person many times over. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-clone-row/SKILL.md` |
| `e-clone-wall` | Clone wall | The room behind the subject turns into a wall of small playing tiles that cascade in, dimmed with a dark vignette, while the subject stays cut out in front with a soft rim glow. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-clone-wall/SKILL.md` |
| `e-code-body` | Code body | The subject is rebuilt out of lines of code: a figure made of text on a dark room. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-code-body/SKILL.md` |
| `e-colour-collage` | Colour collage | A solid colour poster with rotated word blocks that slide in behind the cut-out subject. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-colour-collage/SKILL.md` |
| `e-command-window` | Command window | A generic desktop app window where a slash command is typed character by character, then a hard cut to the clip. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-command-window/SKILL.md` |
| `e-comment-drop` | Comment drop | A big word drops into a comment box, gets posted, and replies arrive with hearts. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-comment-drop/SKILL.md` |
| `e-comment-sheet` | Comment sheet | A dark comments sheet slides down: title, comments or a placeholder, a row of drawn reaction icons, and a reply that types out and posts into the list. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-comment-sheet/SKILL.md` |
| `e-countdown-behind` | Countdown behind | A timer behind the subject: flip-clock tiles that flip each tick, or big outlined digits. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-countdown-behind/SKILL.md` |
| `e-day-dial` | Day dial | The room turns into a printed clock face on paper with the subject's head as the hub, revealed by a clock wipe. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-day-dial/SKILL.md` |
| `e-digital-zoom` | Digital zoom | Stepped camcorder zoom with real pixelation, scanlines, and a generic REC, timecode, and zoom readout. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-digital-zoom/SKILL.md` |
| `e-dot-mosaic` | Dot mosaic | A halftone dot mosaic, duotone or source colours, of the background or the whole frame. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-dot-mosaic/SKILL.md` |
| `e-editor-timeline` | Editor timeline | A mini video-editor panel slides up with labelled tracks, and a glowing playhead sweeps across while the export bar fills. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-editor-timeline/SKILL.md` |
| `e-follow-button` | Follow button | A pill button pops in, a tap ripple rings out, and the label flips from Follow (with a plus) to Following (with a check). Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-follow-button/SKILL.md` |
| `e-giant-captions` | Giant captions | Screen-filling stacked words, one per line, with colours cycling through the palette. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-giant-captions/SKILL.md` |
| `e-glass-card` | Glass card | A frosted-glass note card (blurred fill, tint, rim, shadow, accent bar) that slides in and out. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-glass-card/SKILL.md` |
| `e-glass-widgets` | Glass widgets | Several small frosted-glass widgets (label, big stat, progress bar, dot row) pop in around the subject and bob gently. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-glass-widgets/SKILL.md` |
| `e-grade` | Grade | A light global grade: contrast around mid-grey, saturation, warmth, and lift. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-grade/SKILL.md` |
| `e-grid-collage` | Grid collage | Tiles many clips in one grid with per-tile labels and a title. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-grid-collage/SKILL.md` |
| `e-head-stack` | Head stack | Little name tiles drop onto the subject's head and pile up, swaying with the head, then tumble off. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-head-stack/SKILL.md` |
| `e-impact-frame` | Impact Frame | A comic-book impact frame: two-tone ink (the paper and ink colours), speed lines, one big word, and a strobe flip. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-impact-frame/SKILL.md` |
| `e-key-rain` | Key rain | Keycaps fall with gravity, spin, and bounce, about half behind the subject and half in front. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-key-rain/SKILL.md` |
| `e-label` | Label | A small pill chip that names the shot, with an optional index, then fades out. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-label/SKILL.md` |
| `e-layer-explode` | Layer explode | The flat frame tips into 3D and comes apart into glass-like layers (room, person, graphics, sound), then snaps back. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-layer-explode/SKILL.md` |
| `e-letter-dive` | Letter dive | The picture becomes a sheet of paper with a word cut out of it; the camera slides along the word and dives through one letter back into the live clip. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-letter-dive/SKILL.md` |
| `e-limelight` | Limelight | Dims and desaturates the background, pools light on the subject, and adds a coloured rim glow, an overhead beam, and sparkles. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-limelight/SKILL.md` |
| `e-live-cursor` | Live cursor | A design-tool cursor drags a selection box around the subject, with live size numbers. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-live-cursor/SKILL.md` |
| `e-locked-on` | Locked on | Tracks the subject, recentres and zooms, and draws corner brackets, a crosshair, and a label. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-locked-on/SKILL.md` |
| `e-match-cut` | Magazine (match cut) | Magazine pages cut under one word that stays in the same place, then the clip returns with the word held. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-match-cut/SKILL.md` |
| `e-moody-grade` | Moody grade | Desaturates, crushes the shadows, tints them, and adds an oval vignette, grain, and an optional subject colour pop. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-moody-grade/SKILL.md` |
| `e-orbit` | Orbit | Clip cards orbit the subject on a tilted ellipse, depth-sorted so the far half passes behind and the near half in front. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-orbit/SKILL.md` |
| `e-orbit-ring` | Orbit ring | The letters of a phrase circle the subject's head: in front on the near side, behind on the far side. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-orbit-ring/SKILL.md` |
| `e-page-scroll` | Page scroll | A tall page screenshot scrolls and zooms inside a browser-window card on a paper background, with an optional accent highlight that wipes in. | `python3`, `ffmpeg`, `ffprobe` | `r-reel-remake` | `effects/e-page-scroll/SKILL.md` |
| `e-paper-cut` | Paper cut | Paper-sticker cutout: a torn white edge, an optional second colour border, a drop shadow, and a procedural paper background. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-paper-cut/SKILL.md` |
| `e-paper-tear` | Paper tear | The picture is a sheet of paper that tears down the middle; the halves swing apart and fall away to show the live clip. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-paper-tear/SKILL.md` |
| `e-phone-fan` | Phone fan | Generic phones fan out from behind the subject, each screen playing a clip. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-phone-fan/SKILL.md` |
| `e-post-wall` | Post wall | A wall of small tiles fills up behind the subject while a counter runs, like a heat map of posts. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-post-wall/SKILL.md` |
| `e-predict-keys` | Predict keys | A phone keyboard slides up and types a phrase, with word suggestions that change as it types. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-predict-keys/SKILL.md` |
| `e-press-front` | Press Front | The frame becomes a newspaper front page and the live video is its halftone photo. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-press-front/SKILL.md` |
| `e-profile-wall` | Profile wall | A grid of playing tiles with the live centre tile highlighted, plus a big count-up number. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-profile-wall/SKILL.md` |
| `e-progress-list` | Progress list | A white side panel lists every step of a run; each step ticks as the next begins, a 03/08 badge counts up, the list scrolls, and a small pill names the current step. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-progress-list/SKILL.md` |
| `e-pullback` | Pullback | The full-frame clip shrinks into a generic phone with a neutral short-video feed, and can swipe to a next post. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-pullback/SKILL.md` |
| `e-rabbit-hole` | Rabbit hole | A recursive rotating frame tunnel with alternating borders, with the subject kept in front. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-rabbit-hole/SKILL.md` |
| `e-rack-focus` | Rack focus | A lens focus pull: the room goes soft while the subject stays sharp. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-rack-focus/SKILL.md` |
| `e-receipt-scroll` | Receipt scroll | A procedural paper receipt with torn zig-zag edges, mono type, and a barcode scrolls through the frame. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-receipt-scroll/SKILL.md` |
| `e-redact` | Redact | Hides rectangles with blur, pixelation, or a flat fill. Rects are frame fractions \[x, y, w, h\]. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-redact/SKILL.md` |
| `e-scribble-outline` | Scribble outline | A hand-drawn contour that boils around the subject, draws on, and can use a second sketch line plus glow. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-scribble-outline/SKILL.md` |
| `e-selected-card` | Selected card | A clip inside a square card with an accent border and eight selection handles, on paper, with an optional slide-up entrance. Audio is kept. | `python3`, `ffmpeg`, `ffprobe` | `r-reel-remake` | `effects/e-selected-card/SKILL.md` |
| `e-shadow-puppet` | Shadow puppet | A flat silhouette on a solid colour, with a rim light, a cast shadow, and a wipe-in from the original. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-shadow-puppet/SKILL.md` |
| `e-sketch-words` | Sketch Words | The room turns into a sheet of paper and one big word is drawn by hand behind the subject, outlined and then shaded in pencil. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-sketch-words/SKILL.md` |
| `e-stamp` | Stamp | A rubber-stamp slam: bordered text hits with grunge ink and an impact shake. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-reel-remake-plan` | `effects/e-stamp/SKILL.md` |
| `e-studio-split` | Studio split | Split screen: a generic editing-app window on a light page fills the top (the clip plays in its preview pane, a sound list with waveforms, a timeline with a playhead, a cursor that clicks one row); the speaker stays on the bottom. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | `r-checklist-explainer` | `effects/e-studio-split/SKILL.md` |
| `e-tier-list` | Tier list | A generic tier board under the clip; a snapshot card flies into one tier. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-tier-list/SKILL.md` |
| `e-toggles` | Toggles | A phone-style settings card slides up under the chin and its switches flip on one by one. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-toggles/SKILL.md` |
| `e-vertigo` | Vertigo | Dolly-zoom feel: the background zooms around a locked subject, with a radial streak and a vignette. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-vertigo/SKILL.md` |
| `e-voice-note` | Voice note | A voice-message bubble slides in and plays: the waveform fills as the playhead moves. Uses the shared `effects/fx` package. | `python3`, `ffmpeg`, `ffprobe` | none | `effects/e-voice-note/SKILL.md` |
