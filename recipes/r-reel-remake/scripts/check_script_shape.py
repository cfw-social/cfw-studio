#!/usr/bin/env python3
"""Check that our new script has the reference's shape.

  python3 check_script_shape.py --breakdown saves/breakdown.json --script work/script.txt [--tolerance 0.15]
          [--tolerance-from prior/shape.json] [--receipt saves/shape.json]
          [--narration-out work/narration.txt] [--hint-out work/hint.txt]

The script is plain spoken text: one paragraph per beat, paragraphs separated by a blank line.
Checks: the same number of paragraphs as beats in breakdown.json (pattern.beat_table); the total
words within --tolerance (default 0.15) of the reference's word count (video.word_count); no markup
characters; at most 5000 characters; plain Latin letters only.
The word window is 15 percent. It may be widened (up to 0.5) in one case only: the order has a
presenter_clip (a recording the person already made fixes the script's words), so a file is in
inputs/presenter_clip/. Without it a --tolerance above 0.15 is refused (exit 2). --receipt writes
{check, tolerance, words, allowed_min, allowed_max, presenter_clip, verdict}, numbers only: step 5
reads it, so a widened window is always visible. --tolerance-from reads the tolerance from that
receipt, so a later step uses the same number without a number typed by hand.
--narration-out writes the paragraphs joined into one line of plain text (what HeyGen reads).
--hint-out writes a short list of the script's longer words (at most 30), the only kind of hint that
helps whisper.cpp; a hint made of whole sentences can stop it after a few words.
Exit 0 pass, 1 does not match (reasons listed), 2 bad input.
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import validate_breakdown  # noqa: E402
from rr_common import (Stop, main, normalize, number, read_json, read_text, require_latin, resolve,  # noqa: E402
                       work_root, write_atomic, write_json)

MAX_CHARS = 5000
BASE_TOLERANCE = 0.15
MAX_TOLERANCE = 0.5


def allowed_range(target, tol):
    """The fewest and the most words a script may have: within tol of the reference's word count."""
    return math.ceil(target * (1 - tol) - 1e-9), math.floor(target * (1 + tol) + 1e-9)


def clip_recorded(root):
    """True when the order has a presenter_clip: a regular file in inputs/presenter_clip/ (no link)."""
    folder = os.path.join(root, "inputs", "presenter_clip")
    if os.path.islink(folder) or not os.path.isdir(folder):
        return False
    return any(os.path.isfile(os.path.join(folder, n)) and not os.path.islink(os.path.join(folder, n))
               for n in os.listdir(folder))


def shape_problems(bd, text, tol):
    """What is wrong with the script's shape (empty when it passes), its paragraphs and its word count."""
    problems = []
    if len(text) > MAX_CHARS:
        problems.append("the script is longer than %d characters" % MAX_CHARS)
    if re.search(r"[\[\]{}<>]", text) or re.search(r"(?m)^\s*(#|[-*]\s)", text):
        problems.append("the script must be plain spoken text: no brackets, tags, headings or bullet marks")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    beats = bd["pattern"]["beat_table"]
    total = sum(len(normalize(p)) for p in paras)
    if len(paras) != len(beats):
        problems.append("the script has %d paragraphs; the reference has %d beats (%s)"
                        % (len(paras), len(beats), ", ".join(b["beat"] for b in beats)))
    if total == 0:
        problems.append("the script has no words")
    else:
        target = bd["video"]["word_count"]
        if abs(total - target) > tol * target:
            lo, hi = allowed_range(target, tol)
            problems.append("the script has %d words; aim for %d, give or take %d%% (%d to %d)"
                            % (total, target, round(tol * 100), lo, hi))
    return problems, paras, total


def receipt_for(bd, total, tol, clip, verdict):
    lo, hi = allowed_range(bd["video"]["word_count"], tol)
    return {"check": "shape", "tolerance": tol, "words": total, "allowed_min": lo, "allowed_max": hi,
            "presenter_clip": bool(clip), "verdict": verdict}


def run(argv):
    ap = argparse.ArgumentParser(prog="check_script_shape.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--breakdown", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--narration-out")
    ap.add_argument("--hint-out", help="write a short word list (the script's longer words) here, as a hint for b-audio")
    ap.add_argument("--tolerance", default=None, help="the word window, default 0.15; above 0.15 only with a presenter_clip")
    ap.add_argument("--tolerance-from", help="read the tolerance from a shape receipt (saves/shape.json of step 1)")
    ap.add_argument("--receipt", help="write the shape receipt here (numbers only)")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    if a.tolerance is not None and a.tolerance_from:
        raise Stop("give --tolerance or --tolerance-from, not both")
    if a.tolerance_from:
        got = read_json(root, a.tolerance_from, 20_000)
        if not isinstance(got, dict) or got.get("check") != "shape" or isinstance(got.get("tolerance"), bool):
            raise Stop("--tolerance-from is not a shape receipt")
        tol = number(got.get("tolerance"), "the receipt's tolerance", 0.01, MAX_TOLERANCE)
    else:
        tol = number(BASE_TOLERANCE if a.tolerance is None else a.tolerance, "--tolerance", 0.01, MAX_TOLERANCE)
    clip = clip_recorded(root)
    if tol > BASE_TOLERANCE and not clip:
        raise Stop("a word window above 15 percent is allowed only when the order has a presenter_clip (a file in inputs/presenter_clip/)")
    bd = validate_breakdown(read_json(root, a.breakdown))
    text = read_text(root, a.script, 200_000).replace("\r\n", "\n")
    require_latin(text)
    problems, paras, total = shape_problems(bd, text, tol)
    if problems:
        print("SHAPE: FAIL")
        for p in problems:
            print("  " + p)
        if a.receipt:
            write_json(root, a.receipt, receipt_for(bd, total, tol, clip, "FAIL"))
        return 1
    if a.receipt:
        write_json(root, a.receipt, receipt_for(bd, total, tol, clip, "PASS"))
    if a.narration_out:
        if resolve(root, a.narration_out) == resolve(root, a.script):
            raise Stop("--narration-out must not be the script file")
        write_atomic(root, a.narration_out, (" ".join(" ".join(p.split()) for p in paras) + "\n").encode("utf-8"))
    if a.hint_out:
        seen, words = set(), []
        for w in re.findall(r"[^\W\d_][\w'-]*", text):   # words as written (names keep their capitals)
            if len(w) >= 6 and w.casefold() not in seen:
                seen.add(w.casefold())
                words.append(w)
        taken = [resolve(root, a.script)] + ([resolve(root, a.narration_out)] if a.narration_out else [])
        if resolve(root, a.hint_out) in taken:
            raise Stop("--hint-out must be its own file")
        write_atomic(root, a.hint_out, (", ".join(words[:30]) + ".\n").encode("utf-8"))
    print("SHAPE: PASS (%d words, %d beats)" % (total, len(paras)))
    return 0


if __name__ == "__main__":
    main(run)
