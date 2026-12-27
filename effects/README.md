# Effects

Visual treatments an agent can snap into a recipe. An **effect is a block of `kind: effect`**. It has the same shape as any other building block — declared inputs and outputs, instructions, and supporting scripts — and a recipe references it by id and variation.

This folder is both the catalog and the engine:

- Each `e-*` directory is one catalog entry (`effect.yaml`, `SKILL.md`, `PREVIEW.md`) an agent can open on its own.
- The shared Python package `fx` implements all of them. `python -m fx` and `pytest` run from this directory.

An effect here is a **template**: it teaches. It does not run for a brand by itself. A brand's own bot reads an effect, builds it into that brand's own recipe, saves that recipe as a draft in CFW Social, and tries it. See [the design](../docs/DESIGN.md). The CFW-side tools that save those recipes are live, and every new brand key with full access can use them. A folder here is checked-in source an agent can run locally.

Start a brand-new effect that is not part of `fx` from [`_template/`](_template/). To add a look to this engine, register it in `fx/effects/`, export it from `fx/effects/__init__.py`, add an `e-*` folder, and add a row to the table below.

## License

Everything in this repository, including this `effects/` library, is under the MIT License. [`LICENSE`](LICENSE) here is the same text as the root [`LICENSE`](../LICENSE). Copyright (c) 2026 CFW Social. `pyproject.toml` records it as `license = "MIT"`.

Dependencies below are installed from PyPI or downloaded separately. They keep their own licenses.

## Checked-in effects

Twenty-five subject-aware effects (including `clone_wall`), eleven UI overlays (`glass_widgets`, `checklist`, `editor_timeline`, `match_cut`, `toggles`, `command_window`, `progress_list`, `app_card`, `comment_sheet`, `studio_split`, `follow_button`), plus `grid_collage` and the utilities `label`, `redact`, and `grade`. `fx_name` in `effect.yaml` is the name `python -m fx apply --effect` expects. Samples are 360×640 renders of the procedural mannequin. Twenty more came in one pack: `clone_row`, `day_dial`, `orbit_ring`, `post_wall`, `sketch_words`, `impact_frame`, `banknote`, `press_front`, `live_cursor`, `predict_keys`, `comment_drop`, `voice_note`, `head_stack`, `code_body`, `rack_focus`, `blade_slice`, `letter_dive`, `layer_explode`, `paper_tear`, `blow_away`. Of those, `comment_drop`, `letter_dive`, `paper_tear` and `predict_keys` never read the person matte and work on any frame. That makes 60 `fx` effects. There are also three standalone effects, listed below: `e-camera-motion`, and the two newest, `e-page-scroll` and `e-selected-card`. That is 63 `e-*` folders in all.

