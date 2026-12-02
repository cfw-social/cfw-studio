#!/usr/bin/env python3
"""usage (from the step work folder):
  python3 scripts/final_gate.py continuity prior/assembled_video.mp4
  python3 scripts/final_gate.py cover prior/assembled_video.mp4 prior/edit_plan.json
  python3 scripts/final_gate.py delivery work/final-scorecard.json work/acceptance.run.json VIDEO.mp4

continuity: the voice must be audible (a real mean volume, not -inf) under every takeover window
            of prior/edit_plan.json and every b-roll beat of prior/beat_list.json.
delivery:   VIDEO.mp4 is 1080x1920 and 20-65 s, and the final scorecard (written by
            `b-qa-gate/check.py --finalize`) agrees with itself, the spec and the file: finalized, verdict PASS,
            counts fail 0 / look 0 / pass = the number of rows, every row PASS (no FAIL row, no unanswered look),
            every check of the spec has a PASS row, and the recorded input hash and size match VIDEO.mp4. A
            scorecard is a record, not proof: this refuses one whose verdict alone was changed, not one that
            someone rewrote together with its file. Exit 1 on any failure.
"""
import hashlib
import json
import os
import subprocess
import sys

MAX_SECONDS = 65


def continuity(out):
    plan = json.load(open("prior/edit_plan.json", encoding="utf-8"))
    windows = [(float(t["start"]), float(t["end"])) for t in plan.get("takeovers", [])]
    if os.path.exists("prior/beat_list.json"):
        windows += [(float(b["start"]), float(b["end"]))
                    for b in json.load(open("prior/beat_list.json", encoding="utf-8"))["beats"] if b["kind"] == "broll"]
    bad = []
    for s, e in sorted(windows):
        r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(s), "-t", str(e - s), "-protocol_whitelist", "file", "-i", out,
                            "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        line = next((l for l in r.stderr.splitlines() if "mean_volume" in l), "MISSING")
        print(f"window {s:.1f}-{e:.1f}s: {line.strip()}")
        if "MISSING" in line or "-inf" in line:
            bad.append((s, e))
    if bad:
        sys.exit("voice silent under takeover windows %s" % (bad,))


def picture_size(video):
    p = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "csv=p=0", video], capture_output=True, text=True)
    try:
        w, h = p.stdout.strip().split(",")
        return int(w), int(h)
    except ValueError:
        return None


def frame_content(video, t):
    """True when the frame is not a flat field. Same thresholds as b-qa-gate cover_ok."""
    size = picture_size(video)
    if not size:
        return None
    w, h = size
    p = subprocess.run(["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-ss", "%.3f" % max(t, 0.0),
                        "-i", video, "-frames:v", "1", "-vf", "format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    buf = p.stdout
    n = w * h
    if len(buf) < n:
        return None
    buf = buf[:n]
    mean = sum(buf) / float(n)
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
    rng = hi - lo
    edge = edges / float(n)
    ok = (rng >= 24 and var >= 150 and edge >= 0.0005) or (rng >= 24 and var >= 2000)
    return {"mean": mean, "ok": ok}


def cover(video, plan_path):
    """Print a cover time that is not a flat colour. Prefer the plan's cover_at when that frame has content."""
    dur = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration",
                          "-of", "csv=p=0", video], capture_output=True, text=True)
    try:
        length = float(dur.stdout.strip())
    except ValueError:
        sys.exit("cover: cannot read the length of the reel")
    try:
        with open(plan_path, encoding="utf-8") as fh:
            plan = json.load(fh)
    except (OSError, ValueError):
        sys.exit("cover: the edit plan is not readable")
    if not isinstance(plan, dict):
        sys.exit("cover: the edit plan is not an object")
    try:
        cover_at = float(plan.get("cover_at", length * 0.4))
    except (TypeError, ValueError):
        sys.exit("cover: cover_at is not a number")
    times = [cover_at, 0.05, 0.4, 1.0]
    for tk in plan.get("takeovers") or []:
        if isinstance(tk, dict):
            try:
                times.append(float(tk["start"]) + 1.0)
            except (KeyError, TypeError, ValueError):
                continue
    seen = []
    for t in times:
        if not 0 <= t < length or any(abs(t - got) < 0.02 for got in seen):
            continue
        seen.append(t)
        st = frame_content(video, t)
        if st and st["ok"] and st["mean"] > 16:
            print("%.3f" % t)
            return
    sys.exit("cover: no finished frame; every candidate is a flat colour")


def delivery(scorecard, spec_path, video):
    """Check the video and the final scorecard together. A scorecard is a record, not proof: this does not stop
    someone who edits it AND the file it describes, but it refuses a card whose verdict alone was changed."""
    fail = []
    out = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", video], capture_output=True, text=True)
    try:
        m = json.loads(out.stdout)
        w, h, d = m["streams"][0]["width"], m["streams"][0]["height"], float(m["format"]["duration"])
    except (ValueError, KeyError, IndexError, TypeError):
        sys.exit("DELIVERY GATE FAILURES:\n  x %s is not a readable video" % video)
    if (w, h) != (1080, 1920):
        fail.append(f"final dims {w}x{h} != 1080x1920")
    if not (20 <= d <= MAX_SECONDS):
        fail.append(f"duration {d:.1f}s outside 20-{MAX_SECONDS}s")
    try:
        with open(scorecard, encoding="utf-8") as fh:
            card = json.load(fh)
        with open(spec_path, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError):
        card, spec = None, None
    if not isinstance(card, dict) or not isinstance(spec, dict):
        fail.append("final scorecard or spec missing or unreadable: run the QA gate and finalize it")
    else:
        fail += scorecard_problems(card, spec, video)
    if fail:
        print("DELIVERY GATE FAILURES:")
        for f in fail:
            print("  x", f)
        raise SystemExit(1)
    print("DELIVERY GATE PASSED")


def scorecard_problems(card, spec, video):
    """Everything the scorecard claims, checked against itself, the spec and the file."""
    bad = []
    rows = card.get("checks")
    if not card.get("finalized"):
        bad.append("scorecard is not finalized: answer the looks with check.py --finalize")
    if card.get("verdict") != "PASS":
        bad.append("QA gate verdict = %s" % card.get("verdict"))
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        return bad + ["the scorecard has no check rows"]
    counts = card.get("counts") if isinstance(card.get("counts"), dict) else {}
    if counts.get("fail") != 0 or counts.get("look") != 0 or counts.get("pass") != len(rows):
        bad.append("the scorecard counts do not match its rows (fail 0, look 0, pass %d expected; got %s)" % (len(rows), counts))
    for r in rows:
        if r.get("status") != "PASS":
            bad.append("row %s is %s, not PASS" % (r.get("id"), r.get("status")))
    ids = [str(r.get("id")) for r in rows]
    for c in spec.get("checks") or []:
        cid = c.get("id")
        if not isinstance(cid, str) or not any(i == cid or i.startswith(cid + ".") for i in ids):
            bad.append("the spec's check %s has no row in the scorecard" % cid)
    digest, size = hashlib.sha256(), 0
    with open(video, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
            size += len(chunk)
    if card.get("input_sha256") != digest.hexdigest() or card.get("input_bytes") != size:
        bad.append("the scorecard was made for a different file than %s (hash or size differs)" % video)
    return bad


if __name__ == "__main__":
    if sys.argv[1:2] == ["continuity"] and len(sys.argv) == 3:
        continuity(sys.argv[2])
    elif sys.argv[1:2] == ["cover"] and len(sys.argv) == 4:
        cover(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["delivery"] and len(sys.argv) == 5:
        delivery(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        sys.exit(__doc__)
