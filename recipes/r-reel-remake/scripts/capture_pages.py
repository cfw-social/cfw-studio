#!/usr/bin/env python3
"""Capture the public pages our plan names as pictures, with b-page-capture, and write a receipt.

  python3 capture_pages.py [--plan saves/remake_plan.json] [--blocks-dir DIR] [--outdir saves/captures]
          [--receipt saves/captures.json] [--stage work/pages.json] [--width 1280] [--height 5000]
          [--scale 2] [--wait-ms 4000] [--chrome PATH] [--allow-host 127.0.0.1]

Reads the optional `pages` list of the checked plan: [{id, url}], at most 12, https only. With no pages
nothing is captured and the receipt says "none". Otherwise it writes the list to the stage file and runs
the block's capture.py by path (this script imports nothing from the block), one Chrome run per page.
b-page-capture takes lower case ids only, so a visual id such as V02 is sent to it as v02 and the
picture is saved as v02.png; the receipt keeps the plan's own id (V02) and the real file name.
--allow-host 127.0.0.1 lets the block capture a plan page that is http://127.0.0.1:PORT (a page the person
serves on this computer, as the sample does). Without it such a page is refused by the block and shows up
as a failed capture. No other host is allowed.
A capture that fails is a WARNING in the receipt, not a failure of the step: the receipt says which
pages were captured and why the others were not. The block itself being missing is exit 3.
The receipt holds ids, urls, file names, sizes, hashes and the Chrome version: numbers and labels only.
Exit 0 done, partial, none or warned; 1 the plan's pages list is bad; 2 bad input; 3 the block is missing.
"""
import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_schema import page_problems  # noqa: E402
from rr_common import Stop, main, number, read_json, rel, resolve, work_root, write_json  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BLOCKS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "blocks"))
RECEIPT_KEYS = ("id", "url", "file", "width", "height", "sha256", "bytes", "chrome", "captured_at")
PER_PAGE_S = 90


def one_line(text, limit=160):
    """A plain one-line message from tool output: control characters and long runs of space removed."""
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text))
    return re.sub(r" {2,}", " ", t).strip()[:limit]


def receipt(status, requested, pages, warnings, code=None):
    out = {"receipt_version": 1, "status": status, "requested": requested, "captured": len(pages),
           "warnings": warnings, "pages": pages}
    if code is not None:
        out["capture_exit"] = code
    return out


def run(argv):
    ap = argparse.ArgumentParser(prog="capture_pages.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", default="saves/remake_plan.json")
    ap.add_argument("--blocks-dir", default=DEFAULT_BLOCKS)
    ap.add_argument("--outdir", default="saves/captures")
    ap.add_argument("--receipt", default="saves/captures.json")
    ap.add_argument("--stage", default="work/pages.json")
    ap.add_argument("--width", default="1280")
    ap.add_argument("--height", default="5000")
    ap.add_argument("--scale", default="2")
    ap.add_argument("--wait-ms", default="4000")
    ap.add_argument("--chrome")
    ap.add_argument("--allow-host", choices=["127.0.0.1"], help="let the block capture http://127.0.0.1:PORT pages")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    plan_p, out_p, rec_p, stage_p = (resolve(root, p) for p in (a.plan, a.outdir, a.receipt, a.stage))
    if len({plan_p, out_p, rec_p, stage_p}) != 4:
        raise Stop("the four paths must all be different")
    opts = [("--width", number(a.width, "--width", 320, 4000)), ("--height", number(a.height, "--height", 480, 20000)),
            ("--scale", number(a.scale, "--scale", 1, 3)), ("--wait-ms", number(a.wait_ms, "--wait-ms", 0, 30000))]
    plan = read_json(root, a.plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("visuals"), list):
        raise Stop("remake_plan.json is not a plan", 1)
    pages = plan.get("pages", [])
    bad = page_problems(pages, plan["visuals"])
    if bad:
        raise Stop(bad[0] + (" (and %d more)" % (len(bad) - 1) if len(bad) > 1 else ""), 1)
    if not pages:
        write_json(root, a.receipt, receipt("none", 0, [], []))
        print("CAPTURE: none (the plan names no page)")
        return 0
    script = os.path.join(a.blocks_dir, "b-page-capture", "scripts", "capture.py")
    if not os.path.isfile(script):
        raise Stop("b-page-capture is missing under the blocks folder", 3)
    by_block_id = {p["id"].lower(): p["id"] for p in pages}
    if len(by_block_id) != len(pages):
        raise Stop("two pages have ids that differ only in capital letters", 1)
    write_json(root, a.stage, [{"id": p["id"].lower(), "url": p["url"]} for p in pages])
    cmd = [sys.executable, "-I", script, "--pages", a.stage, "--outdir", a.outdir]
    for k, v in opts:
        cmd += [k, "%g" % v]
    if a.chrome:
        cmd += ["--chrome", a.chrome]
    if a.allow_host:
        cmd += ["--allow-host", a.allow_host]
    warnings, got, code = [], [], None
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, errors="replace",
                           timeout=PER_PAGE_S * len(pages) + 60, stdin=subprocess.DEVNULL)
        code = p.returncode
        if code != 0:
            lines = [l for l in (p.stderr + "\n" + p.stdout).splitlines() if l.strip()]
            warnings.append("the capture block exited %d%s" % (code, ": " + one_line(lines[-1]) if lines else ""))
    except subprocess.TimeoutExpired:
        warnings.append("the capture timed out")
    except OSError:
        warnings.append("the capture block could not start")
    made = os.path.join(os.path.dirname(out_p), "captures.json")
    if os.path.isfile(made) and not os.path.islink(made):
        try:
            doc = read_json(root, rel(root, made))
            for e in doc.get("pages", []) if isinstance(doc, dict) else []:
                if isinstance(e, dict) and e.get("id") in by_block_id:
                    row = {k: e[k] for k in RECEIPT_KEYS if k in e and isinstance(e[k], (str, int, float))}
                    row["id"] = by_block_id[e["id"]]
                    got.append(row)
        except Stop:
            warnings.append("the capture list could not be read")
    ids = {p["id"] for p in pages}
    missing = sorted(ids - {e["id"] for e in got})
    if missing and not warnings:
        warnings.append("not captured: %s" % ", ".join(missing))
    status = "done" if not missing and not warnings else ("partial" if got else "failed")
    write_json(root, a.receipt, receipt(status, len(pages), got, warnings, code))
    print("CAPTURE: %s (%d of %d pages)" % (status, len(got), len(pages)))
    for w in warnings:
        print("  warning: " + w)
    return 0


if __name__ == "__main__":
    main(run)
