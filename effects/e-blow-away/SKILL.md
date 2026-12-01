# e-blow-away

The person turns to dust that blows away on the wind and leaves the empty room.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `blow_away`, in [`../fx/effects/blow_away.py`](../fx/effects/blow_away.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use as the last beat of a clip. The person is gone at the end, so nothing should follow that needs them.

## Why a new effect

No existing effect removes the subject. This turns the person into dust that blows away and leaves the empty room, using a clean plate it builds or one you supply.

## Subject matte

Needed. The subject is turned to dust and the room is filled in behind them (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect blow_away \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect blow_away \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/blow_away.mp4 \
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
fx.apply_effect('blow_away', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

This effect draws no palette colour. It only moves, copies or blurs the clip's own pixels, so a palette does not change it.

## Defaults

```json
{
  "plate": null,
  "direction": 20.0,
  "particles": 9000,
  "life": null,
  "speed": 0.55,
  "start": 0.05,
  "end": 0.75,
  "boost": 1.25,
  "seed": 3
}
```

`plate` is a picture of the empty room. Without it the effect paints the person out of the current frame on its first frame (so a grade from an earlier effect is kept), which looks soft when the person fills much of the picture. A real photo of the empty room looks better; give its path in `plate` (it is cover-cropped to the frame). With an empty matte the frame is returned unchanged. `direction` is the wind angle in degrees (0 is right, 90 is up).

Every effect also accepts `mix_in` and `mix_out` (seconds) for a short crossfade at the start and end of the window.

## Checks

- A grainy front crosses the body and dust streams off in the wind direction.
- The dust takes the colours of the person and fades out.
- The last frames are the empty room.
- The output duration matches the source.
