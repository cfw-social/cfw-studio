# e-orbit-ring

The letters of a phrase circle the subject's head: in front on the near side, behind on the far side.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `orbit_ring`, in [`../fx/effects/orbit_ring.py`](../fx/effects/orbit_ring.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for a short phrase or a word that should wrap around the person, such as a topic, a name or a promise.

## Why a new effect

`orbit` flies clip cards round the body. This sets the letters of a phrase round the head, in front on the near side and behind on the far side. Only the depth-sort idea is shared, so it is not a preset of `orbit`.

## Subject matte

Needed. The ring is centred on the head, and letters on the far side pass behind the subject (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect orbit_ring \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect orbit_ring \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/orbit_ring.mp4 \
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
fx.apply_effect('orbit_ring', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "text": "ORBIT RING",
  "color": "text",
  "shade": "outline",
  "font": "serif",
  "radius_x": 1.25,
  "radius_y": 0.2,
  "tilt": -8.0,
  "y_offset": 0.62,
  "size": 0.34,
  "speed": 0.45,
  "min_scale": 0.62,
  "intro": 0.25,
  "outro": 0.2
}
```

## What each setting does

- `text`: The phrase. A space leaves a gap in the ring.
- `color`: Letter colour: a palette role, a #rrggbb colour or an RGB list.
- `shade`: Colour of the soft shadow under the letters.
- `font`: Font (default serif, a light serif). A kind: sans, sans-bold, sans-black, serif, serif-bold, serif-italic, mono, mono-bold, hand or condensed. It can also be a font name from the `fx` font list (nunito, nunito-bold, fraunces, antonio, caveat) when that font is installed, or the path of a font file. A kind uses the Google font when it is installed and an operating-system font otherwise, so the letter shapes differ a little per OS. An unknown name falls back to sans-bold.
- `radius_x`: Half width of the ring, in head widths. 1.25 reads as a ring around the neck and head.
- `radius_y`: Half height of the ellipse, in head heights.
- `tilt`: Tilt of the ring, in degrees.
- `y_offset`: How far below the head centre the ring sits, in head heights. 0.6 is about the neck.
- `size`: Letter height, in head heights.
- `speed`: Turns per second.
- `min_scale`: Size of the farthest letters compared with the nearest.
- `intro`: Share of the effect for the letters to fade in one by one.
- `outro`: Share of the effect for the letters to fade out.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- Letters on the near side pass in front of the subject.
- Letters on the far side pass behind the subject.
- Each letter turns narrow as it goes round the side.
- The phrase reads forwards across the near side.
- The output duration matches the source.
