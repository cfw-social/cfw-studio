# e-selected-card

A clip inside a square card with a 2 px accent border on a paper background, with an optional slide-up entrance. White handles (accent stroke) on the corners and edge midpoints are off unless `--handles 8` or `--handles 4` is passed, so a delivered avatar card does not show editor chrome. The input audio is kept. Python standard library and ffmpeg only. No network, no account.

This is an effect **template**. A brand's bot reads it, adapts it and runs it in its own recipe. It is standalone: it does not use the shared `fx` package. MIT licence, like the rest of this repository.

```text
 +--[o]-----------[o]-----------[o]--+     o = handle, 12 px square at 1080 wide
 |                                   |         (white, accent stroke)
 [o]            clip               [o]
 |      object-fit cover, focus      |
 +--[o]-----------[o]-----------[o]--+
   border 2 px accent
```

The drawing above is `--handles 8`. The default is `--handles 0`: the border only, which is what a delivered avatar card uses.

## Improve first

[CONTRIBUTING.md](../../CONTRIBUTING.md) asks why a new effect is not an option or a preset of an existing one. These were tried first:

- **`e-camera-motion`.** Its card motions (`card-orbit`, `card-swoop`, `card-focus`, `card-glide`) move a whole clip as one floating card on a canvas, with rounded corners and a shadow. The card is the clip, and the point is the movement. This effect is the opposite: a still box on a paper layout, with a 2 px accent border and eight selection handles, placed where a recipe says (`--box`), with the audio kept. `e-camera-motion` draws no handles and no accent border, and it has no `--box`, `--fit` or `--position`. Adding them would put six options on four motions that need none of them.
- **`fx` `glass_card` and `label`.** `glass_card` is a frosted note card with text that slides in and out. `label` is a pill chip that names the shot. Both draw text over a clip. Neither puts a clip inside a frame, and neither draws handles.

So this stays a separate effect: one clip in one bordered card with handles on a paper layout, which a recipe can place above or below another card (`e-page-scroll` is the card above it in `r-reel-remake`). If `e-camera-motion` later gets a still-box layout, this effect could become a preset of it.

## What you need

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10 or newer (run with 3.15.2) | standard library only |
| ffmpeg and ffprobe | 6 or newer (run with 8.1) | `libx264`; `prores_ks` only for `--paper none` |

## Interface

Run from the work folder. Input and output must resolve inside it. An existing output is replaced.

```text
python3 effects/e-selected-card/scripts/selected_card.py --in CLIP --out OUT [options]
```

| Argument | Default | Check |
|---|---|---|
| `--in` | required | a video inside the work folder |
| `--out` | required | a new `.mp4` (or `.mov`), inside the work folder; `.mov` only with `--paper none` |
| `--size` | `1080x1920` | `WxH`, even, 64 to 4096 |
| `--box` | `0.10,0.675,0.80,0.325` | `x,y,w,h` fractions, w and h from 0.05, up to 5 percent past an edge |
| `--paper` | `F3F2EE` | six hex digits, or `none` |
| `--accent` | `4C7FEA` | six hex digits |
| `--handles` | 0 | 0 (no handles), 4 or 8. Pass 8 for the selected look. |
| `--enter` | none | `none` or `slide-up:SECONDS`, 0.05 to 3 |
| `--fit` | `cover` | `cover` or `contain` |
| `--position` | `50%,50%` | `X%,Y%`, each 0 to 100; where a cropped clip stays in view |
| `--crf` | 20 | 0 to 51 |

| Item | Value |
|---|---|
| Output | the input's length and frame rate; H.264 yuv420p (or ProRes 4444 with alpha). Audio: copied when it is AAC, else encoded to AAC. |
| stdout | last line `OUTPUT_FILE: <path>` |
| Exit 0 | done |
| Exit 1 | the clip could not be read, or ffmpeg failed (a partial output is removed) |
| Exit 2 | bad arguments or a path outside the work folder; nothing written |
| Exit 3 | ffmpeg or ffprobe is not installed |

The slide-up moves the card from 8 percent of the frame height below its place, with a cubic ease out, while it fades in.

## How it stays safe

ffmpeg and ffprobe run with argument lists. Every number and colour is checked before it is written into a filter. Input and output must resolve inside the current folder, including through symlinks.

## Network use

None.

## Proof

| What | Status | Detail |
|---|---|---|
| Automated tests | 23 tests, as of 2026-12-02 | From `effects/`: `python3 -I -m pytest tests/test_selected_card.py -q`. They render a synthetic clip with audio and check size, duration, audio, the border, that handles are off unless asked for, and the error codes. |
| Run on which operating systems | macOS (Apple silicon) only; Linux and Windows not run | ffmpeg 8.1, Python 3.15.2. |
| Run with a real provider account | no provider | No network, no account. |
| Used in a real start-to-finish recipe run | not run as a file; the same look ran inside `r-reel-remake` | `recipes/r-reel-remake` draws the same presenter card in HTML (`build_comp.mjs`), not with this script, and was run end to end on 2026-11-28. One sample made with this script is included (`../examples/samples/selected_card.mp4`). |

## Tests

```bash
python3 -I -m pytest tests/test_selected_card.py -q
```

## Limits and known gaps

- The handles are a drawing. They do not respond to anything.
- Handle size is 1.2 percent of the frame width, so on a very small frame they are tiny.
- The card is square-cornered by design. Run on macOS with ffmpeg 8.1 only.
