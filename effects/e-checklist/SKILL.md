# e-checklist

A to-do list panel slides in and ticks its items one by one while a counter counts up.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `checklist`, in [`../fx/effects/checklist.py`](../fx/effects/checklist.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for steps, a process, or "what I did" beats, so each item lands as the voice says it. Set `ticks` to word times from a transcript.

## Why a new effect

No catalog effect draws a list that changes state over time. `receipt_scroll` scrolls a static receipt and `tier_list` sorts one card into a board. Neither ticks items or counts, and adding ticks to them would change what they are.

## Subject matte

Not needed. The panel is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect checklist \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"title": "Today", "items": ["Plan", "Record", "Post"], "ticks": [0.4, 1.0, 1.6]}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect checklist \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/checklist.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"title": "Today", "items": ["Plan", "Record", "Post"], "ticks": [0.4, 1.0, 1.6]}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('checklist', "in.mp4", "out.mp4", palette="neutral-mono", params={'title': 'Today', 'items': ['Plan', 'Record', 'Post'], 'ticks': [0.4, 1.0, 1.6]})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "title": "Editing your clip",
  "counter": "{done} of {n} done",
  "items": [
    "Trimmed the start",
    "Added captions",
    "Warmed the skin tone",
    "Leveled the audio",
    "Saved the vertical cut"
  ],
  "ticks": null,
  "first": 0.45,
  "pos": [
    0.07,
    0.5
  ],
  "width": 0.86,
  "row_h": 0.085,
  "radius": 34,
  "panel": "panel",
  "panel_alpha": 0.72,
  "blur": 20,
  "text_color": "text",
  "check": "ok",
  "font": "nunito",
  "slide": 0.45,
  "reframe": null
}
```

## Checks

- Every item ticks once, in order, inside the clip.
- The counter matches the number of ticked items.
- Text stays inside the panel at the target size.
- The output duration matches the source.
