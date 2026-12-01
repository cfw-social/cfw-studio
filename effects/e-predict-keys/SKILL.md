# e-predict-keys

A phone keyboard slides up and types a phrase, with word suggestions that change as it types.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `predict_keys`, in [`../fx/effects/predict_keys.py`](../fx/effects/predict_keys.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when a short phrase should look typed on a phone. The word chips change as each letter lands. The last word can finish from a chip.

## Why a new effect

`key_rain` drops keycaps, and `command_window` types into a full-frame app window. This is a phone keyboard over the lower part of the clip, with a suggestion row that changes as the word is typed. A keyboard with suggestions is not a setting of either.

## Subject matte

Not needed. The keyboard is drawn over the frame.

## What it does

A generic phone keyboard slides up from the bottom, types `text` one key at a time and slides away.
It has an input row (typed text with a caret and a round send button), a strip of three word chips, three letter
rows and a bottom row. Each key shows a pressed state and a magnified balloon. A capital first presses shift.
The chips show completions of the word being typed. suggestions maps a prefix to three words; otherwise they come
from words (a default list) plus the words of text. With complete_last (default), about half way through the last
word the middle chip is tapped and the rest of the word appears at once in the accent colour.
text: the phrase. type_from / type_to: when typing starts and ends (fractions of the effect). slide_in / slide_out:
slide lengths (fractions). height: keyboard height as a fraction of the frame height (never more than 48%, never less than 24 px).
accent: colour of the send button, the tapped chip and the completed word.
width: keyboard width as a fraction of the frame width (default 1.0; use 0.7 to sit beside a side panel).
align: "left", "center" or "right" place of a keyboard narrower than the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings above. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect predict_keys \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"text": "Predict keys"}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect predict_keys \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/predict_keys.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"text": "Predict keys"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('predict_keys', "in.mp4", "out.mp4", palette="neutral-mono", params={"text": "Predict keys"})
```

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "text": "Predict keys",
  "words": null,
  "suggestions": null,
  "complete_last": true,
  "accent": "accent",
  "type_from": 0.18,
  "type_to": 0.75,
  "slide_in": 0.15,
  "slide_out": 0.12,
  "height": 0.38,
  "width": 1.0,
  "align": "center"
}
```

## Checks

- The overlay is a generic drawing with no app or system marks.
- The whole story plays inside the effect window, and it fades or slides away at the end.
- The output duration matches the source.
