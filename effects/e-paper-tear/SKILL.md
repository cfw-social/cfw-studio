# e-paper-tear

The picture is a sheet of paper that tears down the middle; the halves swing apart and fall away to show the live clip.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `paper_tear`, in [`../fx/effects/paper_tear.py`](../fx/effects/paper_tear.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to cut from a printed or graphic look to the live clip. It works on its own (a paper sheet) or after another effect that changed the frame.

## Why a new effect

`paper_cut` is a sticker look on the subject. This is a transition: a sheet tears down the middle, the halves fall away and the clip is underneath. It works on any frame and reads no matte.

## Subject matte

Not needed. The effect works on the whole frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect paper_tear \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect paper_tear \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/paper_tear.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('paper_tear', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "sheet": "auto",
  "reveal": "src",
  "x": 0.5,
  "lean": 6.0,
  "roughness": null,
  "edge_w": null,
  "open_end": 0.3,
  "fall_from": 0.28,
  "spin": 16.0,
  "shadow": 0.5,
  "seed": 7,
  "mix_in": 0.12
}
```

`sheet` is what gets torn. `auto` uses the current frame when an earlier effect changed it and a paper sheet otherwise. In `auto` the choice is made again on every frame until the tear starts to open, then it is locked; when you chain this after a page effect, set `"sheet": "frame"` and let the page effect cover the tear's whole window. `frame` always uses the current frame, `paper` always uses a paper sheet with a faint print of the frame, and a path loads your own image (cover-cropped to the frame; an unreadable file raises an error). `reveal` is `src` (the untouched clip) or a colour.

Every effect also accepts `mix_in` and `mix_out` (seconds) for a short crossfade at the start and end of the window.

## Checks

- A ragged tear opens from the top and the two halves swing apart.
- The torn edges have a pale fibre rim and the halves cast soft shadows.
- The last frame is the untouched live clip.
- The output duration matches the source.
