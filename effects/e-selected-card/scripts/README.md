# Scripts

One file, `selected_card.py`. It builds one ffmpeg filter and runs ffmpeg and ffprobe with argument lists. No other dependency, no network. It reads and writes only inside the work folder.

```bash
python3 selected_card.py --in clip.mp4 --out out.mp4 --size 1080x1920 --box x,y,w,h [options]
```

`SKILL.md` has the options. `../README.md` has the interface, limits and the test command.
