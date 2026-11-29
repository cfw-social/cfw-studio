# e-page-scroll

A tall page screenshot scrolls and zooms inside a browser-window card on paper. Python standard library and ffmpeg only. No browser, no network, no account.

This is an effect **template**. A brand's bot reads it, adapts it and runs it in its own recipe. It is standalone: it does not use the shared `fx` package. MIT licence, like the rest of this repository.

## Improve first

[CONTRIBUTING.md](../../CONTRIBUTING.md) asks why a new effect is not an option or a preset of an existing one. These were tried first:

- **`e-camera-motion`.** It moves the camera over a video clip: push in, pan, drift, or a floating card. Its card motions (`card-orbit`, `card-swoop`, `card-focus`, `card-glide`) move a whole clip as one card on a canvas. That is a different job. It takes a video, not a still picture. It draws no browser window. It cannot scroll a page inside a frame that stays still: its pans and zooms crop the whole picture, so a drawn title bar would scroll away with the page. A new `--motion` would also need options that no other motion uses (a card box, a page height, a highlight), and `e-camera-motion` already refuses an option that does not apply to the chosen motion.
- **`fx` `glass_card` and `label`.** `glass_card` is a frosted note card that slides in and out with text on it. `label` is a pill chip with a word in it. Both hold text, not a page picture, and both live in the `fx` package, which needs a segmentation model for most of its effects. Neither draws a window or scrolls anything.

So this stays a separate effect: one still picture of a tall page, scrolled and zoomed behind a fixed browser-window frame, with an optional highlight that wipes in. If a later change makes `e-camera-motion` take a still picture and draw a fixed frame, this effect could become a preset of it. Until then the two are easier to keep right as two small files.

## How the scroll and zoom work

```text
 page image (tall)                 view at zoom 1                 zoompan, top centre
 +------+                          +--------------+               +----------+
 |      |  scale to card width     | crop window  |  z(t) 1->1.08 | card     |
 |      |  x supersample 2 ------> | y(t) moves   | ------------> | content  |
 |      |  pad paper at the foot   | from-y..to-y |               +----------+
 +------+                          +--------------+
```

- `y(t)` is `from-y + (to-y - from-y) * s(p)` times the scaled image height, with `p` the share of frames done and `s(p) = p*p*(3-2p)` (ease in and out).
- `z(t)` is `zoom0 + (zoom1 - zoom0) * s(p)`. `zoompan` crops `iw/z` by `ih/z` from the top centre and scales to the card view, so the image row at the card's top edge is exactly `y(t)`.
- The page is scaled to twice the card width (once if it would pass 90 megapixels) so a one-pixel crop step is a half pixel on screen.
- A short page is padded with paper at the foot, so the crop never runs off the image.
- The highlight is painted on the page before the scroll, so it moves with the page. A `geq` mask shows it from left to right over the first 0.6 s.

## What you need

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10 or newer (run with 3.15.2) | standard library only |
| ffmpeg and ffprobe | 6 or newer (run with 8.1) | `libx264`, `zoompan`, `geq`, `gblur`, `alphamerge`. `drawtext` (libfreetype) only for the URL text. |
| A font file | optional | found on macOS and Linux; or `--font FILE` |

## Interface

Run from the work folder. Input and output must resolve inside it. An existing output is replaced.

```text
python3 effects/e-page-scroll/scripts/page_scroll.py --in IMAGE --out OUT.mp4 [options]
```

| Argument | Default | Check |
|---|---|---|
| `--in` | required | an image inside the work folder, each side 8 to 16384 (height to 65535) |
| `--out` | required | a new `.mp4` inside the work folder, not the input |
| `--duration` | 4.0 | 0.2 to 60 seconds |
| `--from-y`, `--to-y` | 0 and 0.05 | each 0 to 0.99 |
| `--zoom` | `1.0:1.08` | `START:END`, each 1 to 2 |
| `--size` | `1080x1920` | `WxH`, even, 64 to 4096 |
| `--card` | `0.087,0.133,0.826,0.375` | `x,y,w,h` fractions, w and h from 0.05, inside the frame |
| `--fps` | 30 | 5 to 60 |
| `--url` | none | up to 80 characters |
| `--accent`, `--paper` | `4C7FEA`, `F3F2EE` | six hex digits |
| `--font` | auto | a file; characters limited to letters, digits and `_ . / \ : ( ) -` |
| `--highlight` | none | `x,y,w,h` fractions of the image, inside it |
| `--crf` | 20 | 0 to 51 |

| Item | Value |
|---|---|
| Output | H.264 yuv420p, no audio, same bytes for the same inputs on the same ffmpeg |
| stdout | last line `OUTPUT_FILE: <path>`; with `--url` and no usable font, ` (no font found, no URL text drawn ...)` follows the path |
| Exit 0 | done |
| Exit 1 | the image could not be read, or ffmpeg failed (a partial output is removed) |
| Exit 2 | bad arguments, bad box or fractions, or a path outside the work folder; nothing written |
| Exit 3 | ffmpeg or ffprobe is not installed |

## How it stays safe

- ffmpeg and ffprobe run with argument lists. Every number and colour is checked, and the URL text goes through a text file, never into the filter string.
- Input and output must resolve inside the current folder, including through symlinks. ffmpeg may read only local files.

## Network use

None.

## Proof

| What | Status | Detail |
|---|---|---|
| Automated tests | 22 tests, as of 2026-11-28 | From `effects/`: `python3 -I -m pytest tests/test_page_scroll.py -q`. They render a synthetic page and check size, duration, motion and the error codes. |
| Run on which operating systems | macOS (Apple silicon) only; Linux and Windows not run | ffmpeg 8.1, Python 3.15.2. |
| Run with a real provider account | no provider | No network, no account. |
| Used in a real start-to-finish recipe run | not run as a file; the same maths ran inside `r-reel-remake` | `recipes/r-reel-remake` draws the same page card in HTML (`build_comp.mjs`), not with this script, and was run end to end on 2026-11-28. A public page capture was also rendered once with this script by hand, and three frames were looked at. |

## Tests

```bash
python3 -I -m pytest tests/test_page_scroll.py -q
```

They need only pytest and ffmpeg.

## Limits and known gaps

- The title bar is a generic drawing, not any real browser's. The URL text needs a font and `drawtext`.
- The scroll moves the page; it does not scroll a live page, and it cannot show anything that is not in the image.
- Zoom is 1 to 2 only; a zoom-out is not offered.
- Run on macOS with ffmpeg 8.1 only.
