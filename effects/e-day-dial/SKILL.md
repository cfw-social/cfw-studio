# e-day-dial

The room turns into a printed clock face on paper with the subject's head as the hub, revealed by a clock wipe.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `day_dial`, in [`../fx/effects/day_dial.py`](../fx/effects/day_dial.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use for time, routine, daily habits or a streak: every day, every hour, a schedule. The word in each sector is yours to change.

## Why a new effect

`countdown_behind` draws digits behind the subject. This turns the room into a printed clock face with the head as its hub and reveals it with a clock wipe. A dial built around the head is not a setting of a digit counter.

## Subject matte

Needed. The dial is drawn behind the subject and its hub follows the head, which is found from the matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect day_dial \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect day_dial \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/day_dial.mp4 \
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
fx.apply_effect('day_dial', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "word": "day",
  "paper": "paper",
  "ink": "outline",
  "hand": "accent",
  "radius": 0.44,
  "speed": 14.0,
  "hand_width": 0.006,
  "shadow": 0.35,
  "intro": 0.35,
  "outro": 0.2,
  "wedge": 4.0
}
```

## What each setting does

- `word`: Text written in italic in each sector of the dial. Use an empty string for none.
- `paper`: Paper colour: a palette role, a #rrggbb colour or an RGB list.
- `ink`: Colour of the lines and text.
- `hand`: Colour of the thin hand that points to 12.
- `radius`: Dial radius as a share of the shorter side of the frame. 0.44 shows the whole ring around a head-and-shoulders shot. If the hub sits so near an edge that less than three quarters of the ring would be in frame, the dial shrinks to fit.
- `speed`: How fast the dial turns, in degrees per second (default 14).
- `hand_width`: Thickness of the thin hand, as a share of the shorter side.
- `shadow`: Strength of the soft shadow the subject casts on the paper.
- `intro`: Share of the effect used for the wipe in.
- `outro`: Share of the effect used for the wipe out. It is a second lap that restores the room.
- `wedge`: Angle of the thin dark wedge at the leading edge of the wipe, in degrees (default 4). It tapers like a long clock hand from the hub past the outer ring. 0 turns the wedge off.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- The wipe runs clockwise from 12 o'clock around the head.
- The subject stays in full colour in front of the paper.
- Numerals 1 to 12, spokes and the sector words are visible.
- At the start and the end the frame equals the source.
- The output duration matches the source.
