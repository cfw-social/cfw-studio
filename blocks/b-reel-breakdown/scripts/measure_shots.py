#!/usr/bin/env python3
"""Measure the shots of a reference reel: cuts, motion, speech counts, three frames per shot, a storyboard.

  python3 measure_shots.py --input-dir inputs/reference_reel --words ref/words.json --outdir work
         [--scene-threshold 0.30] [--soft-threshold 0.18] [--frame-width 540] [--tile-width 180]

Hard cuts come from ffmpeg scene detection at the scene threshold. Soft cuts (a dissolve or a fast
move) come from the same detection at the lower soft threshold, and are kept only when they are more
than 0.4 s from every hard cut. A cut within 0.25 s of the one before is dropped, and cuts in the
first and last 0.2 s are ignored. Every shot is at least 0.25 s long, the first one too. The shots run
from 0 to the end with no gap.

Per shot it measures the motion (how much the picture changes from frame to frame), and counts the
spoken words and the share of the shot that is speech. It writes three frames per shot to
OUTDIR/frames/ (first 0.05 s in, the middle, and last 0.15 s before the end, because the very last frame
often already shows the next shot) and a storyboard of the mid frames to OUTDIR/storyboard.jpg.
OUTDIR/shots.json holds numbers and frame paths only: no word of the transcript is copied into it.
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brb_common import (Stop, main, need_tools, number, probe, rel, resolve, run as run_tool,  # noqa: E402
                       single_video, temp_in, timed_words, work_root, write_json)

MIN_WORDS = 15
MIN_SHOT_S = 0.25
EDGE_S = 0.2
SOFT_APART_S = 0.4
MAX_SHOTS = 400
STATIC_BELOW = 1.5
COLUMNS = 6


def cut_times(video, threshold):
    vf = "scale=320:-2,select='gt(scene,%.3f)',showinfo" % threshold
    p = run_tool(["ffmpeg", "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", video,
                  "-an", "-vf", vf, "-f", "null", "-"], 900)
    if p.returncode != 0:
        raise Stop("scene detection failed", 1)
    return sorted({round(float(m), 3) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", p.stderr)})


def choose_cuts(hard, soft, duration):
    """Hard cuts plus the soft cuts that are clear of them, with the edge and spacing rules applied."""
    keep = list(hard) + [s for s in soft if all(abs(s - h) > SOFT_APART_S for h in hard)]
    out = []
    for t in sorted(keep):
        if t < EDGE_S or t > duration - EDGE_S:
            continue
        if t - (out[-1] if out else 0.0) < MIN_SHOT_S:      # the first shot is held to the minimum too
            continue
        out.append(t)
    if out and duration - out[-1] < MIN_SHOT_S:
        out.pop()
    return out


def motion_samples(video):
    """[(time, mean luma difference)] for every frame after the first, in one ffmpeg pass."""
    vf = "scale=160:-2,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-"
    p = run_tool(["ffmpeg", "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", video,
                  "-an", "-vf", vf, "-f", "null", "-"], 900)
    if p.returncode != 0:
        raise Stop("motion measurement failed", 1)
    out, t = [], None
    for line in p.stdout.splitlines():
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"YAVG=([0-9.]+)", line)
        if m and t is not None:
            out.append((t, float(m.group(1))))
            t = None
    return out


def shot_motion(samples, start, end, frame_s):
    """Mean and max difference inside a shot. Start and end are the raw cut times, not the rounded ones.
    The first frame of a shot is skipped (it only shows the cut), and so is any sample within half a frame
    of the end, where the next cut can show up."""
    vals = [v for t, v in samples if start + frame_s * 1.5 <= t < end - frame_s * 0.5]
    if not vals:
        return 0.0, 0.0
    return sum(vals) / len(vals), max(vals)


def speech_in(words, start, end):
    count, covered = 0, 0.0
    for w in words:
        if start <= w["start"] < end:
            count += 1
        covered += max(0.0, min(w["end"], end) - max(w["start"], start))
    return count, min(1.0, covered / (end - start))


def video_length(video, fallback):
    """Length of the picture track, which can be shorter than the file when the sound runs on."""
    p = run_tool(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
                  "-show_entries", "stream=duration", "-of", "csv=p=0", "-i", video], 120)
    try:
        v = float(p.stdout.strip().split()[0])
    except (ValueError, IndexError):
        return fallback
    return v if math.isfinite(v) and 0 < v <= fallback else fallback


def has_drawtext():
    p = run_tool(["ffmpeg", "-hide_banner", "-nostdin", "-filter_complex",
                  "color=c=black:s=64x64:d=0.1,drawtext=text='S01 0.0s':fontcolor=white:fontsize=12:box=1",
                  "-frames:v", "1", "-f", "null", "-"], 60)
    return p.returncode == 0


def frame_times(start, end, picture_s):
    """When to grab the first, middle and last frame of a shot. All three stay inside the picture track:
    the last frame is 0.15 s before the end, since the final frame often shows the next shot."""
    limit = max(0.0, picture_s - 0.05)
    first = min(start + 0.05, end - 0.01)
    return [max(0.0, min(t, limit)) for t in (first, (start + end) / 2.0, max(first, end - 0.15))]


def make_frames(root, video, shots, picture_s, outdir, width, tile_width, labels):
    """Three frames per shot, plus one numbered tile of the mid frame for the storyboard."""
    folder = resolve(root, os.path.join(outdir, "frames"))
    os.makedirs(folder, exist_ok=True)
    resolve(root, rel(root, folder), kind="dir")
    for n, s in enumerate(shots, 1):
        times = frame_times(s["start_s"], s["end_s"], picture_s)
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
        for t in times:
            cmd += ["-ss", "%.3f" % max(0.0, t), "-protocol_whitelist", "file", "-i", video]
        names = [os.path.join(outdir, "frames", "%s_%s.jpg" % (s["id"], k)) for k in ("first", "mid", "last")]
        tile = os.path.join(outdir, "frames", "tile_%03d.jpg" % n)
        paths, tmps = [], []
        try:
            for i, name in enumerate(names):
                target, tmp = temp_in(root, name, ".jpg")
                paths.append(target)
                tmps.append(tmp)
                cmd += ["-map", "%d:v:0" % i, "-frames:v", "1", "-vf", "scale=%d:-2,format=yuvj420p" % width, "-q:v", "4",
                        "-f", "image2", "-update", "1", tmp]
            ttarget, ttmp = temp_in(root, tile, ".jpg")
            paths.append(ttarget)
            tmps.append(ttmp)
            vf = "scale=%d:-2,format=yuvj420p" % tile_width
            if labels:
                vf += ",drawtext=text='%s %.1fs':fontcolor=white:fontsize=14:box=1:boxcolor=black@0.6:x=4:y=4" \
                    % (s["id"], s["start_s"])
            cmd += ["-map", "1:v:0", "-frames:v", "1", "-vf", vf, "-q:v", "5", "-f", "image2", "-update", "1", ttmp]
            p = run_tool(cmd, 300)
            if p.returncode != 0 or any(not os.path.exists(t) or os.path.getsize(t) < 100 for t in tmps):
                raise Stop("could not extract the frames of shot %s" % s["id"], 1)
            for tmp, target in zip(tmps, paths):
                os.replace(tmp, target)
        finally:
            for tmp in tmps:
                if os.path.exists(tmp):
                    os.remove(tmp)
        s["frames"] = {k: rel(root, p) for k, p in zip(("first", "mid", "last"), paths[:3])}


def make_storyboard(root, outdir, count):
    columns = min(COLUMNS, count)
    rows = int(math.ceil(count / float(COLUMNS)))
    pattern = resolve(root, os.path.join(outdir, "frames", "tile_%03d.jpg"))
    target, tmp = temp_in(root, os.path.join(outdir, "storyboard.jpg"), ".jpg")
    try:
        p = run_tool(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", "1", "-start_number", "1",
                      "-protocol_whitelist", "file", "-i", pattern, "-vf", "tile=%dx%d:padding=2:color=black,format=yuvj420p" % (columns, rows),
                      "-frames:v", "1", "-q:v", "5", "-f", "image2", "-update", "1", tmp], 300)
        if p.returncode != 0 or not os.path.exists(tmp) or os.path.getsize(tmp) < 100:
            raise Stop("could not make the storyboard", 1)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return target


def run(argv):
    ap = argparse.ArgumentParser(prog="measure_shots.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--input-dir", required=True, help="folder holding the one reference video")
    ap.add_argument("--words", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--scene-threshold", default="0.30")
    ap.add_argument("--soft-threshold", default="0.18")
    ap.add_argument("--frame-width", default="540")
    ap.add_argument("--tile-width", default="180")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    thr = number(a.scene_threshold, "--scene-threshold", 0.05, 0.9)
    soft = number(a.soft_threshold, "--soft-threshold", 0.05, 0.9)
    if soft >= thr:
        raise Stop("--soft-threshold must be lower than --scene-threshold")
    width = int(number(a.frame_width, "--frame-width", 64, 1080))
    tile_width = int(number(a.tile_width, "--tile-width", 64, 540))
    root = work_root(a.workdir)
    need_tools("ffmpeg", "ffprobe")
    video = single_video(root, a.input_dir)
    outdir = a.outdir
    shots_path = resolve(root, os.path.join(outdir, "shots.json"))
    story = resolve(root, os.path.join(outdir, "storyboard.jpg"))
    resolve(root, os.path.join(outdir, "frames"))
    if os.path.abspath(shots_path) in (os.path.abspath(video), os.path.abspath(resolve(root, a.words))):
        raise Stop("--outdir must not hold an input file")
    words = timed_words(root, a.words)
    if len(words) < MIN_WORDS:
        raise Stop("fewer than %d words in the transcript; the reel may be music only" % MIN_WORDS, 1)
    info = probe(video)
    if not info["has_video"] or info["width"] <= 0 or info["height"] <= 0:
        raise Stop("the reference has no picture", 1)
    dur = info["duration"]
    cuts = choose_cuts(cut_times(video, thr), cut_times(video, soft), dur)
    if len(cuts) + 1 > MAX_SHOTS:
        raise Stop("too many cuts (%d shots; at most %d)" % (len(cuts) + 1, MAX_SHOTS), 1)
    edges = [0.0] + cuts + [dur]
    fps = info["fps"] or 30.0
    samples = motion_samples(video)
    shots = []
    for i in range(len(edges) - 1):
        a_s, b_s = edges[i], edges[i + 1]
        mean, peak = shot_motion(samples, a_s, b_s, 1.0 / fps)
        count, share = speech_in(words, a_s, b_s)
        ra, rb = round(a_s, 2), round(b_s, 2)
        shots.append({"id": "S%02d" % (i + 1), "start_s": ra, "end_s": rb, "len_s": round(rb - ra, 2), "motion_mean": round(mean, 3), "motion_max": round(peak, 3),
                      "static": mean < STATIC_BELOW, "speech_words": count, "speech_share": round(share, 2)})
    labels = has_drawtext()
    make_frames(root, video, shots, video_length(video, dur), outdir, width, tile_width, labels)
    make_storyboard(root, outdir, len(shots))
    span = words[-1]["end"] - words[0]["start"]
    if span <= 0:
        raise Stop("the word times have no length", 1)
    doc = {"shots_version": 1, "duration_s": round(dur, 2), "width": info["width"], "height": info["height"],
           "fps": round(fps, 2), "scene_threshold": round(thr, 2), "soft_threshold": round(soft, 2),
           "cut_count": len(cuts), "cuts_per_10s": round(len(cuts) / dur * 10.0, 2),
           "mean_shot_s": round(dur / (len(cuts) + 1), 2), "word_count": len(words),
           "wpm": round(len(words) / (span / 60.0), 2), "speech_span_share": round(min(1.0, span / dur), 2),
           "shots": shots}
    write_json(root, rel(root, shots_path), doc)
    print("SHOTS: %d shots in %.1f s, %d cuts, storyboard at %s -> %s"
          % (len(shots), dur, len(cuts), rel(root, story), rel(root, shots_path)))
    if not labels:
        print("note: this ffmpeg has no drawtext, so the storyboard tiles carry no labels")
    return 0


if __name__ == "__main__":
    main(run)
