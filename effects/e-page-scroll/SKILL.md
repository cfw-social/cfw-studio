# e-page-scroll

Show a web page the way a viewer sees it: a window card on paper, the page scrolling slowly and zooming in a little inside it. Use it for a "here is the page" shot in a reel when you have a tall screenshot of the page.

## When to use

- You have a full-page capture (for example from `b-page-capture`) and want a moving shot of one part of it.
- You want to point at one area: add `--highlight`; a blue box wipes in from the left.
- Do not use it for a live screen recording or for a short page that already fits the card.

## Command

Run from the work folder. The image and the output must be inside it. The script path is relative to the repository root.

```bash
python3 effects/e-page-scroll/scripts/page_scroll.py --in page.png --out clip.mp4 \
  --duration 4.0 --from-y 0.02 --to-y 0.08 --zoom 1.0:1.08 --size 1080x1920 \
  --card 0.087,0.133,0.826,0.375 --url "github.com/x/y" --accent 4C7FEA --paper F3F2EE
```

| Option | Meaning |
|---|---|
| `--from-y`, `--to-y` | The image height fraction at the card's top edge at the start and the end. 0 to 0.99. |
| `--zoom A:B` | Scale at the start and the end, each 1 to 2. The zoom is anchored at the top centre, so the scroll position stays exact. |
| `--card x,y,w,h` | The window card as fractions of the frame. |
| `--url TEXT` | Text in the address pill. Needs a font. |
| `--font FILE` | A .ttf or .ttc. Without it the script looks in the usual macOS, Linux and Windows places. |
| `--highlight x,y,w,h` | Fractions of the whole image. The box moves with the page and wipes in over the first 0.6 s. |
| `--fps`, `--crf` | Frame rate (5 to 60) and quality (0 to 51). |

## What done looks like

- Exit 0 and a last line `OUTPUT_FILE: clip.mp4`.
- With no font and a `--url`, the line is `OUTPUT_FILE: clip.mp4 (no font found, no URL text drawn ...)`. That is not an error; pass `--font` to draw the text.
- Open three frames (start, middle, end). The text in the page must be readable and the highlight must sit on the right part.
- Exit 2: a bad number or path (nothing written). Exit 3: ffmpeg is missing. Exit 1: ffmpeg could not render.

Details and limits: [README.md](README.md).
