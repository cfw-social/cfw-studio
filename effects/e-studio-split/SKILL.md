# e-studio-split

Split screen: a generic editing-app window on a light page fills the top (the clip plays in its preview pane, a sound list with waveforms, a timeline with a playhead, a cursor that clicks one row); the speaker stays on the bottom.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `studio_split`, in [`../fx/effects/studio_split.py`](../fx/effects/studio_split.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for "here is how it is made" or "behind the edit" beats where the app and the speaker should both be seen.

## Why a new effect

`editor_timeline` is a small panel over the lower frame with tracks only. `command_window` is a full-frame window that cuts away. This look keeps the speaker in the bottom half while a full app window, with the clip itself in the preview, a list and a cursor click, fills the top half. That is a new layout, not a preset.

## Subject matte

Not needed.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect studio_split \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"tabs": ["Clips", "Sound", "Captions"], "click_at": 1.2}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect studio_split \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/studio_split.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"tabs": ["Clips", "Sound", "Captions"], "click_at": 1.2}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('studio_split', "in.mp4", "out.mp4", palette="neutral-mono", params={'tabs': ['Clips', 'Sound', 'Captions'], 'click_at': 1.2})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "ui_scale": 1.0,
  "title": "Studio",
  "tabs": [
    "Effects",
    "Sound",
    "Captions"
  ],
  "active": 1,
  "rows": null,
  "pick": 1,
  "click_at": 1.0,
  "split": 0.5,
  "focus": [
    0.5,
    0.42
  ],
  "paper": "paper",
  "window": "bg",
  "panel": "field",
  "text_color": "text",
  "muted": "muted",
  "accent": "accent",
  "track_colors": [
    "track1",
    "track2",
    "track3"
  ],
  "slide": 0.4,
  "font": "nunito-bold",
  "radius": 22
}
```

`ui_scale` (default 1.0) scales the text and the inner sizes of the drawing. On a phone-first reel, 1.3 to 1.5 reads better; widen the panel (`width`) to match.

## Checks

- The face is fully inside the bottom half (adjust `focus`).
- The cursor clicks once, at `click_at`.
- No real app name, logo or layout is used.
- The output duration matches the source.
