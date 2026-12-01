# e-layer-explode

The flat frame tips into 3D and comes apart into glass-like layers (room, person, graphics, sound), then snaps back.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `layer_explode`, in [`../fx/effects/layer_explode.py`](../fx/effects/layer_explode.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to show that a clip is built from layers, or as a short 3D beat between two talking moments.

## Why a new effect

`pullback` shrinks the clip into a phone. This tips the frame into 3D and pulls the room, the person, the graphics and the sound apart into labelled sheets. No existing effect separates layers.

## Subject matte

Needed. The room and the person are pulled apart into their own sheets (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect layer_explode \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect layer_explode \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/layer_explode.mp4 \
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
fx.apply_effect('layer_explode', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "scale": 0.62,
  "yaw": -32.0,
  "pitch": 8.0,
  "gap": 0.3,
  "plates": null,
  "sound": true,
  "labels": true,
  "outline": "text",
  "plate_color": "text",
  "wave_colors": [
    "text",
    "hot"
  ],
  "bg_dark": 0.45,
  "tip_end": 0.25,
  "spread": [
    0.2,
    0.5
  ],
  "collapse": 0.78,
  "seed": 5,
  "room_label": "ROOM",
  "you_label": "YOU",
  "sound_label": "SOUND"
}
```

`plates` is a list of graphic layers. Each is `{"label": "TYPE", "text": "layer\nexplode", "pos": [0.08, 0.07], "size": 0.15}`. `pos` is the top-left of the text and `size` is the font size as a fraction of the width. Pass `[]` for none. The room layer is the empty background, made from the current frame on its first frame. `room_label`, `you_label` and `sound_label` set the label words; labels keep a minimum gap, so when two sheets are close the later label moves right.

Every effect also accepts `mix_in` and `mix_out` (seconds) for a short crossfade at the start and end of the window.

## Checks

- The frame tips and shrinks, then the sheets spread apart in depth.
- Each sheet has a thin light outline and a small label above the stack.
- The last frame is the plain frame again.
- The output duration matches the source.
