# e-comment-sheet

A dark comments sheet slides down: title, comments or a placeholder, a row of drawn reaction icons, and a reply that types out and posts into the list.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `comment_sheet`, in [`../fx/effects/comment_sheet.py`](../fx/effects/comment_sheet.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for reply, review, community or "comment X" beats. Put a sample reply in `comment`; it types with a caret, "Post" lights up, and the reply joins the list at `post_at`.

## Why a new effect

`chat_window` plays the clip inside a full-frame chat thread. This is a small sheet laid over the top of the frame with reactions and a typed reply that posts, so the subject stays on screen. No existing effect does that.

## Subject matte

Not needed. The sheet is drawn over the frame.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect comment_sheet \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"comments": [{"user": "sam", "text": "Love this!"}], "comment": "Thank you!", "type_at": 0.5, "type_dur": 0.9}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect comment_sheet \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/comment_sheet.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"comments": [{"user": "sam", "text": "Love this!"}], "comment": "Thank you!", "type_at": 0.5, "type_dur": 0.9}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('comment_sheet', "in.mp4", "out.mp4", palette="neutral-mono", params={'comments': [{'user': 'sam', 'text': 'Love this!'}], 'comment': 'Thank you!', 'type_at': 0.5, 'type_dur': 0.9})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role, including the drawn reaction glyphs. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour.

## Defaults

```json
{
  "ui_scale": 1.0,
  "title": "Comments",
  "placeholder": "Start the conversation.",
  "comments": null,
  "user": "you",
  "comment": "Great work, thank you!",
  "type_at": 0.6,
  "type_dur": 1.0,
  "post_at": null,
  "reactions": [
    "heart",
    "clap",
    "fire",
    "star",
    "smile",
    "check"
  ],
  "pos": [
    0.5,
    0.06
  ],
  "width": 0.74,
  "sheet": "panel",
  "sheet_alpha": 0.97,
  "text_color": "text",
  "muted": "muted",
  "field": "field",
  "post": "accent",
  "avatar": "secondary",
  "radius": 30,
  "font": "nunito-bold",
  "slide": 0.4
}
```

`ui_scale` (default 1.0) scales the text and the inner sizes of the drawing. On a phone-first reel, 1.3 to 1.5 reads better; widen the panel (`width`) to match.

## Checks

- The reply types one character at a time and posts once.
- Reaction icons are simple drawn shapes, not an emoji font or an app's artwork.
- The sheet stays above the face.
- The output duration matches the source.