| Effect | `fx` name | Layer | What it does | Sample |
| --- | --- | --- | --- | --- |
| [e-vertigo](e-vertigo/) | `vertigo` | background | Dolly-zoom: the background zooms around a locked subject, with a radial streak and a vignette. | [vertigo.mp4](examples/samples/vertigo.mp4) |
| [e-paper-cut](e-paper-cut/) | `paper_cut` | background + cutout | Torn-edge paper sticker, drop shadow, procedural paper background. | [paper_cut.mp4](examples/samples/paper_cut.mp4) |
| [e-limelight](e-limelight/) | `limelight` | background + foreground | Dimmed background, light pool, rim glow, beam, and sparkles. `spotlight` is a deprecated alias. | [limelight.mp4](examples/samples/limelight.mp4) |
| [e-backdrop-words](e-backdrop-words/) | `backdrop_words` | behind subject | Giant timed words behind the subject, with a punch-in; optional neon `glow`. | [backdrop_words.mp4](examples/samples/backdrop_words.mp4) |
| [e-scribble-outline](e-scribble-outline/) | `scribble_outline` | foreground | Boiling hand-drawn contour around the subject. | [scribble_outline.mp4](examples/samples/scribble_outline.mp4) |
| [e-countdown-behind](e-countdown-behind/) | `countdown_behind` | behind subject | Flip-clock or plain digits counting behind the subject. | [countdown_behind.mp4](examples/samples/countdown_behind.mp4) |
| [e-glass-card](e-glass-card/) | `glass_card` | foreground or behind | Frosted note card that slides in and out. | [glass_card.mp4](examples/samples/glass_card.mp4) |
| [e-orbit](e-orbit/) | `orbit` | behind + foreground | Clip cards on a tilted orbit, behind and in front of the subject. | [orbit.mp4](examples/samples/orbit.mp4) |
| [e-locked-on](e-locked-on/) | `locked_on` | foreground | Track, recentre, zoom, brackets, and a reticle. | [locked_on.mp4](examples/samples/locked_on.mp4) |
| [e-digital-zoom](e-digital-zoom/) | `digital_zoom` | full frame | Stepped camcorder zoom, pixelation, scanlines, generic REC UI. | [digital_zoom.mp4](examples/samples/digital_zoom.mp4) |
| [e-rabbit-hole](e-rabbit-hole/) | `rabbit_hole` | background | Recursive rotating frame tunnel; subject stays in front. | [rabbit_hole.mp4](examples/samples/rabbit_hole.mp4) |
| [e-chat-window](e-chat-window/) | `chat_window` | full frame | Clip inside a generic chat window with timed bubbles. | [chat_window.mp4](examples/samples/chat_window.mp4) |
| [e-shadow-puppet](e-shadow-puppet/) | `shadow_puppet` | full frame | Flat silhouette, rim light, and cast shadow. | [shadow_puppet.mp4](examples/samples/shadow_puppet.mp4) |
| [e-key-rain](e-key-rain/) | `key_rain` | behind + foreground | Falling keycaps, half behind the subject and half in front. | [key_rain.mp4](examples/samples/key_rain.mp4) |
| [e-receipt-scroll](e-receipt-scroll/) | `receipt_scroll` | behind or foreground | Procedural paper receipt scrolling through the frame. | [receipt_scroll.mp4](examples/samples/receipt_scroll.mp4) |
| [e-stamp](e-stamp/) | `stamp` | foreground | Rubber-stamp slam with grunge ink and impact shake. | [stamp.mp4](examples/samples/stamp.mp4) |
| [e-giant-captions](e-giant-captions/) | `giant_captions` | behind or foreground | Screen-filling stacked words, one per line. | [giant_captions.mp4](examples/samples/giant_captions.mp4) |
| [e-dot-mosaic](e-dot-mosaic/) | `dot_mosaic` | background | Halftone dots on the background or the whole frame. | [dot_mosaic.mp4](examples/samples/dot_mosaic.mp4) |
| [e-tier-list](e-tier-list/) | `tier_list` | full frame | Generic tier board; a snapshot card flies into a row. | [tier_list.mp4](examples/samples/tier_list.mp4) |
| [e-profile-wall](e-profile-wall/) | `profile_wall` | full frame | Grid of playing tiles plus a count-up number. | [profile_wall.mp4](examples/samples/profile_wall.mp4) |
| [e-colour-collage](e-colour-collage/) | `colour_collage` | background + behind | Solid poster; rotated word blocks slide in behind the cutout. | [colour_collage.mp4](examples/samples/colour_collage.mp4) |
| [e-phone-fan](e-phone-fan/) | `phone_fan` | behind subject | Generic phones fan out behind the subject. | [phone_fan.mp4](examples/samples/phone_fan.mp4) |
| [e-moody-grade](e-moody-grade/) | `moody_grade` | full frame | Desaturate, crush, shadow tint, oval vignette, and grain. | [moody_grade.mp4](examples/samples/moody_grade.mp4) |
| [e-pullback](e-pullback/) | `pullback` | full frame | Full frame shrinks into a generic phone feed. | [pullback.mp4](examples/samples/pullback.mp4) |
| [e-clone-row](e-clone-row/) | `clone_row` | behind subject | Copies of the subject line up behind them in a row that shrinks toward both sides. | [clone_row.mp4](examples/samples/clone_row.mp4) |
| [e-day-dial](e-day-dial/) | `day_dial` | background + behind subject | A clock wipe turns the room into a printed clock face on paper, with the head as the hub. | [day_dial.mp4](examples/samples/day_dial.mp4) |
| [e-orbit-ring](e-orbit-ring/) | `orbit_ring` | behind + foreground | The letters of a phrase circle the head, in front on the near side and behind on the far side. | [orbit_ring.mp4](examples/samples/orbit_ring.mp4) |
| [e-post-wall](e-post-wall/) | `post_wall` | behind subject | A wall of tiles fills up behind the subject while a counter runs. | [post_wall.mp4](examples/samples/post_wall.mp4) |
| [e-sketch-words](e-sketch-words/) | `sketch_words` | full frame | The room becomes ruled paper and one big word is drawn by hand behind the subject, with an outline, red pencil hatching, and an underline. | [sketch_words.mp4](examples/samples/sketch_words.mp4) |
| [e-impact-frame](e-impact-frame/) | `impact_frame` | full frame | A comic-book impact frame with a two-tone ink subject, speed lines, one big word, a strobe flip, and a punch-in. | [impact_frame.mp4](examples/samples/impact_frame.mp4) |
| [e-banknote](e-banknote/) | `banknote` | full frame | The frame becomes an engraved banknote, with the live video as the portrait in the oval and a big number that counts up. | [banknote.mp4](examples/samples/banknote.mp4) |
| [e-press-front](e-press-front/) | `press_front` | full frame | The frame becomes a newspaper front page, with the live video as its halftone photo. | [press_front.mp4](examples/samples/press_front.mp4) |
| [e-live-cursor](e-live-cursor/) | `live_cursor` | foreground | A design-tool cursor drags a selection box around the subject, with live size numbers. | [live_cursor.mp4](examples/samples/live_cursor.mp4) |
| [e-predict-keys](e-predict-keys/) | `predict_keys` | foreground | A phone keyboard slides up and types a phrase, with word suggestions that change as it types. | [predict_keys.mp4](examples/samples/predict_keys.mp4) |
| [e-comment-drop](e-comment-drop/) | `comment_drop` | foreground | A big word drops into a comment box, gets posted, and replies arrive with hearts. | [comment_drop.mp4](examples/samples/comment_drop.mp4) |
| [e-voice-note](e-voice-note/) | `voice_note` | foreground | A voice-message bubble slides in and plays: the waveform fills as the playhead moves. | [voice_note.mp4](examples/samples/voice_note.mp4) |
| [e-head-stack](e-head-stack/) | `head_stack` | foreground | Little name tiles drop onto the subject's head and pile up, swaying with the head, then tumble off. | [head_stack.mp4](examples/samples/head_stack.mp4) |
| [e-code-body](e-code-body/) | `code_body` | full frame | The subject is rebuilt out of lines of code on a dark room. | [code_body.mp4](examples/samples/code_body.mp4) |
| [e-rack-focus](e-rack-focus/) | `rack_focus` | full frame | A lens focus pull: the room goes soft while the subject stays sharp. | [rack_focus.mp4](examples/samples/rack_focus.mp4) |
| [e-blade-slice](e-blade-slice/) | `blade_slice` | full frame | One thin light line cuts the frame, and the two halves slide apart along the cut and close again. | [blade_slice.mp4](examples/samples/blade_slice.mp4) |
| [e-letter-dive](e-letter-dive/) | `letter_dive` | full frame | The picture becomes a paper sheet with a word cut out, and the camera dives through one letter back into the live clip. | [letter_dive.mp4](examples/samples/letter_dive.mp4) |
| [e-layer-explode](e-layer-explode/) | `layer_explode` | full frame | The flat frame tips into 3D and comes apart into glass-like layers, then snaps back. | [layer_explode.mp4](examples/samples/layer_explode.mp4) |
| [e-paper-tear](e-paper-tear/) | `paper_tear` | full frame | The picture is a paper sheet that tears down the middle, and the halves fall away to show the live clip. | [paper_tear.mp4](examples/samples/paper_tear.mp4) |
| [e-blow-away](e-blow-away/) | `blow_away` | full frame | The person turns to dust that blows away and leaves the empty room. | [blow_away.mp4](examples/samples/blow_away.mp4) |
| [e-grid-collage](e-grid-collage/) | `grid_collage` | full frame | Every clip in a labelled grid. | [_grid.mp4](examples/samples/_grid.mp4) |
| [e-label](e-label/) | `label` | foreground | Pill chip that names the shot. | [label.mp4](examples/samples/label.mp4) |
| [e-redact](e-redact/) | `redact` | full frame | Blur, pixelate, or fill rectangular regions. | [redact.mp4](examples/samples/redact.mp4) |
| [e-grade](e-grade/) | `grade` | full frame | Light global contrast, saturation, warmth, and lift. | [grade.mp4](examples/samples/grade.mp4) |
| [e-glass-widgets](e-glass-widgets/) | `glass_widgets` | foreground or behind | Several frosted widgets (label, stat, progress, dots) pop in around the subject and bob; never circle. | [glass_widgets.mp4](examples/samples/glass_widgets.mp4) |
| [e-checklist](e-checklist/) | `checklist` | foreground | To-do panel whose items tick one by one, with a counter. | [checklist.mp4](examples/samples/checklist.mp4) |
| [e-editor-timeline](e-editor-timeline/) | `editor_timeline` | foreground | Generic mini editor with tracks and a glowing playhead sweep. | [editor_timeline.mp4](examples/samples/editor_timeline.mp4) |
| [e-match-cut](e-match-cut/) | `match_cut` | full frame | Magazine pages swap; one boxed word stays in the same place. | [match_cut.mp4](examples/samples/match_cut.mp4) |
| [e-toggles](e-toggles/) | `toggles` | foreground | Generic settings card under the chin; switches flip on one by one. | [toggles.mp4](examples/samples/toggles.mp4) |
| [e-command-window](e-command-window/) | `command_window` | full frame | Generic app window: a slash command types out, enter, hard cut to the clip. | [command_window.mp4](examples/samples/command_window.mp4) |
| [e-progress-list](e-progress-list/) | `progress_list` | foreground | Side list of every step: current row bold, earlier rows tick, badge counts up, plus a step pill. | [progress_list.mp4](examples/samples/progress_list.mp4) |
| [e-clone-wall](e-clone-wall/) | `clone_wall` | background | Wall of small playing tiles behind the cut-out subject, dimmed with a vignette; optional glowing word. | [clone_wall.mp4](examples/samples/clone_wall.mp4) |
| [e-app-card](e-app-card/) | `app_card` | foreground | Generic dark app-screen card drops in, then pushes in while a marker sweeps one phrase. | [app_card.mp4](examples/samples/app_card.mp4) |
| [e-comment-sheet](e-comment-sheet/) | `comment_sheet` | foreground | Dark comments sheet with drawn reactions; a reply types out and posts. | [comment_sheet.mp4](examples/samples/comment_sheet.mp4) |
| [e-studio-split](e-studio-split/) | `studio_split` | full frame | Generic editing-app window on the top half (clip in the preview, sound list, cursor click); speaker on the bottom. | [studio_split.mp4](examples/samples/studio_split.mp4) |
| [e-follow-button](e-follow-button/) | `follow_button` | foreground | Pill button pops in, tap ripple, label flips Follow to Following. | [follow_button.mp4](examples/samples/follow_button.mp4) |

