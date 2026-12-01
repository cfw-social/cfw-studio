# e-head-stack

Little name tiles drop onto the subject's head and pile up, swaying with the head, then tumble off.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `head_stack`, in [`../fx/effects/head_stack.py`](../fx/effects/head_stack.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to show a list of names or ideas piling up on the person, one tile at a time.

## Why a new effect

`key_rain` drops keycaps down the frame, and `label` names a shot. Here tiles land on the tracked head, pile up, sway with it and fall off. The pile follows the head, which neither existing effect does.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect head_stack \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect head_stack \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/head_stack.mp4 \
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
fx.apply_effect('head_stack', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Defaults

```json
{
  "labels": [
    "One",
    "Two",
    "Three",
    "Four",
    "Five"
  ],
  "every": null,
  "fall": 0.12,
  "max_tilt": 7.0,
  "second_pile": 2,
  "second_at": null,
  "second_labels": null,
  "exit": 0.22,
  "seed": 3,
  "tile": "paper",
  "ink": "outline",
  "ghosts": 3,
  "follow": 26.0
}
```

`labels` are the tile texts. The tile width (about 0.9 of the head width) is fixed on the first frame and only changes if the head width changes by more than 25%. A tile with two words shows the first in bold and the second smaller. `every` is the gap between drops; by default all tiles land by 60% of the effect. `second_pile` extra tiles land in a small pile beside the subject (0 turns it off). `max_tilt` is the biggest random tilt in degrees. The tiles leave in the last `exit` share of the effect. If the head is very close to the top of the frame the tiles overlap more so the pile stays in view.

## Checks

- Tiles fall one by one, with a short streak, and land on the head.
- The pile follows the head and the higher tiles lag a little.
- At the end of the effect the tiles are gone and the picture is back to normal.
- The output duration matches the source.
