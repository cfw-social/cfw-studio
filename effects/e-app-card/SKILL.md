# e-app-card

A dark app-screen card (avatar, owner / project path, a button, a tagline, topic chips and a file list) drops in above the subject, then pushes in while a marker sweeps over one phrase.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `app_card`, in [`../fx/effects/app_card.py`](../fx/effects/app_card.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to show "here is the thing": a project page, a tool, a doc. Put your own words in `owner`, `name`, `tagline`, `chips` and `rows`; `highlight` picks the phrase the push-in lands on.

## Why a new effect

`page_scroll` scrolls a real page screenshot in a browser card, and `selected_card` frames a clip. Neither draws a generic app screen from text, and neither has the drop-in, push-in and marker sweep. A drawn card keeps real sites and logos out of the output.

## Subject matte

Not needed. The card is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect app_card \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"owner": "my-team", "name": "launch-plan", "button": "Open", "tagline": "Everything for the launch in one place.", "zoom_at": 1.4}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect app_card \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/app_card.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"owner": "my-team", "name": "launch-plan", "button": "Open", "tagline": "Everything for the launch in one place.", "zoom_at": 1.4}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('app_card', "in.mp4", "out.mp4", palette="neutral-mono", params={'owner': 'my-team', 'name': 'launch-plan', 'button': 'Open', 'tagline': 'Everything for the launch in one place.', 'zoom_at': 1.4})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "ui_scale": 1.0,
  "owner": "your-name",
  "name": "your-project",
  "button": "Save",
  "tagline": "A short line that says what this is.",
  "chips": [
    "video",
    "editing",
    "templates"
  ],
  "rows": null,
  "highlight": null,
  "at": 0.1,
  "drop": 0.45,
  "zoom_at": 1.4,
  "zoom": 1.3,
  "zoom_dur": 0.6,
  "focus": null,
  "pos": [
    0.5,
    0.17
  ],
  "width": 0.86,
  "card": "panel",
  "border": "line",
  "text_color": "text",
  "muted": "muted",
  "link": "secondary",
  "chip": "accent",
  "marker": "highlight",
  "marker_alpha": 0.55,
  "avatar": "hot",
  "radius": 22,
  "font": "nunito-bold"
}
```

`ui_scale` (default 1.0) scales the text and the inner sizes of the drawing. On a phone-first reel, 1.3 to 1.5 reads better; widen the panel (`width`) to match.

## Checks

- All text is the caller's; no site name, logo or icon set appears.
- The card does not cover the face after the push-in (check `pos` and `zoom`).
- The marker covers the chosen phrase only.
- The output duration matches the source.
