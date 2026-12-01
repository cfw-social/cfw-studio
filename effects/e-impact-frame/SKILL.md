# e-impact-frame

A comic-book impact frame: two-tone ink (the paper and ink colours), speed lines, one big word, and a strobe flip.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `impact_frame`, in [`../fx/effects/impact_frame.py`](../fx/effects/impact_frame.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when a beat needs a hard hit: a big claim, a surprise, a punchline.

## Why a new effect

`shadow_puppet` makes a flat silhouette, `dot_mosaic` redraws the frame as dots, and `stamp` adds a mark on top. This re-inks the live picture as hard two-tone line art, adds speed lines aimed at the head and a slow, capped flash. It is not a setting of any of those.

## Subject matte

Needed. The subject is inked apart from the room, and the speed lines aim at the head, which is found from the matte (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect impact_frame \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect impact_frame \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/impact_frame.mp4 \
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
fx.apply_effect('impact_frame', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "text": "IMPACT",
  "text_y": 0.8,
  "text_w": 0.92,
  "lines": 170,
  "burst": 0.36,
  "zoom": 1.5,
  "flash_hz": 2.0,
  "line_hz": 3.0,
  "punch": 1.08,
  "punch_span": 0.2,
  "shake": 0.006,
  "white": "paper",
  "black": "ink",
  "edge": 1.0,
  "seed": 0
}
```

`zoom` punches the picture in on the face for the whole effect (1 = off), so the head fills the upper half; midtones in the face are a coarse line hatch. `lines: 0` draws no speed lines. 

## Flash safety

A strobe can trigger seizures in people with photosensitive epilepsy, and the accepted limit is three flashes per second. `flash_hz` (full-frame light/dark flips per second, default 2.0) and `line_hz` (how often the speed lines are re-drawn, default 3.0) are timed in seconds, so 30 and 60 fps behave the same, and both are capped at 3.0 per second. Only a caller who passes `"allow_fast_flash": true` (the boolean; the text `"true"` or the number 1 do not count) can go faster. The old frame-based `flash_every` and `line_every` are still read if given, converted to a rate and capped the same way. `flash_hz: 0` turns the strobe off.

## What each setting does

- `text`, `text_y`, `text_w`: The big word, where its centre sits (fraction of the height) and how wide it is (fraction of the width).
- `lines`, `burst`: Number of speed-line slots (0 draws none) and the radius of the empty ring round the subject.
- `zoom`: Scale of the picture about the head for the whole effect. 1 is none.
- `flash_hz`: Full-frame light and dark flips per second. 0 turns the strobe off. Capped at 3 (see Flash safety).
- `line_hz`: How often the speed lines are redrawn, per second. Capped at 3.
- `allow_fast_flash`: Lifts both caps when it is the boolean `true`; any other value keeps them. Leave it off.
- `punch`, `punch_span`: Start scale of the punch-in and the share of the effect it takes.
- `shake`: Shake size at the start, as a fraction of the short side.
- `white`, `black`: The light and the dark colour, the only two colours drawn. By default they are the `paper` and `ink` palette roles, so a brand palette recolours the frame. A palette role, hex or RGB also works.
- `edge`: Weight of the dark edge line round the subject.
- `seed`: Changes the speed lines.

Colour settings take a palette role name (bg, outline, text, paper, accent, punch, glow, secondary, note, hot, split), a `#rrggbb` colour, or an RGB list. Every effect also takes `mix_in` and `mix_out` (seconds) to cross-fade in and out.

## Checks

- Only two colours appear in the whole frame.
- Speed lines point at the head and leave an empty ring around it.
- The frame flips between the dark colour on the light one and the light colour on the dark one.
- The output duration matches the source.
