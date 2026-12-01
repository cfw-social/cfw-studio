# e-post-wall

A wall of small tiles fills up behind the subject while a counter runs, like a heat map of posts.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `post_wall`, in [`../fx/effects/post_wall.py`](../fx/effects/post_wall.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use to show volume or consistency: a streak, a count of posts, days in a row, results over time.

## Why a new effect

`profile_wall` is a full-frame grid of playing clips with no subject, and `clone_wall` puts playing tiles behind the subject. This wall has no clips: plain tiles fill in over time like a heat map while two counters run. Adding that to either one would change what its tiles are.

## Subject matte

Needed. The tile wall and the counters sit behind the subject (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect post_wall \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect post_wall \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/post_wall.mp4 \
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
fx.apply_effect('post_wall', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "cols": 28,
  "rows": 12,
  "area": [
    0.0,
    0.0,
    1.0,
    0.55
  ],
  "margin": 0.035,
  "fill": "rows",
  "fill_to": 1.0,
  "seed": 3,
  "count_from": 0,
  "count_to": 1500,
  "count_label": "POSTS",
  "day_label": "DAY",
  "day_to": 365,
  "legend": "NO DATA",
  "tile_a": "paper",
  "tile_b": "accent",
  "color": "paper",
  "dim": 0.35,
  "outro": 0.12
}
```

## What each setting does

- `cols`: Tiles across.
- `rows`: Tile rows.
- `area`: Box the wall may use, as x0, y0, x1, y1 shares of the frame. The grid is placed at the top of it.
- `margin`: Margin around the wall, as a share of the shorter side (default 0.035).
- `fill`: Order the tiles light up: rows (bottom row first, left to right, rising) or random.
- `fill_to`: Share of the wall that is lit at the end. 1 is every tile, 0.5 is half of them. The wall fills quickly: about half by 40% of the effect and all of it by 85%. The counters run on the same curve but always end on `count_to` and `day_to`, whatever `fill_to` is.
- `cols`, `rows` and `area` can describe a grid wider than the area. The wall then draws fewer cells (never smaller than 1 px) instead of failing.
- Tiles are mostly light and neutral, with a few accent ones. The big number sits at the top right of `area`, and the day label at the left of the grid, so both stay inside `area`.
- `seed`: Seed for the tile tones and the random order (default 3). Any number works.
- `count_from`: Number the big counter starts from.
- `count_to`: Number the big counter ends on.
- `count_label`: Small label after the big number.
- `day_label`: Small label at the top left. Use an empty string for none.
- `day_to`: Number the small label counts to.
- `legend`: Label next to the swatch for empty cells. Empty string for none.
- `tile_a`: First tile tone: a palette role, a #rrggbb colour or an RGB list.
- `tile_b`: Second tile tone. Tiles take five tones between tile_a, tile_b and the muted palette colour.
- `color`: Colour of the counters and labels.
- `dim`: How much the room is darkened so the wall reads.
- `outro`: Share of the effect that fades the wall out.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- Tiles light up from the bottom row and the wall rises.
- The big number and the fill agree: both follow one progress.
- The wall and numbers sit behind the subject.
- At the end the frame equals the source.
- The output duration matches the source.
