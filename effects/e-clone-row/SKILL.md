# e-clone-row

Live copies of the subject line up behind them in a row that shrinks to both sides, like the same person many times over.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `clone_row`, in [`../fx/effects/clone_row.py`](../fx/effects/clone_row.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when one idea should feel multiplied: many versions of you, a crowd of one, scale. The copies talk and move in sync with the real subject.

## Why a new effect

`clone_wall` fills the room with small playing tiles of the whole clip, and `profile_wall` is a full-frame grid. Neither redraws the cut-out person. This effect scales live copies of the subject and lines them up behind the real one, so it is not an option of either.

## Subject matte

Needed. The copies are cut out with the matte and sit behind the real subject (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect clone_row \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect clone_row \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/clone_row.mp4 \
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
fx.apply_effect('clone_row', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

This effect draws no palette colour. It only moves, copies or blurs the clip's own pixels, so a palette does not change it.

## Defaults

```json
{
  "per_side": 3,
  "scale_step": 0.72,
  "spread": 1.1,
  "rise": 0.95,
  "dim": 0.14,
  "desat": 0.1,
  "delay": 0,
  "fade_body": 1.0,
  "intro": 0.35,
  "outro": 0.2,
  "overlap": 0.5
}
```

## What each setting does

- `per_side`: How many copies stand on each side.
- `scale_step`: Size of each copy compared with the one before it. 0.72 means 28% smaller each step.
- `spread`: How far the nearest copy stands from the subject, in head widths. Farther copies step in less and less.
- `rise`: How far the copies' heads are lifted toward the real head height. 1 puts them level, 0 puts them on the base line. The default 0.95 lines the row up level with the real head.
- `dim`: How much darker each step gets.
- `desat`: How much greyer each step gets.
- `delay`: Frames of lag between neighbouring copies. 0 keeps every copy in sync. With a delay the effect keeps a short history of small cut-outs of the subject (`per_side` x `delay` + 1 frames), not whole frames, so a long delay stays light on memory.
- `fade_body`: Fades the lower body of the copies so only heads and shoulders show. 0 turns it off.
- `intro`: Share of the effect used to pop the copies out.
- `outro`: Share of the effect used to tuck them back in.
- `overlap`: How much the copies' pops overlap. 0 is one after another, 1 is all together.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- Copies stand on both sides of the subject and never cover the real person.
- Copies move and talk exactly like the subject.
- Farther copies are smaller, lower and darker.
- At the end the frame equals the source again.
- The output duration matches the source.
