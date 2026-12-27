# r-checklist-explainer

A recipe **template** for a vertical talking-avatar reel built around a ticking checklist. The speaker is a generated avatar. The picture is ten effects in a fixed order, ending on a follow button. A bot reads it, builds its own recipe, and saves that recipe in the brand's recipe library. This folder teaches. It does not run for a brand.

The avatar, voice and caption steps follow the shape of `r-reels-spotlight-heygen` and `r-reels-pip-heygen`: HeyGen makes the take, `b-audio` times the words, `b-reel-premium` draws the captions. The picture is the effects library, not those recipes' cards.

## 1. What it makes

One 1080×1920 H.264/AAC MP4, 20 to 60 seconds. The avatar's voice is the bed. The beats are:

| Order | Effect | fx name | Note |
|---|---|---|---|
| 1 | `e-progress-list` | `progress_list` | Ticking list |
| 2 | `e-glass-widgets` | `glass_widgets` | `ui_scale` defaults to 1.0; colours are palette roles |
| 3 | `e-comment-sheet` | `comment_sheet` | |
| 4 | `e-app-card` | `app_card` | |
| 5 | `e-studio-split` | `studio_split` | |
| 6 | `e-clone-wall` | `clone_wall` | Needs a person matte |
| 7 | `e-limelight` | `limelight` | A word and `bg_blur`. This is the renamed spotlight effect |
| 8 | `e-editor-timeline` | `editor_timeline` | |
| 9 | `e-backdrop-words` | `backdrop_words` | Neon `glow` role, off only if a brand removes it |
| 10 | `e-follow-button` | `follow_button` | End card |

## 2. What you need

HeyGen, with the brand's own key, avatar id and voice id, of a person who agreed. Step 0 is the only paid call. It has not been run against a real account.

| Tool | What for |
|---|---|
| ffmpeg and ffprobe | Probe, voice extract |
| Python 3.10 or newer | The recipe scripts and `fx` |
| whisper.cpp | `b-audio`, model file named by the person |
| Node 22 or newer, with npm | `b-hyperframes`, for the caption layer |
| The effects packages | `effects/requirements.txt`, for `python -m fx` |

The palette defaults to navy-amber (`effects/presets/navy-amber.json`). A brand overrides it with `brief.json.brand.palette`. `scripts/palette_resolve.py` calls the shared converter in `effects/fx/palette.py`. Missing roles stay navy-amber.

## 3. Blocks it uses

| Block | Why | Path |
|---|---|---|
| `b-heygen` | Avatar video from the script, avatar id and voice id | `../../blocks/b-heygen/` |
| `b-audio` | Word timings | `../../blocks/b-audio/` |
| `b-reel-premium` | Kinetic captions and the grade | `../../blocks/b-reel-premium/` |
| `b-hyperframes` | Renders the caption layer | `../../blocks/b-hyperframes/` |
| `b-qa-gate` | Final measured checks | `../../blocks/b-qa-gate/` |

Effects are not blocks. The apply step runs `python -m fx recipe` with `PYTHONPATH` set to `../../effects`.

## 4. The steps

0. **Avatar.** `b-heygen`. Background colour is the resolved palette background.
1. **Prepare.** Duration and a voice wav. The voice is not trimmed.
2. **Transcribe.** `b-audio`.
3. **Plan.** Ten beats, fixed order. Copy is read from input files.
4. **Effects.** One fx recipe. Optional person matte. Otherwise ensemble segmentation.
5. **Captions.** `b-reel-premium` and `b-hyperframes`. Accent and ink come from the resolved palette.
6. **Gate.** `b-qa-gate` on `acceptance.json`.

## 5. What a brand recipe overrides

Supply these on the brand's `my-` recipe. Do not bake them into a copy of this template as if they were universal.

- Narration script.
- Avatar id and voice id.
- Palette, if navy-amber is not the brand's colours. Shapes: `{bg, fg, accent}` or `{primary, secondary, accent}`.
- End-card text (`inputs/end_card`).
- Call to action (`inputs/cta`).
- Checklist lines (one item per line, about 24 characters or fewer), the limelight word, the comment, and the app-card owner and project name (one line each), when the effect defaults are not what the brand wants.
- A person matte, when the segmentation weights are not installed. `e-clone-wall` needs one either way: a file, or the matte `fx` builds.

The HeyGen key is not a recipe file. It is handed to step 0 for that one command.

## 6. How a my- recipe relates to this template

There is no mechanism that makes a `my-` recipe reference or inherit an `r-` template. The bot reads this folder, writes its own files, and saves them with `upload_recipe_files` and `save_recipe_draft`. The name starts with `my-`. Lock-in is `lock_in_recipe`. CFW does not check the saved files against this repository. A tag that records which template a post came from is planned, not built. See `SKILL.md` and `docs/DESIGN.md`.

## 7. Network

Only step 0 talks to the network: HeyGen (`api.heygen.com`) and the provider's file host, through `../../blocks/b-heygen/scripts/render.py`. Caption install may fetch the pinned renderer and GSAP the way `b-hyperframes` already declares. Nothing else in this recipe opens a connection.

## 8. What was run

The tests in `test/test_recipe.py` were run offline on macOS: beat order, palette default and override, parameter wiring, typed text inputs, `manifest.json` against the step pages, and the absence of brand colours and ids. The commands of step 4 were run once on macOS on a two-second made-up clip with a made-up matte. The HeyGen render, a full `fx` reel, and `b-qa-gate` on a finished file were not run.

## 9. Limits

- 20 to 60 seconds, one avatar, one voice bed.
- The ten effects stay in the order in `scripts/beats.py`.
- No handle is invented. No end-card line is invented.
- Not proven on a paid HeyGen account, and not proven as a full render on this machine.
- `order-brand-v2` under `needs.features` in `manifest.json` is how CFW hands the brand to the recipe, as `brief.json.brand`.
- `manifest.json` names `macos` under `needs.os`, because that is the only system the tests ran on. No run on Windows or Linux is recorded.
