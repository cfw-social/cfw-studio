# e-editor-timeline

A mini video-editor panel slides up with labelled tracks, and a glowing playhead sweeps across while the export bar fills.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `editor_timeline`, in [`../fx/effects/editor_timeline.py`](../fx/effects/editor_timeline.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for an "edited in code" or "behind the scenes of the edit" beat. Pass your own tracks, word chips and an optional headline.

## Why a new effect

Nothing in the catalog draws an editor timeline. `digital_zoom` has generic camcorder REC chrome and `chat_window` has a chat window; neither has tracks or a playhead, and both are full-frame takeovers.

## Subject matte

Not needed. The panel is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect editor_timeline \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"headline": "Cut in code", "headline_accent": "code"}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect editor_timeline \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/editor_timeline.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"headline": "Cut in code", "headline_accent": "code"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('editor_timeline', "in.mp4", "out.mp4", palette="neutral-mono", params={'headline': 'Cut in code', 'headline_accent': 'code'})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role, including the track clips. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "tracks": null,
  "title": "EDIT",
  "timecode_total": null,
  "fps_label": null,
  "y": 0.56,
  "height": null,
  "margin": 0.02,
  "panel": "panel",
  "panel_alpha": 0.94,
  "accent": "accent",
  "text_color": "text",
  "font": "nunito",
  "mono": "mono",
  "headline": null,
  "headline_accent": null,
  "headline_y": 0.04,
  "slide": 0.5,
  "sweep_start": 0.2,
  "sweep_end": 0.2,
  "reframe": null
}
```

## Checks

- The playhead moves from the left edge of the tracks to the right edge across the effect window.
- The export bar follows the playhead.
- The glow reads on a dark panel and does not cover the subject's face at the chosen `y`.
- The output duration matches the source.
