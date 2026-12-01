# e-press-front

The frame becomes a newspaper front page and the live video is its halftone photo.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `press_front`, in [`../fx/effects/press_front.py`](../fx/effects/press_front.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when the clip should read as the news: an announcement, a result, a story.

## Why a new effect

`dot_mosaic` is a dot screen over the frame. `match_cut` also lays out printed pages with photo slots that show the clip, but its point is the cut: pages swap fast while one boxed word stays in place. This is one newspaper front page that stays on screen, with a masthead, a dateline, text columns and the live clip as a halftone photo cropped round the head. As a `match_cut` preset it would need the swap and the locked word turned off and a halftone photo added.

## Subject matte

Needed. The halftone photo is cropped round the head, which is found from the matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect press_front \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect press_front \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/press_front.mp4 \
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
fx.apply_effect('press_front', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "masthead": "The Morning Page",
  "ear_left": [
    "Morning",
    "Edition"
  ],
  "ear_right": [
    "Free",
    "Today"
  ],
  "dateline": [
    "YOUR TOWN",
    "TODAY",
    "ONE PAGE"
  ],
  "headline": "BIG NEWS TODAY",
  "subhead": "read all about it.",
  "columns": null,
  "caption": "Our reporter, on camera.",
  "photo_zoom": 1.7,
  "photo_shift": 0.3,
  "body": 0.6,
  "photo_gamma": 0.52,
  "dots": 1.0,
  "ink": "outline",
  "paper": "paper",
  "intro": 0.15,
  "fade_out": 0.08,
  "seed": 0
}
```

## What each setting does

- `masthead`, `headline`, `subhead`, `caption`: The page text. A blank one is simply not drawn.
- `ear_left`, `ear_right`: Up to three short lines in each small boxed ear.
- `dateline`: Three small items across the page.
- `columns`: Left and right text columns as `{head, body}` objects. Short copy repeats.
- `body`: Share of the page height the columns and photo take. The headline grows to fill the rest.
- `photo_zoom`, `photo_shift`, `photo_gamma`: Crop height as a multiple of the head height, how far the crop moves down, and brightness (lower is brighter).
- `dots`: Halftone dot size multiplier.
- `ink`, `paper`: Ink and sheet colours.
- `intro`: Share of the effect for the page to drop in. 0 is none.
- `fade_out`: Share at the end that fades back to the plain frame. It ends exactly on the last frame.
- `seed`: Changes the paper grain.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- The page is paper with dark ink (the `paper` and `ink` colours).
- The photo is made of dots and follows the video.
- No text runs outside the page, even on small sizes.
- The output duration matches the source.
