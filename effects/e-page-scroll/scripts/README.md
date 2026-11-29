# Scripts

One file, `page_scroll.py`. It runs ffmpeg and ffprobe with argument lists, writes two small temporary files (the card picture and a corner mask) in a hidden folder inside the work folder, and removes them. No other dependency, no network.

```bash
python3 page_scroll.py --in page.png --out clip.mp4 --card X,Y,W,H [options]
```

`SKILL.md` has the options. `../README.md` has the interface, limits and the test command. Keep private captures and credentials out of this folder.
