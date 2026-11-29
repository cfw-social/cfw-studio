#!/usr/bin/env python3
"""The last check before the quality gate: every earlier save is there and passes its own check.

  python3 verify_outputs.py [--out saves/verify.json] [--prior prior] [--effects-dir DIR]

It reads the earlier steps' saves from prior/ (named by save id, so prior/breakdown.json) and checks:
  every save exists and is not empty (the thirteen files in SAVES);
  breakdown.json and remake_plan.json pass their schemas, and the plan passes this recipe's checks;
  the script has the reference's shape (check_script_shape.py), with the word window recorded in
  shape.json: 15 percent, or wider (up to 50 percent) only when that receipt says the order had a presenter_clip;
  the overlap and clean-up receipts say PASS, the overlap receipt's limit is exactly 6, and the ref folder, the frames, the storyboard and the
  looks list are gone;
  the capture receipt is one this recipe wrote (a failed or partial capture is a warning, not a FAIL);
  the narration has a picture and a sound track at 1080x1920 and 30 fps, and its words file is a list of
  timed words in order;
  the reel has a picture and a sound track at 1080x1920, runs as long as the narration give or take one
  second, and the build receipt says every visual was built.
It writes the result to --out (numbers and ids only), including the word window used (shape_tolerance)
and the overlap limit (overlap_limit), so a widened check is visible. Exit 0 pass, 1 fail, 2 bad input.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_plan  # noqa: E402
import check_script_shape  # noqa: E402
from breakdown_schema import validate_breakdown  # noqa: E402
from cleanup_reference import GONE, REF_NAME, left_behind  # noqa: E402
from plan_schema import validate_plan  # noqa: E402
from rr_common import Stop, main, need_tools, probe, read_json, read_text, rel, resolve, work_root, write_json  # noqa: E402

SAVES = ("breakdown.json", "breakdown_report.md", "script.md", "overlap.json", "shape.json", "cleanup.json", "remake_plan.json",
         "plan.md", "captures.json", "narration.mp4", "narration_words.json", "reel.mp4", "comp_receipt.json")
CAPTURE_STATUS = ("none", "done", "partial", "failed")
LENGTH_SLACK_S = 1.0
OVERLAP_LIMIT = 6   # the run of shared words check_overlap.py refuses; no other limit is accepted


MAX_SAME_START = 5   # more words than this with one start time: the speech tool lost the timing


def words_ok(words):
    """Timed words in order, and not collapsed: the speech tool with a hint list once gave 14 words one start time."""
    last = -1.0
    same = 0
    if not isinstance(words, list) or len(words) < 3:
        return False
    for w in words:
        if not isinstance(w, dict) or not isinstance(w.get("text"), str) or not isinstance(w.get("start"), (int, float)) \
                or not isinstance(w.get("end"), (int, float)) or w["start"] < last or w["end"] < w["start"]:
            return False
        same = same + 1 if w["start"] == last else 1
        if same > MAX_SAME_START:
            return False
        last = w["start"]
    return True


def shape_receipt_tolerance(got):
    """The word window a shape receipt records. 15 percent, or up to 50 percent only with a presenter_clip."""
    if not isinstance(got, dict) or got.get("check") != "shape":
        raise Stop("shape.json is not a shape receipt")
    tol = got.get("tolerance")
    if isinstance(tol, bool) or not isinstance(tol, (int, float)) or not 0.01 <= tol <= check_script_shape.MAX_TOLERANCE:
        raise Stop("shape.json holds a word window that is not from 0.01 to 0.5")
    if tol > check_script_shape.BASE_TOLERANCE and got.get("presenter_clip") is not True:
        raise Stop("shape.json widens the word window to %s, which is allowed only when the order has a presenter_clip" % tol)
    return float(tol)


def run(argv):
    ap = argparse.ArgumentParser(prog="verify_outputs.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="saves/verify.json")
    ap.add_argument("--prior", default="prior")
    ap.add_argument("--effects-dir", default=check_plan.DEFAULT_EFFECTS)
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    out = resolve(root, a.out)
    rows, notes = [], []
    facts = {}

    def record(name, ok, why=""):
        rows.append({"id": name, "status": "PASS" if ok else "FAIL"})
        if not ok:
            notes.append("%s: %s" % (name, why))

    def at(name):
        return os.path.join(a.prior, name)

    present = True
    for name in SAVES:
        p = resolve(root, at(name))
        ok = os.path.isfile(p) and os.path.getsize(p) > 0
        present = present and ok
        record("save_" + name, ok, "missing or empty")
    plan = bd = None
    if present:
        try:
            bd = validate_breakdown(read_json(root, at("breakdown.json")))
            record("breakdown_schema", True)
            plan = read_json(root, at("remake_plan.json"))
            validate_plan(plan, bd, a.effects_dir, read_text(root, at("script.md"), 200_000))
            bad = check_plan.recipe_problems(plan)
            record("plan_schema", not bad, bad[0] if bad else "")
        except Stop as e:
            record("breakdown_and_plan_schema", False, e.msg)
        try:
            if bd is None:
                raise Stop("the breakdown could not be read, so the script's shape was not checked")
            got = read_json(root, at("shape.json"))
            tol = shape_receipt_tolerance(got)
            facts["shape_tolerance"] = tol
            problems, _paras, total = check_script_shape.shape_problems(
                bd, read_text(root, at("script.md"), 200_000).replace("\r\n", "\n"), tol)
            lo, hi = check_script_shape.allowed_range(bd["video"]["word_count"], tol)
            record("script_shape", not problems, problems[0] if problems else "")
            record("shape_receipt", got.get("verdict") == "PASS" and (got.get("words"), got.get("allowed_min"), got.get("allowed_max")) == (total, lo, hi),
                   "shape.json does not match the script")
        except Stop as e:
            record("script_shape", False, e.msg)
        for name, key in (("overlap.json", "overlap"), ("cleanup.json", "cleanup")):
            try:
                ok = read_json(root, at(name)).get("verdict") == "PASS"
            except (Stop, AttributeError):
                ok = False
            record("%s_receipt" % key, ok, "the receipt is not a PASS")
        try:
            limit = read_json(root, at("overlap.json")).get("limit")
            facts["overlap_limit"] = limit
            ok = isinstance(limit, int) and not isinstance(limit, bool) and limit == OVERLAP_LIMIT
        except (Stop, AttributeError):
            ok = False
        record("overlap_limit", ok, "overlap.json must say limit 6 (the check was run with another limit)")
        try:
            cap = read_json(root, at("captures.json"))
            ok = isinstance(cap, dict) and cap.get("status") in CAPTURE_STATUS and isinstance(cap.get("requested"), int) \
                and isinstance(cap.get("pages"), list) and isinstance(cap.get("warnings"), list)
            if ok and cap["status"] in ("partial", "failed"):
                notes.append("warning: %d of %d pages were not captured" % (cap["requested"] - len(cap["pages"]), cap["requested"]))
        except (Stop, AttributeError):
            ok = False
        record("captures_receipt", ok, "captures.json is not a capture receipt")
        try:
            record("narration_words", words_ok(read_json(root, at("narration_words.json"))),
                   "not a list of timed words in order, or more than %d words share one start time (run b-audio again without the hint list)" % MAX_SAME_START)
        except Stop as e:
            record("narration_words", False, e.msg)
        try:
            need_tools("ffprobe")
            nar = probe(resolve(root, at("narration.mp4"), must_exist=True, kind="file"))
            record("narration_media", nar["has_video"] and nar["has_audio"] and (nar["width"], nar["height"]) == (1080, 1920)
                   and abs(nar["fps"] - 30) < 0.5, "the narration needs a picture and a sound track at 1080x1920, 30 fps")
            reel = probe(resolve(root, at("reel.mp4"), must_exist=True, kind="file"))
            record("reel_media", reel["has_video"] and reel["has_audio"] and (reel["width"], reel["height"]) == (1080, 1920),
                   "the reel needs a picture and a sound track at 1080x1920")
            record("reel_length", abs(reel["duration"] - nar["duration"]) <= LENGTH_SLACK_S,
                   "the reel is %.1f s and the narration %.1f s" % (reel["duration"], nar["duration"]))
        except Stop as e:
            record("media", False, e.msg)
        try:
            rc = read_json(root, at("comp_receipt.json"))
            ok = isinstance(rc, dict) and isinstance(rc.get("visuals"), list) and plan is not None \
                and [v.get("id") for v in rc["visuals"]] == [v["id"] for v in plan["visuals"]]
        except (Stop, AttributeError, TypeError):
            ok = False
        record("comp_receipt", ok, "the build receipt does not list every visual of the plan, in order")
    gone = [rel(root, p) for path in [resolve(root, REF_NAME)] + [resolve(root, n) for n in GONE] for p in left_behind(path)]
    record("reference_gone", not gone, "still there: %s" % ", ".join(gone[:5]))
    failed = [r for r in rows if r["status"] == "FAIL"]
    verdict = "FAIL" if failed else "PASS"
    write_json(root, rel(root, out), {"check": "verify", "verdict": verdict, "shape_tolerance": facts.get("shape_tolerance"),
                                       "overlap_limit": facts.get("overlap_limit"), "checks": rows})
    print("VERIFY: %s (%d checks)" % (verdict, len(rows)))
    for n in notes:
        print("  " + n)
    return 1 if failed else 0


if __name__ == "__main__":
    main(run)