`orbit`, `phone_fan`, `profile_wall`, and `grid_collage` take `clips` (paths or `{"src", "in", "dur"}`). With no clips they use delayed copies of the current clip. Chat, phone, feed, camera, and tier-board chrome are generic drawings.

### Standalone effects

These do not use the `fx` package. Each has its own script, declared in its `effect.yaml` with `engine: standalone`, and its own sample.

| Effect | Layer | What it does | Sample |
| --- | --- | --- | --- |
| [e-camera-motion](e-camera-motion/) | full frame | One-command camera moves with ffmpeg: push in, pull out, pans, slow drift, tilt, orbit, sway, or a floating card. | [camera_motion.mp4](examples/samples/camera_motion.mp4) |
| [e-page-scroll](e-page-scroll/) | full frame | A tall page screenshot scrolls and zooms in a browser-window card on paper, with an optional highlight that wipes in. | [page_scroll.mp4](examples/samples/page_scroll.mp4) |
| [e-selected-card](e-selected-card/) | full frame | A clip in a square card with an accent border, optional handles (off by default), optional slide-up entrance, audio kept. | [selected_card.mp4](examples/samples/selected_card.mp4) |

Some of the newer effects are made to be chained. `press_front` and `paper_tear` share the same segment: `press_front` builds the newspaper page, and `paper_tear` runs in the last part of the page's window (set its `start`, and give both the same `end`), so the page is complete when the tear opens and tears away to the live clip. When the page effect fades in, set `"sheet": "frame"` on `paper_tear`; with the default `"auto"` it would pick the sheet before the page has fully arrived.

