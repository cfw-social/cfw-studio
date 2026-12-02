#!/usr/bin/env python3
"""selected_card.py - put a clip inside a card: accent border, handles only when asked for.

Python standard library plus ffmpeg and ffprobe only. No network. The programs are run with argument
lists (never a shell string). The input audio is kept.

  clip is scaled to fill the card (object-fit cover, with a focus point) or fit inside it (contain)
  a 2 px accent border is drawn on the card edge
  white handles with an accent stroke sit on the corners and edge midpoints only when --handles is 4 or 8.
  Delivered avatar cards pass --handles 0. The default is 0, so a card does not ship editor chrome
  unless someone asks for the selected look.
  the card sits on a paper background (or on transparency with --paper none, for a .mov)
  --enter slide-up:0.35 slides the card up from below and fades it in

Usage
  selected_card.py --in clip.mp4 --out out.mp4 --size 1080x1920 --box 0.10,0.698,0.80,0.325 [options]

Exit codes
  0 done   1 the clip could not be read or ffmpeg failed
  2 bad arguments or a path outside the work folder (nothing written)
  3 ffmpeg or ffprobe is not installed
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys


class Usage(Exception):
    pass


class Failed(Exception):
    pass


class MissingTool(Exception):
    pass


def f(x):
    return "%.6f" % x


def even(x):
    return max(2, int(round(x / 2.0)) * 2)


def hexcolour(name, value):
    m = re.fullmatch(r"#?([0-9A-Fa-f]{6})", value.strip())
    if not m:
        raise Usage("%s must be six hex digits like 4C7FEA" % name)
    return "0x" + m.group(1).upper()


def inside_work(path, what):
    work = os.path.realpath(os.getcwd())
    real = os.path.realpath(path)
    if real != work and not real.startswith(work + os.sep):
        raise Usage("%s %r must be inside the work folder (the current folder)" % (what, path))
    return real


def probe(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise MissingTool("ffprobe is not installed")
    r = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", "file", "-show_entries",
                        "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration", "-of", "json", path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        d = json.loads(r.stdout)
        v = [s for s in d["streams"] if s.get("codec_type") == "video"][0]
        w, h = int(v["width"]), int(v["height"])
        dur = float(d["format"]["duration"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise Failed("ffprobe could not read the input as a video")
    if not (2 <= w <= 16384 and 2 <= h <= 16384) or not 0 < dur < 36000:
        raise Failed("the input size or duration is outside what this tool accepts")
    fps = 30.0
    try:
        a, b = v.get("avg_frame_rate", "30/1").split("/")
        if float(b):
            fps = float(a) / float(b)
    except (ValueError, ZeroDivisionError):
        pass
    if not 5 <= fps <= 120:
        fps = 30.0
    audio = [s.get("codec_name") for s in d["streams"] if s.get("codec_type") == "audio"]
    return w, h, dur, fps, (audio[0] if audio else None)


def percent_pair(value):
    m = re.fullmatch(r"\s*(\d{1,3}(?:\.\d+)?)%\s*,\s*(\d{1,3}(?:\.\d+)?)%\s*", value)
    if not m:
        raise Usage("--position must look like 50%,20%")
    x, y = float(m.group(1)) / 100.0, float(m.group(2)) / 100.0
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise Usage("--position values must be from 0% to 100%")
    return x, y


def build_args():
    p = argparse.ArgumentParser(description="Put a clip in a selected card with accent border and handles.")
    p.add_argument("--in", dest="input", required=True, help="the clip, inside the work folder")
    p.add_argument("--out", required=True, help="output .mp4 (or .mov with --paper none) inside the work folder")
    p.add_argument("--size", default="1080x1920", help="WxH of the video (default 1080x1920)")
    p.add_argument("--box", default="0.10,0.675,0.80,0.325", help="x,y,w,h of the card as fractions of the frame")
    p.add_argument("--paper", default="F3F2EE", help="paper colour (six hex digits) or none for transparent")
    p.add_argument("--accent", default="4C7FEA", help="accent colour, six hex digits")
    p.add_argument("--handles", type=int, default=0, help="0 (default, no editor chrome), 4 (corners) or 8 (corners and edge midpoints)")
    p.add_argument("--enter", default="none", help="none or slide-up:SECONDS (0.05 to 3)")
    p.add_argument("--fit", default="cover", choices=("cover", "contain"), help="cover (default) or contain")
    p.add_argument("--position", default="50%,50%", help="focus point for cover, like 50%%,20%% (default 50%%,50%%)")
    p.add_argument("--crf", type=int, default=20, help="x264 quality, 0 to 51 (default 20)")
    return p


def main(argv):
    a = build_args().parse_args(argv)
    m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", a.size.strip().lower())
    if not m:
        raise Usage("--size must look like 1080x1920")
    W, H = int(m.group(1)), int(m.group(2))
    if not (64 <= W <= 4096 and 64 <= H <= 4096) or W % 2 or H % 2:
        raise Usage("--size sides must be even numbers from 64 to 4096")
    try:
        bx, by, bw, bh = [float(v) for v in a.box.split(",")]
    except ValueError:
        raise Usage("--box must be four numbers x,y,w,h")
    if not (all(math.isfinite(v) for v in (bx, by, bw, bh)) and 0 <= bx < 1 and 0 <= by < 1 and
            0.05 <= bw <= 1 and 0.05 <= bh <= 1 and bx + bw <= 1.05 and by + bh <= 1.05):
        raise Usage("--box must be x,y,w,h fractions with w and h from 0.05, inside the frame (up to 5% past an edge is allowed)")
    transparent = a.paper.strip().lower() == "none"
    paper = None if transparent else hexcolour("--paper", a.paper)
    accent = hexcolour("--accent", a.accent)
    if a.handles not in (0, 4, 8):
        raise Usage("--handles must be 0, 4 or 8")
    if not 0 <= a.crf <= 51:
        raise Usage("--crf must be from 0 to 51")
    px, py = percent_pair(a.position)
    enter = 0.0
    if a.enter != "none":
        em = re.fullmatch(r"slide-up:(\d+(?:\.\d+)?)", a.enter.strip())
        if not em or not 0.05 <= float(em.group(1)) <= 3:
            raise Usage("--enter must be none or slide-up:SECONDS with SECONDS from 0.05 to 3")
        enter = float(em.group(1))

    src = inside_work(a.input, "--in")
    out = inside_work(a.out, "--out")
    if not os.path.isfile(src):
        raise Usage("--in %r is not a file" % a.input)
    ext = os.path.splitext(out)[1].lower()
    if out == src or os.path.isdir(out):
        raise Usage("--out must be a new file name, not the input or a folder")
    if transparent and ext != ".mov":
        raise Usage("--paper none needs --out ending in .mov")
    if not transparent and ext not in (".mp4", ".mov"):
        raise Usage("--out must end in .mp4 or .mov")

    iw, ih, dur, fps, acodec = probe(src)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MissingTool("ffmpeg is not installed")

    cx, cy, cw, ch = even(bx * W), even(by * H), even(bw * W), even(bh * H)
    hs = even(W * 0.012) + (0 if even(W * 0.012) % 2 == 0 else 1)  # handle square size
    bord = 2
    mg = hs // 2 + 2  # margin so handles can stick out of the card
    lw, lh = cw + 2 * mg, ch + 2 * mg

    if a.fit == "cover":
        fit = "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d:'(iw-%d)*%s':'(ih-%d)*%s'" % (
            cw, ch, cw, ch, cw, f(px), ch, f(py))
    else:
        fit = ("scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,"
               "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black" % (cw, ch, cw, ch))
    g = []
    g.append("[0:v]%s,format=rgba,drawbox=x=0:y=0:w=%d:h=%d:color=%s:t=%d,pad=%d:%d:%d:%d:color=black@0[c0]"
             % (fit, cw, ch, accent, bord, lw, lh, mg, mg))
    last = "c0"
    pts = []
    if a.handles:
        xs = [0, cw // 2, cw]
        ys = [0, ch // 2, ch]
        for xi, xv in enumerate(xs):
            for yi, yv in enumerate(ys):
                if xi == 1 and yi == 1:
                    continue
                if a.handles == 4 and (xi == 1 or yi == 1):
                    continue
                pts.append((xv, yv))
    boxes = []
    for (xv, yv) in pts:
        x0, y0 = mg + xv - hs // 2, mg + yv - hs // 2
        boxes.append("drawbox=x=%d:y=%d:w=%d:h=%d:color=%s:t=fill:replace=1" % (x0, y0, hs, hs, accent))
        boxes.append("drawbox=x=%d:y=%d:w=%d:h=%d:color=0xFFFFFF:t=fill:replace=1" % (x0 + bord, y0 + bord, hs - 2 * bord, hs - 2 * bord))
    if boxes:
        g.append("[c0]%s[c1]" % ",".join(boxes))
        last = "c1"
    if enter:
        g.append("[%s]fade=t=in:st=0:d=%s:alpha=1[c2]" % (last, f(enter)))
        last = "c2"
        off = even(H * 0.08)
        ex = "p=min(t/%s,1)" % f(enter)
        ypos = "%d+%d*pow(1-min(t/%s,1),3)" % (cy - mg, off, f(enter))
    else:
        ypos = str(cy - mg)
    base_colour = "black@0" if transparent else paper
    g.append("color=c=%s:s=%dx%d:r=%s:d=%s,format=%s[bg]" % (base_colour, W, H, f(fps), f(dur), "rgba" if transparent else "yuv420p"))
    g.append("[bg][%s]overlay=x=%d:y='%s':format=auto,format=%s[out]" % (last, cx - mg, ypos, "yuva444p10le" if transparent else "yuv420p"))

    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-protocol_whitelist", "file",
           "-i", src, "-filter_complex", ";".join(g), "-map", "[out]", "-map", "0:a?", "-t", f(dur), "-r", f(fps)]
    if transparent:
        cmd += ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    cmd += ["-c:a", "copy" if acodec == "aac" else "aac", "-threads", "1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
            "-map_metadata", "-1", out]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sys.stderr.write("selected_card: %dx%d clip -> %dx%d card at %d,%d, %d handles\n" % (iw, ih, cw, ch, cx, cy, len(pts)))
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) == 0:
        if os.path.isfile(out):
            os.remove(out)
        tail = " ".join(r.stderr.strip().splitlines()[-2:])[:300]
        raise Failed("ffmpeg could not render the clip: %s" % (tail or "no message"))
    print("OUTPUT_FILE: " + a.out)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Usage as e:
        sys.stderr.write("selected_card.py: %s\n" % e)
        sys.exit(2)
    except MissingTool as e:
        sys.stderr.write("selected_card.py: %s\n" % e)
        sys.exit(3)
    except Failed as e:
        sys.stderr.write("selected_card.py: %s\n" % e)
        sys.exit(1)
