# e-sketch-words

The room turns into a sheet of paper and one big word is drawn by hand behind the subject, outlined and then shaded in pencil.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `sketch_words`, in [`../fx/effects/sketch_words.py`](../fx/effects/sketch_words.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when one word should be drawn on screen like a quick sketch, for a key idea or a title beat.

## Why a new effect

`backdrop_words` shows solid words and `scribble_outline` draws round the person. This draws one word by hand on paper: the outline first, then pencil hatching. The drawing order and the paper are the effect, so it is not a text style of `backdrop_words`.

## Subject matte

Needed. The paper replaces the room and the word is drawn behind the subject (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect sketch_words \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect sketch_words \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/sketch_words.mp4 \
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
fx.apply_effect('sketch_words', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "text": "words",
  "kicker": "sketch",
  "x": 0.5,
  "y": 0.16,
  "width": 0.85,
  "max_h": 0.3,
  "stretch": 1.25,
  "boil": 3,
  "ink": "hot",
  "pencil": "outline",
  "accent": "accent",
  "paper": "paper",
  "hatch_angle": 55.0,
  "hatch_gap": 1.0,
  "wobble": 1.0,
  "line": 1.0,
  "outline_span": [
    0.0,
    0.35
  ],
  "hatch_span": [
    0.25,
    0.7
  ],
  "underline_span": [
    0.6,
    0.8
  ],
  "fade_in": 0.08,
  "fade_out": 0.08,
  "shadow": 0.35,
  "seed": 0
}
```

`x` is the word's centre as a fraction of the width. The hatching is two rough pencil passes at slightly different angles. 

## What each setting does

- `text`: The big word that is drawn. Empty text leaves the frame unchanged.
- `kicker`: Small handwritten note above and left of the word. An empty string draws none.
- `x`, `y`: Centre of the word, as fractions of the width and height. The word stays inside the frame.
- `width`, `max_h`: Widest and tallest the word may be, as fractions of the frame.
- `stretch`: Makes the letters taller. 1 is normal.
- `boil`: Frames between wobble changes. Small is a shimmer, large is steady.
- `ink`, `pencil`, `accent`, `paper`: Colours of the hatching, the outlines and guide lines, the underline, and the sheet.
- `hatch_angle`, `hatch_gap`: Angle of the first hatch pass (the second runs 17 degrees off it) and the spacing multiplier.
- `wobble`, `line`: How shaky the lines are and how heavy.
- `outline_span`, `hatch_span`, `underline_span`: Start and end of each drawing step, as fractions of the effect.
- `fade_in`, `fade_out`: Share of the effect used to cut to the paper and back. The fade-out ends exactly on the last frame.
- `shadow`: Strength of the soft shadow the subject casts on the paper.
- `seed`: Changes the paper and the hand.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- The room becomes paper and the person stays in colour in front.
- The word is outlined, then hatched, then underlined, all left to right.
- The lines shimmer a little every few frames.
- The output duration matches the source.
