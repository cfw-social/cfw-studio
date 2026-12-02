#!/usr/bin/env python3
"""Three small checks on a video of this recipe. Needs ffmpeg and ffprobe. Writes nothing.

  python3 check_reel.py duration --video F --expect SECONDS [--tol 0.15]
  python3 check_reel.py range    --video F --min SECONDS --max SECONDS
  python3 check_reel.py frames   --video F [--floor 16]
  python3 check_reel.py voice    --video F --beats prior/beat_list.json
  python3 check_reel.py hook-cover --video F --beats prior/beat_list.json

range     the video's length is from --min to --max seconds.
duration  the video's length is within --tol seconds of --expect.
frames    the first frame, the last frame and six sampled frames (5, 20, 40, 60, 80, 95 percent)
          each have a mean brightness above --floor (0 to 255) and are not a flat field.
          A black, white, cream or any other single-colour frame fails.
hook-cover  prints one time, in seconds, of the finished opening hook (type already drawn on the
          brand background). A flat frame is never chosen. Exit 1 when every candidate is flat.
voice     the audio has a real mean volume (above -70 dB, not silence) under every beat of the beat list, so the
          voice bed runs unbroken under the whole reel.
Exit 0 passed, 1 a check failed (the reason is printed), 2 bad arguments or an unreadable file.
"""
import argparse
import json
import re
import subprocess
import sys


SILENT_DB = -70.0   # digital silence measures about -91 dB; speech at the bed level is near -16 dB


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def length(video):
    p = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration", "-of", "csv=p=0", video])
    try:
        return float(p.stdout.strip())
    except ValueError:
        raise SystemExit("check_reel.py: cannot read the length of %s" % video)


def picture_size(video):
    p = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0", video])
    try:
        w, h = p.stdout.strip().split(",")
        return int(w), int(h)
    except ValueError:
        return None


def frame_content(video, t):
    """mean, range, variance, edge fraction of one gray frame. None when the frame cannot be read.

    Same content rule as b-qa-gate cover_ok: a flat field of any colour fails; a hook
    (edges on a filled background, or a large contrasting block) passes.
    """
    size = picture_size(video)
    if not size:
        return None
    w, h = size
    p = subprocess.run(["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-ss", "%.3f" % max(t, 0.0), "-i", video,
                        "-frames:v", "1", "-vf", "format=gray", "-f", "rawvideo", "-"], capture_output=True)
    buf = p.stdout
    n = w * h
    if len(buf) < n:
        return None
    buf = buf[:n]
    total = sum(buf)
    mean = total / float(n)
    lo, hi = min(buf), max(buf)
    var = sum((px - mean) ** 2 for px in buf) / float(n)
    edges = 0
    for y in range(h):
        row = y * w
        prev = buf[row]
        for x in range(1, w):
            cur = buf[row + x]
            if abs(cur - prev) >= 16:
                edges += 1
            prev = cur
    edge = edges / float(n)
    rng = hi - lo
    ok = (rng >= 24 and var >= 150 and edge >= 0.0005) or (rng >= 24 and var >= 2000)
    return {"mean": mean, "range": rng, "variance": var, "edge": edge, "ok": ok}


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
    points = [("first", 0.0)] + [("%d%%" % p, d * p / 100.0) for p in (5, 20, 40, 60, 80, 95)] + [("last", max(0.0, d - 0.1))]
    bad = []
    for name, t in points:
        st = frame_content(a.video, t)
        if st is None:
            bad.append("%s frame (t=%.1fs) unreadable" % (name, t))
        elif st["mean"] <= a.floor or not st["ok"]:
            kind = "flat" if st["ok"] is False else "dark"
            if st["mean"] <= a.floor and not st["ok"]:
                kind = "flat or black"
            elif st["mean"] <= a.floor:
                kind = "black"
            bad.append("%s frame (t=%.1fs) %s, brightness %.1f, range %d" % (name, t, kind, st["mean"], st["range"]))
    if bad:
        print("FAIL: blank frame: " + "; ".join(bad))
        return 1
    print("frames OK: %d sampled, all above %g and not a flat colour" % (len(points), a.floor))
    return 0


def _beat_span(beat):
    try:
        return float(beat["start"]), float(beat["end"])
    except (KeyError, TypeError, ValueError):
        return None


def hook_times(beats, dur):
    """Candidate times, earliest finished hook first. Later graphics beats are only a fallback."""
    ordered = []
    for beat in beats:
        span = _beat_span(beat) if isinstance(beat, dict) else None
        if span:
            ordered.append((span[0], span[1], beat))
    ordered.sort()
    hook = None
    for start, end, beat in ordered:
        scene = beat.get("scene") if isinstance(beat.get("scene"), dict) else {}
        if str(scene.get("type") or "").strip().lower() == "hook":
            hook = (start, end)
            break
    if hook is None:
        for start, end, beat in ordered:
            if beat.get("kind") == "graphics":
                hook = (start, end)
                break
    times = []

    def add(t):
        if 0 <= t < dur and all(abs(t - got) > 0.02 for got in times):
            times.append(t)

    if hook:
        start, end = hook
        for off in (0.05, 0.4, 1.0):
            t = start + off
            if start <= t < end:
                add(t)
    else:
        add(min(0.05, max(0.0, dur - 0.05)))
    for start, end, beat in ordered:
        if beat.get("kind") != "graphics":
            continue
        mid = start + (end - start) / 2.0
        if mid >= 1.0:
            add(mid)
    return times


def cmd_hook_cover(a):
    d = length(a.video)
    try:
        with open(a.beats, encoding="utf-8") as fh:
            doc = json.load(fh)
        beats = doc["beats"] if isinstance(doc, dict) else doc
        if not isinstance(beats, list) or not beats:
            raise ValueError("no beats")
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("check_reel.py: %s is not a beat list" % a.beats)
    for t in hook_times(beats, d):
        st = frame_content(a.video, t)
        if st and st["ok"] and st["mean"] > a.floor:
            print("%.3f" % t)
            return 0
    print("FAIL: no finished hook frame; every candidate is flat or black")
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