The compositing order inside `fx` is:

```text
background  ->  behind-subject graphics  ->  subject (segmentation matte)  ->  foreground graphics
```

## Layout

```text
effects/
  README.md            this catalog
  LICENSE              MIT License text
  pyproject.toml       package fx-effects, import name fx
  requirements.txt
  fx/                  package: core, seg, compose, anim, text, palette, vio, audio, recipe, effects/ (shared scene helpers are in effects/_scene.py)
  presets/             palette JSON
  examples/            recipe, API sample, make_synthetic_clip.py, make_samples.py
    assets/synthetic_mannequin.mp4
    samples/*.mp4      one render per effect, plus samples/_grid.mp4
  scripts/download_models.sh
  tests/               pytest (no models required)
  docs/preview/        two blurred stills
  models/              download location only (.gitkeep; binaries are gitignored)
  e-*/                 one Studio effect entry per fx effect
  _template/           scaffold for a future effect
```

## Run and test

Needs Python 3.10 to 3.14 and `ffmpeg` / `ffprobe` on `PATH`. Python 3.15 does not work yet: `onnxruntime` has no build for it, so the install fails. From this directory:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"    # or: pip install -r requirements.txt && pip install pytest
pytest
python -m fx list
```

From the repository root, with the same dependencies installed, `pytest` uses the root `pytest.ini` (`pythonpath = effects`). Either way the suite is `tests/test_smoke.py` (every effect on a synthetic frame, plus one short chroma-key recipe), `tests/test_catalog.py` (every effect has an `e-*` entry, and private media links are absent), `tests/test_scene_helpers.py` (the shared helpers), and `tests/test_pack_g1.py` to `tests/test_pack_g5.py` (the 20 newer effects).

Do not commit `.venv/`, `cache/`, or files downloaded into `models/`.

Apply one effect to your own clip (frames outside `--start` / `--end` pass through, audio is kept):

```bash
python -m fx apply --effect limelight --in clip.mp4 --out out.mp4 --start 1.0 --end 4.0 \
    --params '{"sparkles": 40, "dim": 0.25}' --palette neutral-mono --size 1080x1920
