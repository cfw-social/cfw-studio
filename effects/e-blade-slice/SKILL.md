# e-blade-slice

One thin light line cuts the frame; the two halves slide apart along the cut and keep playing, then close again.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `blade_slice`, in [`../fx/effects/blade_slice.py`](../fx/effects/blade_slice.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for a sharp transition moment or to cut between two ideas on the same shot.

## Why a new effect

No existing effect splits the frame. This cuts the live picture along a line, slides the two halves apart while both keep playing, and closes them again.

## Subject matte

Used only to place the cut. By default the line passes through the subject's neck, which is found from the matte (see Matte below). Set `through` to place the cut yourself; then no matte is read.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect blade_slice \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect blade_slice \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/blade_slice.mp4 \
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
fx.apply_effect('blade_slice', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "through": null,
  "angle": -20.0,
  "offset": 0.045,
  "gap": "bg",
  "line": "text",
  "gap_dark": 0.35,
  "spread": 0.003,
  "draw": 0.15,
  "split": 0.45,
  "back_at": 0.75,
  "glow": 0.5
}
```

`through` is where the cut passes, as `[x, y]` fractions of the frame (default: the subject's neck, about 0.85 head heights below the head centre; the frame centre when there is no subject). `angle` is in degrees. `offset` is how far each half slides, as a share of the width. `gap` is the colour that shows where the halves leave a gap. The line draws in first, the halves split, and from `back_at` they slide back and the line fades.

## Checks

- A thin line draws across the frame, then the halves slide in opposite directions along it.
- Both halves keep playing.
- At the end the frame is whole again.
- The output duration matches the source.
