# e-selected-card

Put a clip, such as a presenter, in a square card with a thin accent border. With `--handles 8` it also gets eight small square handles, like something selected in a design tool. Use it with `e-page-scroll` so the page card and the presenter card share one frame.

## When to use

- You want a person or a screen clip to sit in a small card low in a vertical frame.
- You want a slide-up entrance: `--enter slide-up:0.35`.
- Use `--paper none` and a `.mov` output to lay the card over other footage.

## Command

Run from the work folder. Input and output must be inside it. The script path is relative to the repository root.

```bash
python3 effects/e-selected-card/scripts/selected_card.py --in clip.mp4 --out out.mp4 --size 1080x1920 \
  --box 0.10,0.675,0.80,0.325 --accent 4C7FEA --paper F3F2EE --enter slide-up:0.35 \
  --fit cover --position 50%,20%
```

| Option | Meaning |
|---|---|
| `--box x,y,w,h` | The card as fractions of the frame. It may run up to 5 percent past an edge. |
| `--fit cover\|contain` | Fill the card (crop) or fit inside it (black bars). |
| `--position X%,Y%` | Which part of the clip stays in view when it is cropped. `50%,20%` keeps heads. |
| `--handles 8\|4\|0` | Corners and edge midpoints, corners only, or none. Default 0. On a finished video the handles look like an editing mistake, so pass 8 only when the person asks for them. |
| `--enter slide-up:S` | Slide up from below and fade in over S seconds (0.05 to 3). Default none. |
| `--paper HEX\|none` | Background. `none` makes it transparent and needs a `.mov`. |

## What done looks like

- Exit 0 and a last line `OUTPUT_FILE: out.mp4`. The audio of the input is in the output.
- Open a frame after the entrance: the face is inside the card, the border is blue, and there are no handles unless you asked for them.
- Exit 2: bad option or path (nothing written). Exit 3: ffmpeg is missing. Exit 1: ffmpeg could not render.

Details and limits: [README.md](README.md).