```

The committed subject is procedural. Segment it with chroma (no model files):

```bash
python -m fx apply --effect limelight \
    --in examples/assets/synthetic_mannequin.mp4 --out /tmp/limelight.mp4 \
    --palette neutral-mono --size 360x640 --backend chroma \
    --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}'
```

A precomputed subject matte skips segmentation. Use it when a model drops part of the subject (a microphone, a held object). The matte is a video with the same timing and framing as the clip, white = subject:

```bash
python -m fx apply --effect backdrop_words --in clip.mp4 --matte clip_matte.mp4 --out out.mp4 --size 1080x1920 \
    --params '{"text": "FOCUS", "drift": 0, "bg_dim": 0.2}'
```

In a recipe, set `"matte": "clip_matte.mp4"` on the segment.

Each `e-*/SKILL.md` has the same shape for that effect. Rebuild every sample with `python examples/make_samples.py`. Chain effects with `python -m fx recipe examples/recipe_example.json`. Check a matte with `python -m fx masks --in clip.mp4 --out mask_check.mp4`.

Optional segmentation weights (Apache-2.0, not committed):

```bash
./scripts/download_models.sh
```

Fonts named in effects (`nunito`, `nunito-bold`, `fraunces`, `antonio`, `caveat`) are Google Fonts (SIL OFL) looked up in `FX_FONT_DIR`, `./fonts`, or the system font folders. Any `.ttf` path also works. The fonts are not bundled. The newer effects name a kind of font instead (`sans`, `serif`, `serif-italic`, `mono`, `hand`, `condensed` and so on) and choose it through `_scene.pick_font`: the Google font when it is installed, otherwise a font that ships with the operating system. So with the Google fonts missing, the letter shapes differ a little from one OS to the next. A `font` param of those effects also takes a font name from the list above or the path of a font file.

File paths inside effect params (images, `clips`, `plate`, `sheet` and the like) are opened exactly as written, so a relative path is relative to the working directory you run from, not to the recipe file. Only a recipe's own `src`, `mask_src`, `out`, `palette`, `save_segments` and the audio paths (`audio.music`, `audio.voice`, each `audio.sfx[].path` and `audio.sfx_each_segment.path`) are relative to the recipe file (to the working directory when the recipe is passed as a dict). Use absolute paths when you run from another folder.

## Recipe format

`python -m fx recipe` reads JSON. Paths are relative to the recipe file. Effect times are relative to the segment. Effects run in list order.

```jsonc
{
  "out": "reel.mp4", "size": [1080, 1920], "fps": 30,
  "palette": "neutral-mono",
  "seg": {"backend": "ensemble", "temporal_sigma": 1.2},
  "segments": [
    {"src": "clip.mp4",
     "in": 2.0, "dur": 4.0, "speed": 1.0,
     "center": [0.5, 0.6], "zoom": [1.2, 1.3],
     "redact_src": [[0, 0, 1, 0.2]],
     "mask_src": "clip_unblurred.mp4",
     "effects": [
       {"name": "backdrop_words", "start": 0.0, "end": null,
        "params": {"words": [{"text": "BALANCE", "at": 0.1}, {"text": "PATIENCE", "at": 2.0, "color": "secondary"}]}},
       {"name": "label", "params": {"text": "BACKDROP WORDS", "index": 4}}
     ]}
  ],
  "audio": {"music": "bed.mp3", "music_gain_db": -3, "voice": null,
            "sfx": [{"path": "hit.mp3", "at": 4.0, "gain_db": -8}]}
}
```

A worked file with placeholder paths is [`examples/recipe_example.json`](examples/recipe_example.json). [`examples/python_api.py`](examples/python_api.py) shows the per-frame API. [`examples/apply_examples.sh`](examples/apply_examples.sh) is a one-effect-per-command sketch.

```python
import fx
fx.apply_effect("paper_cut", "in.mp4", "out.mp4", start=0, end=3, params={"layers": 2}, palette="neutral-mono")
fx.run_recipe("recipe.json")
```

Register a new effect with `@fx.register("name", defaults={...})` on `fn(ctx, params) -> float32 frame`. `ctx` has `frame, src, mask, t, dur, u, i, fps, palette, state, W, H`. Helpers live in `fx.compose`, `fx.anim`, and `fx.text`.

## Palettes

Presets in `presets/` are JSON: `swatches` (name to hex) and `roles` (role to swatch, another role, or hex). Effects ask for a role. A colour parameter also accepts a swatch name or a `#hex` override for that one parameter.

