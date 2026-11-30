# e-backdrop-words

Giant words behind the subject, with a punch-in, a short settle, and a timed word list.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `backdrop_words`, in [`../fx/effects/backdrop_words.py`](../fx/effects/backdrop_words.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for one or more huge words that the person stands in front of.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect backdrop_words \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"words": [{"text": "FOCUS", "at": 0.1}, {"text": "REPEAT", "at": 1.2, "color": "secondary"}], "y": 0.45}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect backdrop_words \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/backdrop_words.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"words": [{"text": "FOCUS", "at": 0.1}, {"text": "REPEAT", "at": 1.2, "color": "secondary"}], "y": 0.45}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('backdrop_words', "in.mp4", "out.mp4", palette="neutral-mono", params={'words': [{'text': 'FOCUS', 'at': 0.1}, {'text': 'REPEAT', 'at': 1.2, 'color': 'secondary'}], 'y': 0.45})
```

## Preset: punch (one word, no movement after it lands)

One giant word slams in behind the subject and then holds still. `bg_dim` (off by default) darkens the room, not the subject, as it lands. Set `drift` to 0 so the word does not creep after landing. Nothing circles or orbits.

```bash
python -m fx apply --effect backdrop_words --in "$CLIP" --out "$OUT" --size 1080x1920 \
  --matte "$MATTE" \
  --params '{"text": "GROWTH", "punch_from": 2.4, "punch": 0.45, "drift": 0, "bg_dim": 0.2, "y": 0.26, "max_h": 0.2, "shake": 10}'
```

`--matte` is optional (see Matte below). Without it, `fx` segments the clip itself.

## Preset: neon (glowing words behind the subject)

`glow` (off by default) adds a soft halo of one colour around the letters, also behind the subject, so the word reads like a lit sign. Pair a light fill with a warmer glow and keep `drift` at 0. Use `\n` for two stacked lines.

```bash
python -m fx apply --effect backdrop_words --in "$CLIP" --out "$OUT" --size 1080x1920 \
  --matte "$MATTE" \
  --params '{"text": "LIGHTS\\nON", "color": "paper", "glow": "glow", "glow_size": 36, "drift": 0, "bg_dim": 0.25, "y": 0.2, "max_h": 0.3, "width": 0.8}'
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role (`accent`, `outline`, each word's `color`, and the optional neon `glow`). Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. The punch preset uses these same roles; `bg_dim` only darkens the room.

## Defaults

```json
{
  "words": null,
  "text": "BACKDROP",
  "font": "antonio",
  "color": "accent",
  "outline": "outline",
  "outline_px": 0,
  "y": 0.36,
  "width": 0.96,
  "max_h": 0.42,
  "punch": 0.3,
  "punch_from": 1.8,
  "drift": 0.06,
  "angle": 0.0,
  "shadow": 0.45,
  "opacity": 1.0,
  "shake": 6,
  "bg_dim": 0.0,
  "glow": null,
  "glow_size": 36,
  "glow_strength": 0.9
}
```

## Checks

- The words pass behind the subject.
- Timed words change across the clip.
- With `glow`, the halo stays behind the subject too.
- The output duration matches the source.
