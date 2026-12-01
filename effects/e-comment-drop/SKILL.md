# e-comment-drop

A big word drops into a comment box, gets posted, and replies arrive with hearts.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `comment_drop`, in [`../fx/effects/comment_drop.py`](../fx/effects/comment_drop.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for a call to action such as "comment this word". The word drops in, the comment is posted, and a reply arrives with a heart.

## Why a new effect

`comment_sheet` slides a comments sheet down and types a reply, and `chat_window` puts the clip inside a chat thread. This tells a different beat: one big word drops into the comment box, is posted, and hearts and replies arrive. Adding the falling word and the reply burst to `comment_sheet` would change its defaults and purpose, so it is a new effect.

## Subject matte

Not needed. The comment card is drawn over the frame.

## What it does

A big bold word falls from the top edge into a comment box (it squashes on landing and shrinks into the field),
the comment is typed and posted, then replies slide in with hearts.
word: the big word. comment: the text that gets typed (default: word + " to join in"). placeholder: grey hint in the
empty field. handle: name on the posted comment. likes: the like count the heart ticks up to.
replies: list of {"handle", "text", optional "likes"} (default: one reply that repeats the word).
y: top of the comment box as a fraction of the frame height. word_color: colour of the big word. post_label: text on
the post button. width: width of the cards as a fraction of the frame width. x: left edge of the cards as a fraction
of the frame width (default: centred). story: seconds the four phases take (default null = min(effect length, 2.4 s));
after that the cards simply stay until the final fade. Timing as fractions of the story: drop 0 to 0.2, typing 0.2 to
0.4, posted 0.4 to 0.55, replies 0.55 to 0.8, hold. Everything fades over the last 10 percent of the effect.
time_label: the small grey time text on a posted comment (default "now"). reply_handle: name for the default reply and
for any reply without a "handle" (default "someone").
The big word is plain bold sans, about 7 percent of the shorter frame side tall, fully in frame while it falls;
the comment text is shrunk (down to about 55 percent of its normal size) so it never runs under the heart or the
post button, and then cut with "..." when it still does not fit.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings above. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect comment_drop \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"word": "HELLO", "handle": "you", "likes": 4}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect comment_drop \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/comment_drop.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"word": "HELLO", "handle": "you", "likes": 4}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('comment_drop', "in.mp4", "out.mp4", palette="neutral-mono", params={"word": "HELLO", "handle": "you", "likes": 4})
```

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "word": "HELLO",
  "comment": null,
  "placeholder": "Add a comment...",
  "handle": "you",
  "likes": 4,
  "replies": null,
  "y": 0.15,
  "word_color": "text",
  "post_label": "Post",
  "width": 0.6,
  "x": null,
  "story": null,
  "time_label": "now",
  "reply_handle": "someone"
}
```

## Checks

- The overlay is a generic drawing with no app or system marks.
- The whole story plays inside the effect window, and it fades or slides away at the end.
- The output duration matches the source.
