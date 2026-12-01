# e-rack-focus

A lens focus pull: the room goes soft while the subject stays sharp.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `rack_focus`, in [`../fx/effects/rack_focus.py`](../fx/effects/rack_focus.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to pull the viewer's eye to the person, or to a new subject, without adding any graphic.

## Why a new effect

`e-camera-motion` and `vertigo` move or zoom the picture. `limelight` can soften the room (`bg_blur` eases in and then holds), but only together with its dimming and light pool. This is the focus change alone: the blur ramps like a lens pull, can sit on the subject instead of the room or pulse and return, and does not bleed colour across the subject's edge. Making that a `limelight` option would mean switching the rest of `limelight` off.

## Subject matte

Needed. The blur goes on the room or on the subject by the matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect rack_focus \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect rack_focus \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/rack_focus.mp4 \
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
fx.apply_effect('rack_focus', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

This effect draws no palette colour. It only moves, copies or blurs the clip's own pixels, so a palette does not change it.

## Defaults

```json
{
  "mode": "to_subject",
  "amount": 0.022,
  "breathe": 1.02,
  "bloom": 0.6,
  "ramp": 0.6,
  "feather": 1.5
}
```

`mode` is `to_subject` (the room blurs and stays soft), `to_room` (the subject goes soft) or `pulse` (soft at the middle, sharp again at the end). `amount` is the biggest blur size as a share of the short side. `breathe` is a tiny zoom that goes with the blur. `bloom` turns bright lamps into soft discs. The room is blurred without the subject's colours, so there is no halo around the person.

## Checks

- The background gets soft and lamps turn into soft discs.
- The subject stays sharp with no halo.
- In pulse mode the picture is sharp again at the end.
- The output duration matches the source.
