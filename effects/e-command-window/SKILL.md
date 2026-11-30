# e-command-window

A generic desktop app window where a slash command is typed character by character, then a hard cut to the clip.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `command_window`, in [`../fx/effects/command_window.py`](../fx/effects/command_window.py). Shared drawing helpers are in [`../fx/effects/_ui.py`](../fx/effects/_ui.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use as the "I typed this" setup before a look: list it LAST in a segment's effects so it covers the frame until `cut_at`, then the clip (with the effects listed before it) plays.

## Why a new effect

`chat_window` plays the clip inside a chat thread with message bubbles. This look is a command input with typing, a filtering suggestion list, an enter press and a hard cut away, which `chat_window` does not do. The `b-typing-ui` block types a prompt on an HTML card for HyperFrames; this is the per-frame `fx` version that can sit in the same recipe as the other looks.

## Subject matte

Not needed.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect command_window \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"name": "punch", "type_at": 0.3, "type_dur": 1.0, "done": ["glass-cards"], "ui_scale": 1.3}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect command_window \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/command_window.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"name": "punch", "type_at": 0.3, "type_dur": 1.0, "done": ["glass-cards"], "ui_scale": 1.3}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('command_window', "in.mp4", "out.mp4", palette="neutral-mono", params={'name': 'punch', 'type_at': 0.3, 'type_dur': 1.0, 'done': ['glass-cards'], 'ui_scale': 1.3})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role, including the window frame. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "prefix": "/effects",
  "name": "spotlight",
  "options": [
    [
      "glass-cards",
      "frosted cards beside you"
    ],
    [
      "punch",
      "one giant word behind you"
    ],
    [
      "spotlight",
      "dark room, you stay lit"
    ],
    [
      "checklist",
      "a list that ticks line by line"
    ],
    [
      "timeline",
      "mini editor with a playhead"
    ],
    [
      "match-cut",
      "pages swap, one word stays"
    ],
    [
      "toggles",
      "phone switches under your chin"
    ]
  ],
  "commands": [
    [
      "/effects",
      "looks for one talking clip"
    ],
    [
      "/help",
      "list commands"
    ],
    [
      "/clear",
      "start fresh"
    ]
  ],
  "done": [],
  "done_fmt": "clip-{name}.mp4",
  "title": "",
  "attach": "clip.mp4",
  "attach_sub": "Video",
  "attach_at": 0.0,
  "empty_title": "What should we make?",
  "placeholder": "Reply…",
  "type_at": 0.4,
  "type_dur": 1.2,
  "enter_at": null,
  "cut_at": null,
  "bg": "chrome",
  "chrome": "chrome",
  "line": "line",
  "ink": "ink",
  "muted": "muted",
  "accent": "accent",
  "ok": "ok",
  "font": "nunito-bold",
  "mono": "mono",
  "cursor": true,
  "ui_scale": 1.0
}
```

## Checks

- The typed text appears one character at a time and matches `prefix` + `name`.
- The cut at `cut_at` is a hard cut.
- The chrome is generic: no product name, logo or tab layout from a real app.
- The output duration matches the source.
