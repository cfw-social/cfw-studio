# e-glass-widgets

Several small frosted-glass widgets (label, big stat, progress bar, dot row) pop in around the subject and bob gently.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `glass_widgets`, in [`../fx/effects/glass_widgets.py`](../fx/effects/glass_widgets.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when a talking head needs a few at-a-glance facts around them at once: a name tag, a number, a progress bar, a row of steps. For one title and body, use e-glass-card instead.

## Why a new effect

`glass_card` draws one note card with a title and body that slides in from an edge. This look is a set of independent widgets with their own kinds (stat, progress, dots), timings and a gentle vertical bob, so it is not a preset of `glass_card`. It reuses the same frosted-glass idea through the shared `fx/effects/_ui.py` helper and leaves `glass_card` unchanged.

## Subject matte

Not needed for the default `layer: front`. With `layer: behind` the subject passes in front of the widgets, which needs a good matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect glass_widgets \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"widgets": [{"kind": "stat", "pos": [0.665, 0.07], "w": 0.3, "h": 0.22, "title": "Take", "value": "01", "sub": "one clip"}, {"kind": "progress", "pos": [0.035, 0.5], "w": 0.31, "h": 0.19, "title": "Render", "at": 0.3}]}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect glass_widgets \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/glass_widgets.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"widgets": [{"kind": "stat", "pos": [0.665, 0.07], "w": 0.3, "h": 0.22, "title": "Take", "value": "01", "sub": "one clip"}, {"kind": "progress", "pos": [0.035, 0.5], "w": 0.31, "h": 0.19, "title": "Render", "at": 0.3}]}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('glass_widgets', "in.mp4", "out.mp4", palette="neutral-mono", params={'widgets': [{'kind': 'stat', 'pos': [0.665, 0.07], 'w': 0.3, 'h': 0.22, 'title': 'Take', 'value': '01', 'sub': 'one clip'}, {'kind': 'progress', 'pos': [0.035, 0.5], 'w': 0.31, 'h': 0.19, 'title': 'Render', 'at': 0.3}]})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "widgets": null,
  "blur": 22,
  "tint": "paper",
  "tint_alpha": 0.16,
  "rim_alpha": 0.45,
  "shadow": 0.25,
  "radius": 30,
  "text_color": "text",
  "accent": "accent",
  "track": "paper",
  "font": "nunito",
  "pop": 0.45,
  "bob": 6,
  "fade_out": 0.25,
  "layer": "front",
  "ui_scale": 1.0
}
```

`ui_scale` (default 1.0) scales the text and padding inside each widget; the widget boxes keep their `w` / `h`. On a phone-first reel, 1.4 to 1.6 with larger boxes reads better. Tint, text, accent, track, and the glass rim stay palette roles at every scale.

## Checks

- Each widget has a blurred fill, a bright rim and readable text.
- Widgets only bob up and down; nothing circles the subject.
- The progress bar reaches 100% and the dots fill by the end.
- The output duration matches the source.
