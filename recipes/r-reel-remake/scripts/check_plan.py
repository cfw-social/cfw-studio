#!/usr/bin/env python3
"""Check our remake plan, and write the checked plan and a readable plan.md.

  python3 check_plan.py [--plan work/remake_plan.json] [--breakdown prior/breakdown.json] [--script prior/script.md]
          [--plan-out saves/remake_plan.json] [--md-out saves/plan.md] [--effects-dir DIR]

It runs every check of plan_schema.py (keys, labels, beats, lengths, caption words from our own script)
and then the checks this recipe adds, because this recipe builds the reel itself and builds only four
kinds of visual:

  fullframe_presenter     the presenter fills the frame (needs presenter "yes")
  split_presenter_media   a page card above the presenter card (needs presenter "yes" and a page)
  media_only              a page card on its own, with a label above it when the visual has one
  illustration_only       a 5 by 5 name grid (the names come from the bot's own script, see build_comp.mjs)

A page card needs a page: the plan's `pages` list must hold an entry whose id is that visual's id.
A visual that names the effect e-page-scroll is a page card too. Every page entry that is named like
a visual (V02) must belong to a page card. Anything else (text_card, title_card_over_media, other)
is refused with the visual named, so a plan can never promise a picture that nothing builds.
Only when everything passes are the two saves written, so a failed run leaves saves/ with nothing new.
Exit 0 pass, 1 problems, 2 bad input.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import validate_breakdown  # noqa: E402
from plan_schema import ID, plan_problems  # noqa: E402
from rr_common import Stop, main, read_json, read_text, resolve, work_root, write_atomic, write_json  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_EFFECTS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "effects"))
BUILT = ("fullframe_presenter", "split_presenter_media", "media_only", "illustration_only")
NEEDS_PRESENTER = ("fullframe_presenter", "split_presenter_media")
PAGE_CARD_TYPES = ("split_presenter_media", "media_only")
PAGE_EFFECT = "e-page-scroll"


def page_ids(plan):
    return {p["id"] for p in plan.get("pages", [])}


def is_page_card(v):
    return v["shot_type"] in PAGE_CARD_TYPES or v["effect"] == PAGE_EFFECT


def recipe_problems(plan):
    """What this recipe adds to plan_schema's checks. The plan has already passed plan_schema."""
    bad, have = [], page_ids(plan)
    cards = set()
    for v in plan["visuals"]:
        w = "visual %s" % v["id"]
        if v["shot_type"] not in BUILT:
            bad.append("%s: this recipe builds only %s, not %s" % (w, ", ".join(BUILT), v["shot_type"]))
            continue
        if v["shot_type"] in NEEDS_PRESENTER and plan["presenter"] != "yes":
            bad.append("%s: %s needs presenter yes" % (w, v["shot_type"]))
        if is_page_card(v):
            cards.add(v["id"])
            if v["shot_type"] == "fullframe_presenter" or v["shot_type"] == "illustration_only":
                bad.append("%s: a page card goes in a split_presenter_media or media_only visual" % w)
            if v["id"] not in have:
                bad.append("%s: a page card needs a page: add {\"id\": \"%s\", \"url\": \"https://...\"} to pages" % (w, v["id"]))
        elif v["id"] in have:
            bad.append("%s: it has a page, but its shot type does not show one" % w)
        if v["label"] is not None and v["shot_type"] != "media_only":
            bad.append("%s: a label goes on a media_only visual" % w)
    for pid in sorted(have):
        if ID.fullmatch(pid) and pid not in cards:
            bad.append("page %s belongs to no page card" % pid)
    return bad


def plan_md(plan):
    vis = plan["visuals"]
    out = ["# Remake plan", "",
           "Length %.2f s, %d visuals, presenter: %s. Built from `remake_plan.json`; our own words only." % (plan["duration_s"], len(vis), plan["presenter"]),
           "", "## Visuals", "",
           "| Id | Time | Beat | Type | Page | Label | Caption cues (pill in capitals) |", "|---|---|---|---|---|---|---|"]
    have = page_ids(plan)
    for v in vis:
        cues = "; ".join("%.2f: %s" % (c["t"], " ".join(w.upper() if w == c["pill"] else w for w in c["words"]))
                         for c in v["caption_cues"]) or "none"
        lab = "%s (%d words)" % (v["label"]["ordinal"], v["label"]["name_words"]) if v["label"] else "none"
        out.append("| %s | %.2f-%.2f | %s | %s | %s | %s | %s |" % (v["id"], v["start_s"], v["end_s"], v["mirrors_beat"], v["shot_type"],
                                                                 "yes" if v["id"] in have else "no", lab, cues))
    out += ["", "## Pages to capture", ""]
    out += ["- %s: %s" % (p["id"], p["url"]) for p in plan.get("pages", [])] or ["- none"]
    out += ["", "## Presenter shots", ""]
    out += ["- %s (%.1f s)" % (v["id"], v["end_s"] - v["start_s"]) for v in vis if v["shot_type"] in NEEDS_PRESENTER] or ["- none"]
    return "\n".join(out) + "\n"


def run(argv):
    ap = argparse.ArgumentParser(prog="check_plan.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", default="work/remake_plan.json")
    ap.add_argument("--breakdown", default="prior/breakdown.json")
    ap.add_argument("--script", default="prior/script.md")
    ap.add_argument("--plan-out", default="saves/remake_plan.json")
    ap.add_argument("--md-out", default="saves/plan.md")
    ap.add_argument("--effects-dir", default=DEFAULT_EFFECTS)
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    paths = [resolve(root, p) for p in (a.plan, a.breakdown, a.script, a.plan_out, a.md_out)]
    if len(set(paths)) != len(paths):
        raise Stop("all the paths must be different")
    bd = validate_breakdown(read_json(root, a.breakdown))
    plan = read_json(root, a.plan)
    script_text = read_text(root, a.script, 200_000)
    problems = plan_problems(plan, bd, a.effects_dir, script_text)
    if not problems:
        problems = recipe_problems(plan)
    print("PLAN: %s" % ("FAIL" if problems else "PASS"))
    for p in problems[:30]:
        print("  " + p)
    if problems:
        return 1
    write_json(root, a.plan_out, plan)
    write_atomic(root, a.md_out, plan_md(plan).encode("utf-8"))
    print("CHECK PLAN: PASS (%d visuals, %d pages)" % (len(plan["visuals"]), len(plan.get("pages", []))))
    return 0


if __name__ == "__main__":
    main(run)
