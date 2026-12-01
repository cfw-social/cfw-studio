# e-banknote

The whole frame becomes an engraved banknote and the live video is the portrait in its oval window.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `banknote`, in [`../fx/effects/banknote.py`](../fx/effects/banknote.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when a number is the point: views, followers, a price, a count.

## Why a new effect

`dot_mosaic` puts a dot screen over the frame. This lays out a whole note: borders, a number that counts, and the live face as an engraved portrait in an oval. A page layout is not a setting of a dot screen.

## Subject matte

Needed. The portrait in the oval is cropped round the head, which is found from the matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect banknote \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect banknote \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/banknote.mp4 \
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
fx.apply_effect('banknote', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "serial": "A 00000000 Z",
  "count_to": 100000,
  "count_suffix": ".",
  "title": "ONE BIG NUMBER",
  "footer": "THIS NOTE IS NOT MONEY",
  "count_end": 0.72,
  "ink": "outline",
  "paper": "paper",
  "engrave_lines": 84,
  "engrave_angle": 14.0,
  "contrast": 1.5,
  "zoom": 1.75,
  "shift": 0.3,
  "fade_in": 0.06,
  "fade_out": 0.06,
  "seed": 0
}
```

## What each setting does

- `serial`: Text in the small box at the top.
- `count_to`, `count_suffix`: The number the plate counts up to, and the text after it.
- `count_end`: Fraction of the effect when the count ends.
- `title`, `footer`: The line under the plate and the text in the small bottom box.
- `ink`, `paper`: The one printing colour and the sheet colour.
- `engrave_lines`: Engraving lines across the oval height. 0 draws no portrait lines.
- `engrave_angle`: Direction of the engraving lines, in degrees.
- `contrast`: Portrait contrast.
- `zoom`, `shift`: Crop height as a multiple of the head height, and how far the crop moves down.
- `fade_in`, `fade_out`: Share of the effect for the cut to the note and back. The fade-out ends exactly on the last frame.
- `seed`: Changes the paper grain.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- The note uses one ink colour on paper.
- The portrait is made of fine lines and moves with the video.
- The number counts up and then holds.
- The output duration matches the source.
