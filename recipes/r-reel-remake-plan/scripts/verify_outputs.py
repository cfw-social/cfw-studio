#!/usr/bin/env python3
"""The last check: every earlier save is there and passes its check, and nothing of the reference remains.

  python3 verify_outputs.py [--out saves/verify.json] [--prior prior] [--blocks-dir DIR] [--effects-dir DIR]

It reads the earlier steps' saves from prior/ (named by save id, so prior/breakdown.json) and checks:
  every save exists and is not empty (the eleven files listed in SAVES);
  breakdown.json and remake_plan.json pass their schemas, the plan against the breakdown and the script;
  the script has the reference's shape (check_script_shape.py), with the word window read from shape.json:
  this recipe never widens it, so a window above 15 percent is a FAIL;
  the overlap receipt's limit is exactly 6 (no other limit is accepted);
  the capture receipt (captures.json) is a receipt this recipe wrote: a failed or partial capture is a warning, not a FAIL;
  the overlap and cleanup receipts say PASS, and the ref folder, the frames, the storyboard, the looks
  list and any image under work/ are gone;
  pages.json lists 2 to 12 pages drawn from this plan and this script, each picture is there with the size and hash it had
  when it was drawn, every beat and every visual of the plan is on the pages, each visual once and in order, and prior/
  holds no page_N.png that pages.json does not list (a page of an older plan), and plan.md is the readable copy
  of that same plan;
  scene_plan.json passes b-broll-sync's validate-scene-plan.js. The script's words are rebuilt from
  prior/script.md for that check, so it needs nothing left over from step 2. A validator FAIL is a FAIL.
  When node is not installed the check is skipped, with a printed note and "skipped" in verify.json:
  it never passes silently.
It writes the result to --out (numbers and ids only), including the word window used (shape_tolerance)
and the overlap limit (overlap_limit). Exit 0 pass, 1 fail, 2 bad input.
"""
import argparse
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_script_shape  # noqa: E402
from breakdown_schema import validate_breakdown  # noqa: E402
from check_plan import DEFAULT_BLOCKS, DEFAULT_EFFECTS, plan_md, validate_scene_plan, words_for  # noqa: E402
from cleanup_reference import GONE, REF_NAME, left_behind, work_images  # noqa: E402
from draw_plan import MAX_PAGES, MIN_PAGES, drawn_from, png_size  # noqa: E402
from plan_pages import H, W  # noqa: E402
from plan_schema import validate_plan  # noqa: E402
from rp_common import Stop, main, read_bytes, read_json, read_text, rel, resolve, work_root, write_json  # noqa: E402

SAVES = ("breakdown.json", "breakdown_report.md", "remake_plan.json", "plan.md", "script.md", "scene_plan.json",
         "overlap.json", "shape.json", "cleanup.json", "captures.json", "pages.json")
OVERLAP_LIMIT = 6   # the run of shared words check_overlap.py refuses; no other limit is accepted
CAPTURE_STATUS = ("none", "done", "partial", "failed")
STAGE_WORDS = "work/script_words.json"


def page_problem(root, prior, plan):
    """What is wrong with the drawn pages, or an empty text."""
    doc = read_json(root, os.path.join(prior, "pages.json"))
    rows = doc.get("pages") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not MIN_PAGES <= len(rows) <= MAX_PAGES or doc.get("count") != len(rows):
        return "pages.json does not list %d to %d pages" % (MIN_PAGES, MAX_PAGES)
    if doc.get("drawn_from") != drawn_from(plan, read_text(root, os.path.join(prior, "script.md"), 200_000)):
        return "the pages show an older plan or script: run step 3 again"
    if read_text(root, os.path.join(prior, "plan.md"), 2_000_000).replace("\r\n", "\n").strip("\ufeff\n") != plan_md(plan).strip("\n"):
        return "plan.md is not the readable copy of remake_plan.json: take it from the same run of step 2"
    old = [n for n in sorted(os.listdir(resolve(root, prior))) if re.fullmatch(r"page_\d+\.png", n.lower())
           and n.lower() not in ["page_%d.png" % k for k in range(1, len(rows) + 1)]]
    if old:
        return "%s/%s is not in pages.json (it lists %d pages): it is from an older plan, so take it out of %s/" % (prior, old[0], len(rows), prior)
    beats, visuals = [], []
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.get("file") != "page_%d.png" % n:
            return "pages.json has no plain row for page %d" % n
        data = read_bytes(resolve(root, os.path.join(prior, row["file"]), must_exist=True, kind="file"), 20_000_000)
        if png_size(data) != (W, H) or hashlib.sha256(data).hexdigest() != row.get("sha256"):
            return "page %d is not the picture that was drawn" % n
        beats += row.get("beats") or []
        visuals += row.get("visuals") or []
    if visuals != [v["id"] for v in plan["visuals"]]:
        return "the pages do not show every visual of the plan once, in order"
    if list(dict.fromkeys(beats)) != list(dict.fromkeys(v["mirrors_beat"] for v in plan["visuals"])):
        return "the pages do not show every beat of the plan"
    return ""


