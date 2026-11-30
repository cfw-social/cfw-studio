# e-toggles

A phone-style settings card slides up under the chin and its switches flip on one by one.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `toggles`, in [`../fx/effects/toggles.py`](../fx/effects/toggles.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for "turn on X" beats: features, settings, habits. Each switch can flip on a word time.

## Why a new effect

No catalog effect draws switches or a settings list. `phone_fan` and `pullback` draw whole generic phones, not a settings card, and their motion is different.

## Subject matte

Not needed. The card is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect toggles \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"rows": [{"label": "Captions", "color": "#3B82F6", "icon": "Aa"}, {"label": "Music", "color": "#F59E0B", "icon": "dot"}], "flips": [0.6, 1.4]}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect toggles \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/toggles.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"rows": [{"label": "Captions", "color": "#3B82F6", "icon": "Aa"}, {"label": "Music", "color": "#F59E0B", "icon": "dot"}], "flips": [0.6, 1.4]}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('toggles', "in.mp4", "out.mp4", palette="neutral-mono", params={'rows': [{'label': 'Captions', 'color': '#3B82F6', 'icon': 'Aa'}, {'label': 'Music', 'color': '#F59E0B', 'icon': 'dot'}], 'flips': [0.6, 1.4]})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "rows": null,
  "flips": null,
  "first": 0.6,
  "pos": [
    0.14,
    0.6
  ],
  "width": 0.72,
  "row_h": 0.104,
  "radius": 36,
  "card": "paper",
  "card_alpha": 0.95,
  "text_color": "ink",
  "on_color": "ok",
  "off_color": "line",
  "divider": "line",
  "font": "nunito-bold",
  "slide": 0.45,
  "reframe": null
}
```

## Checks

- Each switch flips once, in order, inside the clip.
- The card sits below the face (check `pos` on your framing).
- No phone maker's icons or artwork are used.
- The output duration matches the source.