A swatch named like a role (for example `ink`, `muted`, `line` or `bg`) fills that role, so your own colour is used instead of the navy-amber one. It does not when the same palette sets that role itself: an entry in `roles`, a brand key such as `bg` or `accent`, or a top-level role key with a hex value. Two things to know. A top-level `text` or `ink` is read as the brand's foreground colour, not as that role. And a light `bg` with no `fg` sets `text` and `ink` to navy, even over a swatch of that name; add `fg`, or name them in `roles`, to choose them yourself.

Precedence, highest first:

1. **Palette passed in the call.** `--palette`, `apply_effect(..., palette=)`, or the recipe's `palette` field. A preset name, a path, or JSON.
2. **Brand palette.** When that value is `{bg, fg, accent}` or `{primary, secondary, accent}` (also `background`, `text`, `highlight`), those keys map onto roles: background and panel, text, and accent / punch / glow / highlight. `secondary` maps to the secondary role. A brand's `primary` is its colour. It fills accent only when `accent` is absent. It does not become the text colour. Explicit `roles` in the same object win over a brand key of the same name.
3. **navy-amber default.** Any role still missing comes from `presets/navy-amber.json`. That preset is `DEFAULT_PRESET`. Passing nothing uses it for every role.

`neutral-mono` is the other built-in preset. Both presets define the same roles: `bg, outline, text, paper, ink, panel, field, accent, punch, glow, highlight, secondary, note, hot, split, muted, line, chrome, ok, track1, track2, track3, track4`. Flat caption palettes (`{"primary": "#..", "punch": "#..", "outline": "#.."}`) still map `primary` to text, because that primary is the caption fill. Set `FX_PALETTE` to change the default preset name.

