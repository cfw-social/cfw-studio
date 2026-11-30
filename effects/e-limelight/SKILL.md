# e-limelight

Dims and desaturates the background, pools light on the subject, and adds a coloured rim glow, an overhead beam, and sparkles.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `limelight`, in [`../fx/effects/limelight.py`](../fx/effects/limelight.py). Run commands from `effects/` so `python -m fx` imports that package. The old name `spotlight` still runs this effect: `--effect spotlight` and `apply_effect("spotlight", ...)` are a deprecated alias. The reel recipes `r-reels-spotlight` and `r-reels-spotlight-heygen` are a different thing and keep their names.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when the subject should be the brightest thing in the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect limelight \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect limelight \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/limelight.mp4 \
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
fx.apply_effect('limelight', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Preset: dark room with a glowing word

The room goes dark and soft, the subject stays lit, and one glowing word fades in behind the subject. `bg_blur` and `word` are off by default, so the plain limelight is unchanged. Turn the beam and sparkles off for this look.

```bash
python -m fx apply --effect limelight --in "$CLIP" --out "$OUT" --size 1080x1920 \
  --matte "$MATTE" \
  --params '{"beam": false, "sparkles": 0, "dim": 0.25, "desat": 0.5, "bg_blur": 2, "glow_strength": 0.45, "word": "bright", "word_y": 0.24}'
```

`word_font` takes a font name from `fx.text.FONTS` or any `.ttf` file name or path. `word_color` and `word_glow` take a palette role or `#hex`. `--matte` is optional (see Matte below).

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role (`glow`, `text`, `paper`, and `word_color` / `word_glow`). Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "dim": 0.3,
  "desat": 0.55,
  "radius": 1.15,
  "glow": "glow",
  "glow_strength": 0.85,
  "glow_size": 34,
  "beam": true,
  "beam_strength": 0.35,
  "sparkles": 40,
  "sparkle_color": "text",
  "sparkle_size": 30,
  "ramp": 0.35,
  "lift": 1.06,
  "seed": 7,
  "bg_blur": 0.0,
  "word": null,
  "word_font": "fraunces",
  "word_color": "paper",
  "word_glow": "glow",
  "word_glow_size": 40,
  "word_y": 0.26,
  "word_width": 0.86,
  "word_max_h": 0.2,
  "word_at": 0.35,
  "word_fade": 0.45
}
```

## Checks

- The background is dimmer than the subject.
- A coloured rim reads around the silhouette.
- The output duration matches the source.
