# e-clone-wall

The room behind the subject turns into a wall of small playing tiles that cascade in, dimmed with a dark vignette, while the subject stays cut out in front with a soft rim glow.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `clone_wall`, in [`../fx/effects/clone_wall.py`](../fx/effects/clone_wall.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for "one clip became many" or "look at all of these" beats. Pass `clips` (other clips or earlier segments) or let it use delayed copies of the clip itself. Optional `word` puts one short glowing word or number in front.

## Why a new effect

`profile_wall` replaces the whole frame with a grid, highlights one tile, and counts a number, with no subject in front. `grid_collage` is a labelled contact sheet. Neither keeps the speaker cut out over the grid, so the subject-aware wall is a new effect.

## Subject matte

Needed. The tiles sit behind the subject. Use segmentation or a precomputed matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect clone_wall \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"word": "24", "word_y": 0.62}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect clone_wall \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/clone_wall.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"word": "24", "word_y": 0.62}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('clone_wall', "in.mp4", "out.mp4", palette="neutral-mono", params={'word': '24', 'word_y': 0.62})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "clips": null,
  "cols": 6,
  "rows": 6,
  "gap": 12,
  "radius": 14,
  "tilt": 4.0,
  "seed": 3,
  "intro": 0.5,
  "self_delay": 5,
  "wall_dim": 0.35,
  "vignette": 0.6,
  "bg": "bg",
  "rim": "glow",
  "rim_size": 24,
  "rim_strength": 0.6,
  "word": null,
  "word_font": "fraunces",
  "word_color": "highlight",
  "word_glow": "glow",
  "word_y": 0.62,
  "word_h": 0.12,
  "word_at": 0.3
}
```

## Checks

- The subject stays fully in front of every tile.
- The tiles cover the whole background; no bare frame shows at the edges.
- The word (if any) does not cover the face.
- The output duration matches the source.
