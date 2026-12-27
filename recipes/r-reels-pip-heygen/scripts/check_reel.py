#!/usr/bin/env python3
"""Small checks on a video of this recipe, and the time of its cover frame. Needs ffmpeg and ffprobe. Writes nothing.

  python3 check_reel.py duration --video F --expect SECONDS [--tol 0.15]
  python3 check_reel.py range    --video F --min SECONDS --max SECONDS
  python3 check_reel.py frames   --video F [--floor 16]
  python3 check_reel.py voice    --video F --beats prior/beat_list.json
  python3 check_reel.py hook-cover --video F --beats prior/beat_list.json

range     the video's length is from --min to --max seconds.
duration  the video's length is within --tol seconds of --expect.
frames    the first frame, the last frame and six sampled frames (5, 20, 40, 60, 80, 95 percent)
          each have a mean brightness above --floor (0 to 255); a black frame fails. The first frame must
          also show something: a frame of one flat colour (cream, white, black) fails (frame_detail.py).
hook-cover  prints one time, in seconds, for the cover: the opening hook once its lines are drawn. When that
          frame is empty it tries the same card earlier, the planned cover_at, then the later cards.
          Exit 1 when every frame tried is empty.
voice     the audio has a real mean volume (above -70 dB, not silence) under every beat of the beat list, so the
          voice bed runs unbroken under the whole reel.
Exit 0 passed, 1 a check failed (the reason is printed), 2 bad arguments or an unreadable file.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frame_detail  # noqa: E402  (the empty-frame rule, the same as b-qa-gate's)


HOOK_OFFSETS = (1.2, 0.4, 0.05)   # seconds into the hook; its last line has settled by 1.15 s
EMPTY_PCT = 0.1   # the first frame only: a typing card opens with one short line, about 0.3 percent (r-reels-faceless uses 0.1 too)
SILENT_DB = -70.0   # digital silence measures about -91 dB; speech at the bed level is near -16 dB


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def length(video):
    p = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration", "-of", "csv=p=0", video])
    try:
        return float(p.stdout.strip())
    except ValueError:
        raise SystemExit("check_reel.py: cannot read the length of %s" % video)


def luma(video, t):
    p = run(["ffmpeg", "-hide_banner", "-protocol_whitelist", "file", "-ss", "%.3f" % max(t, 0.0), "-i", video, "-frames:v", "1",
             "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"])
    m = re.search(r"YAVG=([0-9.]+)", p.stderr + p.stdout)
    return float(m.group(1)) if m else None


def cmd_duration(a):
    got = length(a.video)
    if abs(got - a.expect) > a.tol:
        print("FAIL: length %.2f s, expected %.2f s (tolerance %.2f)" % (got, a.expect, a.tol))
        return 1
    print("length OK: %.2f s" % got)
    return 0


def cmd_range(a):
    got = length(a.video)
    if not a.min <= got <= a.max:
        print("FAIL: length %.2f s, outside %.1f to %.1f s" % (got, a.min, a.max))
        return 1
    print("length OK: %.2f s" % got)
    return 0


def cmd_frames(a):
    d = length(a.video)
    points = [("first", 0.0)] + [("%d%%" % p, d * p / 100.0) for p in (5, 20, 40, 60, 80, 95)] + [("last", d - 0.1)]
    bad = []
    for name, t in points:
        y = luma(a.video, t)
        if y is None or y <= a.floor:
            bad.append("%s frame (t=%.1fs) brightness %s" % (name, t, "unreadable" if y is None else "%.1f" % y))
    if bad:
        print("FAIL: black or unreadable: " + "; ".join(bad))
        return 1
    opening = frame_detail.measure(a.video, 0.0)
    if opening is None:
        print("FAIL: black or unreadable: first frame")
        return 1
    if opening["detail"] * 100 < EMPTY_PCT:
        print("FAIL: the first frame is nearly one flat colour: %.2f%% of its pixels differ clearly from the rest, need %g%%"
              % (opening["detail"] * 100, EMPTY_PCT))
        return 1
    print("frames OK: %d sampled, all above %g; the first frame has content (%.2f%% detail)"
          % (len(points), a.floor, opening["detail"] * 100))
    return 0


def seconds(value):
    """A finite number of seconds, or None."""
    return float(value) if type(value) in (int, float) and math.isfinite(value) else None


def cover_times(doc, dur):
    """Seconds to try for the cover, best first: the opening hook once its lines have settled, then the same card
    earlier, then the planned cover_at (40 percent of the reel without one), then the middle of each card."""
    beats = []
    for b in doc["beats"]:
        start, end = (seconds(b.get("start")), seconds(b.get("end"))) if isinstance(b, dict) else (None, None)
        if start is not None and end is not None:
            scene = b.get("scene") if isinstance(b.get("scene"), dict) else {}
            beats.append((start, end, b.get("kind") == "graphics", str(scene.get("type") or "").strip().lower()))
    beats.sort()
    cards = [b for b in beats if b[2] and b[3] != "plain"]
    hook = next((b for b in cards if b[3] == "hook"), cards[0] if cards else None)
    times = []
    if hook:
        times += [hook[0] + off for off in HOOK_OFFSETS if hook[0] + off < hook[1]]
    times.append(seconds(doc.get("cover_at")) or dur * 0.4)
    return times + [(start + end) / 2.0 for start, end, _, _ in cards]


def cmd_hook_cover(a):
    d = length(a.video)
    try:
        with open(a.beats, encoding="utf-8") as fh:
            doc = json.load(fh)
        if not isinstance(doc["beats"], list) or not doc["beats"]:
            raise ValueError("no beats")
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("check_reel.py: %s is not a beat list" % a.beats)
    for t in cover_times(doc, d):
        if 0 <= t < d:
            got = frame_detail.measure(a.video, t)
            if got and got["ok"] and got["mean"] > a.floor:
                print("%.3f" % t)
                return 0
    sys.stderr.write("FAIL: no cover: every frame tried is one flat colour, or too dark\n")
    return 1


def cmd_voice(a):
    try:
        with open(a.beats, encoding="utf-8") as fh:
            beats = json.load(fh)["beats"]
        windows = sorted((float(b["start"]), float(b["end"])) for b in beats)
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("check_reel.py: %s is not a beat list" % a.beats)
    bad = []
    for s, e in windows:
        p = run(["ffmpeg", "-hide_banner", "-protocol_whitelist", "file", "-ss", "%.3f" % s, "-t", "%.3f" % (e - s), "-i", a.video,
                 "-af", "volumedetect", "-f", "null", "-"])
        m = re.search(r"mean_volume: (-?[0-9.]+|-inf) dB", p.stderr)
        if not m or m.group(1) == "-inf" or float(m.group(1)) < SILENT_DB:
            bad.append("%.1f-%.1f" % (s, e))
    if bad:
        print("FAIL: the voice is silent under beat(s) %s" % ", ".join(bad))
        return 1
    print("voice OK under %d beats" % len(windows))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("duration"); d.add_argument("--video", required=True)
    d.add_argument("--expect", required=True, type=float); d.add_argument("--tol", type=float, default=0.15)
    r = sub.add_parser("range"); r.add_argument("--video", required=True)
    r.add_argument("--min", required=True, type=float); r.add_argument("--max", required=True, type=float)
    f = sub.add_parser("frames"); f.add_argument("--video", required=True); f.add_argument("--floor", type=float, default=16.0)
    v = sub.add_parser("voice"); v.add_argument("--video", required=True); v.add_argument("--beats", required=True)
    h = sub.add_parser("hook-cover"); h.add_argument("--video", required=True); h.add_argument("--beats", required=True)
    h.add_argument("--floor", type=float, default=16.0)
    a = p.parse_args(argv)
    try:
        return {"duration": cmd_duration, "range": cmd_range, "frames": cmd_frames, "voice": cmd_voice,
                "hook-cover": cmd_hook_cover}[a.cmd](a)
    except SystemExit as e:
        if isinstance(e.code, str):
            sys.stderr.write(e.code + "\n")
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
