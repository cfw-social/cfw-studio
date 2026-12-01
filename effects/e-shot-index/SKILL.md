# e-shot-index

A tall list panel on one side names every beat of the video and lights up the current one.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `shot_index`, in [`../fx/effects/shot_index.py`](../fx/effects/shot_index.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when the viewer should see where they are in a list of steps, tips or chapters. Run it in several windows in a row to move the lit row along.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect shot_index \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect shot_index \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/shot_index.mp4 \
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
fx.apply_effect('shot_index', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Defaults

```json
{
  "items": [
    "Step one",
    "Step two",
    "Step three",
    "Step four",
    "Step five",
    "Step six"
  ],
  "title": "IN THIS VIDEO",
  "side": "right",
  "width": 0.29,
  "active": null,
  "schedule": null,
  "footer": "",
  "footer_chip_at": null,
  "intro": 0.0,
  "outro": 0.0,
  "slide": 0.15,
  "panel": "bg",
  "highlight": "text",
  "chip": "accent"
}
```

`items` is a list of names. Use `{"text": "Break", "number": false}` for a row with a dot that is not counted. `active` fixes the lit row, `schedule` is a list of `[seconds, index]`, and with neither the rows are spread over the effect. `footer_chip_at` turns the footer line into a coloured chip at that time (a negative value means it is already a chip). The panel uses the `panel` colour itself at about 95% opacity, and the row text is sized to the row spacing and the panel width. Use `intro` and `outro` (seconds) to slide the panel in or out; leave them at 0 when several windows follow each other.

`intro` and `outro` are in seconds, while most effects use fractions of the window.

## Checks

- The panel stays on one side and every row fits inside it.
- The light bar slides to the next row, and passed rows are brighter than upcoming rows.
- The counter reads current / total.
- The output duration matches the source.
