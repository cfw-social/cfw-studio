# e-progress-list

A white side panel lists every step of a run; each step ticks as the next begins, a 03/08 badge counts up, the list scrolls, and a small pill names the current step.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `progress_list`, in [`../fx/effects/progress_list.py`](../fx/effects/progress_list.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use across a whole multi-part video (a list of tips, looks, fixes, or steps) so the viewer always sees where they are. Set `steps` to the word time where each part starts.

## Why a new effect

`checklist` is one panel whose items all tick inside one short beat, with a dark frosted look and a sentence counter. This look runs for the whole video: the current row is bold, finished rows tick when the next one starts, the list scrolls to keep the current row in view, and a separate counter pill names the step. Adding all that to `checklist` would change its defaults and purpose, so it is a new effect.

## Subject matte

Not needed. The panel is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect progress_list \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"items": ["/plan", "/record", "/cut", "/caption", "/post"], "steps": [0.2, 0.8, 1.4, 2.0], "title": "Steps", "subtitle": "one at a time"}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect progress_list \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/progress_list.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"items": ["/plan", "/record", "/cut", "/caption", "/post"], "steps": [0.2, 0.8, 1.4, 2.0], "title": "Steps", "subtitle": "one at a time"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('progress_list', "in.mp4", "out.mp4", palette="neutral-mono", params={'items': ['/plan', '/record', '/cut', '/caption', '/post'], 'steps': [0.2, 0.8, 1.4, 2.0], 'title': 'Steps', 'subtitle': 'one at a time'})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "ui_scale": 1.0,
  "title": "Looks to try",
  "subtitle": "one clip, one command each",
  "items": null,
  "steps": null,
  "first": 0.3,
  "visible": 8,
  "pos": [
    0.58,
    0.4
  ],
  "width": 0.38,
  "row_h": 0.052,
  "radius": 28,
  "panel": "paper",
  "panel_alpha": 0.96,
  "text_color": "ink",
  "muted": "muted",
  "check": "accent",
  "badge": "ink",
  "badge_text": "paper",
  "font": "nunito-bold",
  "chip": true,
  "chip_pos": [
    0.04,
    0.045
  ],
  "chip_label": null,
  "chip_alpha": 0.82,
  "slide": 0.4
}
```

`ui_scale` (default 1.0) scales the text and the inner sizes of the drawing. On a phone-first reel, 1.3 to 1.5 reads better; widen the panel (`width`) to match.

## Checks

- Exactly one row is bold at a time and the rows before it are ticked.
- The badge number matches the current row.
- The panel does not cover the face (check `pos` on your framing).
- The output duration matches the source.
