# e-live-cursor

A design-tool cursor drags a selection box around the subject, with live size numbers.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `live_cursor`, in [`../fx/effects/live_cursor.py`](../fx/effects/live_cursor.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for a quick 'selected and measured' beat on the speaker, like a design tool. It marks the head and chest with a box, eight handles and a size pill.

## Why a new effect

`locked_on` re-frames the shot with brackets, `e-selected-card` is a standalone card with handles, and `studio_split` shows a cursor click inside an editing window. This is an overlay on the live clip: a named cursor drags a selection box round the subject while the size numbers update.

## Subject matte

Needed. The selection box is fitted to the subject, which is found from the matte (see Matte below).

## What it does

A design-tool arrow cursor glides in, then drags a selection box around the subject.
The box has a thin outline, eight small square handles and a pill with the live size ("W x H").
The cursor wears a small name tag. When the drag ends it rests on the bottom-right handle, then everything fades. The bottom-right corner is kept a
tag height away from the right and bottom edges, and the tag flips to the left or above the cursor when it would
run out of the frame.
target: "head" (head and shoulders), "subject" (matte box) or [x, y, w, h] as fractions of the frame.
name: text on the cursor tag. color: outline and pill colour (a palette role, "#rrggbb" or RGB).
tag_color / tag_text: tag fill and text colours. glide / drag_end: end of the glide-in and of the drag (fractions of
the effect). fade_out: the last fraction that fades out. thickness: outline width in px (default about S/400).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings above. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect live_cursor \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"name": "You"}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect live_cursor \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/live_cursor.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"name": "You"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('live_cursor', "in.mp4", "out.mp4", palette="neutral-mono", params={"name": "You"})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "target": "head",
  "name": "You",
  "color": "accent",
  "tag_color": "bg",
  "tag_text": "text",
  "glide": 0.12,
  "drag_end": 0.5,
  "fade_out": 0.15,
  "thickness": null
}
```

## Checks

- The overlay is a generic drawing with no app or system marks.
- The whole story plays inside the effect window, and it fades or slides away at the end.
- The output duration matches the source.