## Segmentation

- `mediapipe` — selfie multiclass model. Fast on CPU, finds small or distant people.
- `u2net` — U²-Net human segmentation (ONNX). Cleaner edges on medium and close subjects.
- `ensemble` (default) — average of both, re-ramped.
- `chroma` — colour key, no model. The synthetic mannequin uses `chroma_subject: "key"`, `chroma_hue` around 290, and `chroma_tol` around 22.

Analysis is at 540 px wide, then small-island removal, hole closing, a PNG mask cache (`cache/masks`, or `FX_MASK_CACHE`), a temporal gaussian, and a guided-filter refine at output size. People under about 5% of frame height, fast motion blur, clothing that matches the floor, and held objects are the weak spots. Use `python -m fx masks`, a tighter `zoom`, or another backend when a matte looks wrong.

## Preview stills

These two blurred stills are the only overview images in the tree. They are still images. Per-effect motion previews are the synthetic samples linked above.

![Blurred still of an effects test reel](docs/preview/fx_test_reel.jpg)

Blurred still from a 28-second effects pass: vertigo, paper cut, limelight, backdrop words, scribble outline, countdown behind, and glass card.

![Blurred still of a narrated reel with effects applied](docs/preview/stone_grinder_fx_reel.jpg)

Blurred still from a 28-second narrated reel (`docs/preview/stone_grinder_fx_reel.jpg`): digital zoom, limelight, backdrop words, glass card, and moody grade. Wall and banner text in the source was softened before this still was saved.

## Dependency licenses

| Component | License |
| --- | --- |
| numpy | BSD-3-Clause |
| Pillow | MIT-CMU (HPND) |
| OpenCV (+ contrib) | Apache-2.0 |
| MediaPipe and the selfie multiclass model | Apache-2.0 |
| ONNX Runtime | MIT |
| U²-Net human-seg weights (rembg release) | Apache-2.0 |
| Google Fonts used by name (Nunito, Fraunces, Antonio, Caveat) | SIL OFL 1.1 — not bundled |
| ffmpeg (external binary, not bundled) | LGPL/GPL depending on the build |

## Untracked local files

Model binaries, mask caches, virtualenvs, credentials, and real footage stay out of git. The committed media are `examples/assets/synthetic_mannequin.mp4`, `examples/samples/*.mp4`, and the two JPEGs in `docs/preview/`.
