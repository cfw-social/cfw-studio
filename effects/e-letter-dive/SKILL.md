# e-letter-dive

The picture becomes a sheet of paper with a word cut out of it; the camera slides along the word and dives through one letter back into the live clip.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `letter_dive`, in [`../fx/effects/letter_dive.py`](../fx/effects/letter_dive.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use as a transition into the next beat: the clip is hidden behind a big word, then the camera dives through a letter to reveal it.

## Why a new effect

`backdrop_words` puts words behind the subject, and `rabbit_hole` zooms through nested frames. Here the word is a window onto the clip and the camera dives through one letter. A letter-shaped window is not a setting of either.

## Subject matte

Not needed. The effect works on the whole frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect letter_dive \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect letter_dive \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/letter_dive.mp4 \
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
fx.apply_effect('letter_dive', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "text": "dive.",
  "font": "serif-bold",
  "dive_letter": null,
  "sheet": "paper",
  "fit": 0.9,
  "pull": 0.45,
  "dive_at": 0.6,
  "start_zoom": null,
  "shadow": 0.55,
  "line_gap": 0.95
}
```

`text` is the word (use `\n` for more lines); empty or blank text returns the frame unchanged. `font` is a kind such as `serif-bold` or `sans-black`, a name from the font list, or the path of a font file. `line_gap` is the line spacing multiplier. `dive_letter` is the number of the letter to dive through. Omit it for the middle letter. `sheet` is the paper colour: a palette role, `#rrggbb` or an RGB list.

Every effect also accepts `mix_in` and `mix_out` (seconds) for a short crossfade at the start and end of the window.

## Checks

- The sheet shows the word, with the live clip only inside the letters.
- The camera pulls back to the whole word, holds, then dives into one letter.
- The last frame is the plain live clip.
- The output duration matches the source.
