#!/usr/bin/env python3
"""Check that our new script has the reference's shape.

  python3 check_script_shape.py --breakdown saves/breakdown.json --script work/script.txt [--tolerance 0.15]
          [--receipt saves/shape.json]

The script is plain spoken text: one paragraph per beat, paragraphs separated by a blank line.
Checks: the same number of paragraphs as beats in breakdown.json (pattern.beat_table); the total
words within --tolerance (default 0.15) of the reference's word count (video.word_count); no markup
characters; at most 5000 characters; plain Latin letters only.
The window is 15 percent and this recipe never widens it: a --tolerance above 0.15 is refused (exit 2).
--receipt writes {check, tolerance, words, allowed_min, allowed_max, verdict}, numbers only; the last
step reads it and records the tolerance in verify.json.
Exit 0 pass, 1 does not match (reasons listed), 2 bad input.
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import validate_breakdown  # noqa: E402
from rp_common import Stop, main, normalize, number, read_json, read_text, require_latin, work_root, write_json  # noqa: E402,F401

MAX_CHARS = 5000
MAX_TOLERANCE = 0.15   # this recipe never widens the word window


def allowed_range(target, tol):
    """The fewest and the most words a script may have: within tol of the reference's word count."""
    return math.ceil(target * (1 - tol) - 1e-9), math.floor(target * (1 + tol) + 1e-9)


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


def run(argv):
    ap = argparse.ArgumentParser(prog="check_script_shape.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--breakdown", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--tolerance", default="0.15", help="the word window; at most 0.15 in this recipe")
    ap.add_argument("--receipt", help="write the shape receipt here (numbers only)")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    tol = number(a.tolerance, "--tolerance", 0.01, MAX_TOLERANCE)
    root = work_root(a.workdir)
    bd = validate_breakdown(read_json(root, a.breakdown))
    text = read_text(root, a.script, 200_000).replace("\r\n", "\n")
    require_latin(text)
    problems, paras, total = shape_problems(bd, text, tol)
    lo, hi = allowed_range(bd["video"]["word_count"], tol)
    receipt = {"check": "shape", "tolerance": tol, "words": total, "allowed_min": lo, "allowed_max": hi,
               "verdict": "FAIL" if problems else "PASS"}
    if a.receipt:
        write_json(root, a.receipt, receipt)
    if problems:
        print("SHAPE: FAIL")
        for p in problems:
            print("  " + p)
        return 1
    print("SHAPE: PASS (%d words, %d beats)" % (total, len(paras)))
    return 0


if __name__ == "__main__":
    main(run)
