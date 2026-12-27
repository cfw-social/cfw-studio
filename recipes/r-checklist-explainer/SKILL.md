---
name: r-checklist-explainer
description: "A talking-avatar 9:16 reel whose picture is ten effects in a fixed order, from a ticking progress list to a follow button. The avatar and voice come from HeyGen through b-heygen. The palette defaults to navy-amber and a brand palette overrides it through the shared fx conversion. A recipe template: a bot reads it and builds its own recipe from it."
when-to-use: Use when a brand wants a vertical explainer spoken by its own avatar, with a checklist that ticks and the named effects in order. Do not use it for a picture-in-picture reel or for the spotlight reel recipes.
kind: pipeline
produces:
  dish: Checklist explainer reel
  format: 9:16 vertical video, 1080x1920, 30 fps
  duration: 20-60 s
inputs: [script, avatar_id, voice_id, end_card, cta, checklist, word, comment, app, matte]
blocks: [b-heygen, b-audio, b-reel-premium, b-hyperframes, b-qa-gate]
---

# r-checklist-explainer

A template. Read `README.md` for what it needs and what was not run. This file is how the steps fit. Each file in `steps/` is the only place its commands are written. `steps/_shared.md` comes first.

## What it makes

One 1080×1920 reel. A generated avatar speaks the script. The picture is ten beats, in this order, each a slice of that same take:

1. `e-progress-list`
2. `e-glass-widgets`
3. `e-comment-sheet`
4. `e-app-card`
5. `e-studio-split`
6. `e-clone-wall` (needs a person matte)
7. `e-limelight` (the renamed spotlight effect) with a word and `bg_blur`
8. `e-editor-timeline`
9. `e-backdrop-words` with the neon `glow` role
10. `e-follow-button` on the end card

The avatar's voice is the one bed. Captions sit on top. The palette is navy-amber unless the brief carries a brand palette.

## Where things live

```text
RECIPE_DIR=<this folder>                 # recipes/r-checklist-explainer
BLOCKS_DIR="$RECIPE_DIR/../../blocks"
EFFECTS_DIR="$RECIPE_DIR/../../effects"
```

## The steps

| # | Step | File | Blocks |
|---|---|---|---|
| 0 | Generate the avatar | `steps/00-generate-avatar.md` | `b-heygen` |
| 1 | Prepare footage | `steps/01-prepare-footage.md` | |
| 2 | Transcribe | `steps/02-transcribe.md` | `b-audio` |
| 3 | Plan the beats | `steps/03-plan-beats.md` | |
| 4 | Apply the effects | `steps/04-apply-effects.md` | |
| 5 | Captions | `steps/05-captions.md` | `b-reel-premium`, `b-hyperframes` |
| 6 | Final checks | `steps/06-final-checks.md` | `b-qa-gate` |

```text
script + avatar id + voice id
        │
        v
  0 HeyGen avatar video
        │
        v
  1 voice wav + duration ──► 2 words ──► 3 beat list ──► 4 fx recipe ──► 5 captions ──► 6 gate
```

## Rules

- Step 0 is the only paid call. The key is the brand's, for that one command, never written to a file.
- Apply the Facts rule in `steps/_shared.md` to every line written here. Every caption, card and script line holds no number, name, result, story or promise that is not in the footage, the brief, the brand's confirmed notes or a source page the brief names.
- Never invent an avatar id, a voice id, a handle, or a line of copy.
- The effect order is fixed in `scripts/beats.py`. A brand recipe may change copy and colours. It does not reorder these ten.
- `limelight` is the effect name. `spotlight` still runs that effect as a deprecated alias. This template calls `limelight`. The recipes `r-reels-spotlight` and `r-reels-spotlight-heygen` are a different product and keep their names.
- Colours go through `scripts/palette_resolve.py`, which loads `effects/fx/palette.py`. They are not typed into a shell command.

## What a brand recipe supplies

A brand's `my-` recipe is the place for facts. This template leaves them blank.

| Parameter | Where it comes from | If it is absent |
|---|---|---|
| Narration | `inputs/script/` | The avatar step asks and stops |
| Avatar id | `inputs/avatar_id/`, else `avatarId` in `brief.json.brand.renderProfile.heygen` (or `brand.heygen`) | The avatar step asks and stops |
| Voice id | `inputs/voice_id/`, else `voiceId` in the same place | The avatar step asks and stops |
| Palette | `brief.json.brand.palette` as `{bg, fg, accent}` or `{primary, secondary, accent}` | Navy-amber |
| End-card text | `inputs/end_card/` | The follow button keeps its own default label |
| Call to action | `inputs/cta/` | No done-label is set. A CTA of 24 characters or fewer becomes the button's done label |
| Checklist lines | `inputs/checklist/`, one item per line | Generic "Point one" … "Point four" |
| Limelight word | `inputs/word/` | The first long word of the narration |
| Comment | `inputs/comment/` | The effect default |
| App card names | `inputs/app/`, the owner on the first line and the project name on the second | The effect defaults |
| Person matte | `inputs/matte/` | `fx` segments the avatar, which needs the model weights |

`glass_widgets` and `progress_list` take `ui_scale` from `work/options.json` when the brand sets it. The default is 1.0. Their colours stay palette roles.

## How a my- recipe uses this template

There is no mechanism that links a `my-` recipe to this folder. CFW does not import, inherit, or subscribe to an `r-` template. A merge here does not publish a recipe and does not change what runs for any brand.

What exists is a read-and-copy loop, described in `docs/DESIGN.md` and `README.md`:

1. The brand's bot reads this template.
2. It builds its own recipe files, with the parameters above filled from that brand's order and Brand DNA.
3. It uploads those files and saves a draft with the render-connection tools `upload_recipe_files` and `save_recipe_draft`. The saved name starts with `my-`.
4. It tries the draft. When the person likes a version, it calls `lock_in_recipe`.

The other tools are `list_my_recipes`, `check_recipe_save` and `remove_recipe`. Every new brand key with full access can use them. CFW stores a "came from" line only if the bot reports one, and it does not check that report against this repository. A post tag that names the template is planned, not built. There is no sync from this repo into CFW.

## Checks

A finished run is `saves/final_video.mp4`, 1080×1920, 20 to 60 seconds, voice present, `saves/scorecard.json` with no failed mechanical check, and the ten beats in the order above.