def run(argv):
    ap = argparse.ArgumentParser(prog="verify_outputs.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="saves/verify.json")
    ap.add_argument("--prior", default="prior")
    ap.add_argument("--blocks-dir", default=DEFAULT_BLOCKS)
    ap.add_argument("--effects-dir", default=DEFAULT_EFFECTS)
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
    bd = plan = None
    if present:
        try:
            bd = validate_breakdown(read_json(root, at("breakdown.json")))
            record("breakdown_schema", True)
        except Stop as e:
            record("breakdown_schema", False, e.msg)
        if bd is not None:
            try:
                plan = read_json(root, at("remake_plan.json"))
                validate_plan(plan, bd, a.effects_dir, read_text(root, at("script.md"), 200_000))
                record("plan_schema", True)
            except Stop as e:
                record("plan_schema", False, e.msg)
            try:
                got = read_json(root, at("shape.json"))
                tol = got.get("tolerance") if isinstance(got, dict) and got.get("check") == "shape" else None
                if isinstance(tol, bool) or not isinstance(tol, (int, float)) or not 0.01 <= tol <= check_script_shape.MAX_TOLERANCE:
                    raise Stop("shape.json is not a shape receipt, or its word window is above 15 percent (this recipe never widens it)")
                facts["shape_tolerance"] = float(tol)
                problems, _paras, total = check_script_shape.shape_problems(
                    bd, read_text(root, at("script.md"), 200_000).replace("\r\n", "\n"), float(tol))
                lo, hi = check_script_shape.allowed_range(bd["video"]["word_count"], float(tol))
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
    if present:
        try:
            cap = read_json(root, at("captures.json"))
            ok = isinstance(cap, dict) and cap.get("status") in CAPTURE_STATUS and isinstance(cap.get("requested"), int) \
                and isinstance(cap.get("pages"), list) and isinstance(cap.get("warnings"), list)
            if ok and cap["status"] in ("partial", "failed"):
                notes.append("warning: %d of %d pages were not captured" % (cap["requested"] - len(cap["pages"]), cap["requested"]))
        except (Stop, AttributeError):
            ok = False
        record("captures_receipt", ok, "captures.json is not a capture receipt")
    if present and plan is not None:
        try:
            why = page_problem(root, a.prior, plan)
        except Stop as e:
            why = e.msg
        except (KeyError, TypeError):
            why = "pages.json or the plan is not in the right shape"
        record("pages_drawn", not why, why)
    gone = [rel(root, p) for path in [resolve(root, REF_NAME)] + [resolve(root, n) for n in GONE] for p in left_behind(path)]
    gone += [rel(root, p) for p in work_images(root)]
    record("reference_gone", not gone, "still there: %s" % ", ".join(gone[:5]))
    node_state = "skipped"
    if present and plan is not None:
        try:
            script = read_text(root, at("script.md"), 200_000)
            write_json(root, STAGE_WORDS, words_for(script, plan["duration_s"]))
            status, lines = validate_scene_plan(root, a.blocks_dir, at("scene_plan.json"), plan["duration_s"], STAGE_WORDS)
        except Stop as e:
            status, lines = "invalid", [e.msg]
        node_state = status
        if status == "skipped":
            notes.append(lines[0])
        else:
            record("scene_plan_validator", status == "ok", "b-broll-sync refused the scene plan: " + " | ".join(lines[:3]))
    elif present:
        record("scene_plan_validator", False, "the plan could not be read, so the scene plan was not checked")
        node_state = "not run"
    failed = [r for r in rows if r["status"] == "FAIL"]
    verdict = "FAIL" if failed else "PASS"
    write_json(root, rel(root, out), {"check": "verify", "verdict": verdict, "shape_tolerance": facts.get("shape_tolerance"),
                                       "overlap_limit": facts.get("overlap_limit"), "checks": rows, "scene_plan_validator": node_state})
    print("VERIFY: %s (%d checks, scene plan validator: %s)" % (verdict, len(rows), node_state))
    for n in notes:
        print("  " + n)
    return 1 if failed else 0


if __name__ == "__main__":
    main(run)
