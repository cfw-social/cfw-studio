"""Is one frame of a video empty? The cover rule of b-qa-gate, for the scripts in this folder.

This is a copy of the measure in blocks/b-qa-gate/check.py (`detail`, `cover_ok` and `detail_ok`, with their
default numbers), so a script here and the gate never disagree about an empty frame. Change the block first, then
the copies. The recipes r-reels-pip, r-reels-pip-heygen, r-reels-spotlight and r-reels-spotlight-heygen hold the
same file. A test in each compares it with the block.

A frame has content when both parts hold:
  bright   its mean brightness is above 48, or it is a dark card with a bright element
  detail   at least 0.3 percent of its pixels have a red, green or blue value more than 96 levels from that
           channel's median. A frame of one flat colour (cream, white, grey, black) has none.

Python standard library and ffmpeg only. Not a command.
"""
import collections
import subprocess

DETAIL_DELTA = 96
MIN_DETAIL_PCT = 0.3
BRIGHT_MEAN, MIN_MEAN, MIN_RANGE, MIN_BRIGHT_PCT = 48, 8, 128, 2.0


def _frame_bytes(video, t, pix):
    p = subprocess.run(["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-ss", "%.3f" % max(t, 0.0), "-i", video,
                        "-frames:v", "1", "-vf", "format=" + pix, "-f", "rawvideo", "-"], capture_output=True)
    return p.stdout if p.returncode == 0 else b""


def _median(hist, n):
    seen = 0
    for k in sorted(hist):
        seen += hist[k]
        if seen * 2 >= n:
            return k
    return 0


def detail(rgb):
    """Share (0 to 1) of an rgb24 frame's pixels that differ clearly from the rest of the frame."""
    n = len(rgb) // 3
    if n == 0:
        return 0.0
    masks = []
    for c in range(3):
        plane = rgb[c::3]
        mid = _median(collections.Counter(plane), n)
        masks.append(int.from_bytes(plane.translate(bytes(1 if abs(v - mid) > DETAIL_DELTA else 0 for v in range(256))), "big"))
    return bin(masks[0] | masks[1] | masks[2]).count("1") / n


def measure(video, t):
    """{"mean", "range", "bright", "detail", "flat", "ok"} of the frame at t seconds, or None when it cannot be read.
    `flat` is the detail part alone (nearly one flat colour). `ok` is the whole cover rule."""
    grey, rgb = _frame_bytes(video, t, "gray"), _frame_bytes(video, t, "rgb24")
    if not grey or not rgb:
        return None
    hist, n = collections.Counter(grey), len(grey)
    mean = sum(k * v for k, v in hist.items()) / n
    rng = max(hist) - min(hist)
    bright = sum(v for k, v in hist.items() if k >= 128) / n
    share = detail(rgb)
    flat = share * 100 < MIN_DETAIL_PCT
    lit = mean > BRIGHT_MEAN or (mean >= MIN_MEAN and rng >= MIN_RANGE and bright * 100 >= MIN_BRIGHT_PCT)
    return {"mean": mean, "range": rng, "bright": bright, "detail": share, "flat": flat, "ok": lit and not flat}
