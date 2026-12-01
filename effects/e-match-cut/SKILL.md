# e-match-cut

Magazine match cut: fast hard cuts between magazine page layouts while one boxed word stays in the same screen position, then the clip returns with the word held. The catalog label is "Magazine (match cut)".

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `match_cut`, in [`../fx/effects/match_cut.py`](../fx/effects/match_cut.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to show one idea across many contexts: the pages change every few frames but the key word never moves. Good on a single strong word from the script.

## Why a new effect

`locked_on` tracks the subject with brackets and a reticle. This look tracks nothing: the word is fixed in screen space while full-frame pages swap under it. No existing effect cuts between generated layouts, so it is a new effect rather than a preset.

## Subject matte

Not needed. Photo slots on the pages show the clip itself.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect match_cut \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"word": "FOCUS", "cut": 0.3}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect match_cut \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/match_cut.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"word": "FOCUS", "cut": 0.3}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('match_cut', "in.mp4", "out.mp4", palette="neutral-mono", params={'word': 'FOCUS', 'cut': 0.3})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role, including each magazine page. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "word": "FOCUS",
  "pages": null,
  "cut": 0.38,
  "burst": null,
  "box": [
    0.5,
    0.44
  ],
  "box_w": 0.34,
  "box_h": 0.11,
  "box_color": "highlight",
  "word_color": "ink",
  "word_font": "antonio",
  "box_shadow": true,
  "photo_focus": [
    0.5,
    0.25
  ],
  "hold_clip": true
}
```

## Checks

- The word box is at the same pixel position on every frame.
- Page text never runs under the box or off the frame.
- The cuts are hard cuts, with no crossfade.
- No real publication's name, logo or layout is used.
- The output duration matches the source.
