#!/usr/bin/env python3
"""Check our remake plan against the breakdown and our script, then write the plan, the readable plan and a scene plan.

  python3 check_plan.py [--plan work/remake_plan.json] [--breakdown prior/breakdown.json]
          [--script prior/script.md]
          [--plan-out saves/remake_plan.json] [--md-out saves/plan.md] [--scene-out saves/scene_plan.json]
          [--stage-dir work] [--blocks-dir DIR] [--effects-dir DIR]

It checks the plan against plan_schema.py and the breakdown (beats, lengths, duration, effect ids, and that every
caption word comes from our script, prior/script.md), and lists everything that fails, so one round can fix
them all. The plan's `presenter` must be the person's answer
in inputs/presenter/presenter.md, when that file is there. Nothing of the reference is read here: the script's shape and its overlap with the reference are
checked in step 1, where the transcript still exists.
The outputs are built in the stage folder first. The scene plan follows b-broll-sync's scene plan format
(version 1) and, when node is installed, is checked with that block's validate-scene-plan.js. Only when
everything passes are the three saves written, so a failure leaves saves/ with nothing new.
Without node it prints a note and goes on. Exit 0 pass, 1 a check failed, 2 bad input.
"""
import argparse
import html
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import validate_breakdown  # noqa: E402
from plan_schema import PRESENTER, build_list, plan_problems, shoot_list  # noqa: E402
from rp_common import Stop, main, read_bytes, read_json, read_text, rel, resolve, work_root, write_atomic, write_json  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BLOCKS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "blocks"))
DEFAULT_EFFECTS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "effects"))
ANSWER = "inputs/presenter/presenter.md"
MIN_GRAPHIC_S = 1.0
MAX_HEADLINE = 90
BEAT_NAMES = {"hook": "HOOK", "close": "CLOSE"}


def beat_name(beat):
    return BEAT_NAMES.get(beat) or "ITEM %s" % beat.split("_")[1]


def headline(v):
    """Caption words of the visual, upper case, the pill word in an accent span; else the label; else the beat."""
    cues = list(v["caption_cues"])
    while cues and sum(len(w) + 1 for c in cues for w in c["words"]) - 1 > MAX_HEADLINE:
        cues.pop()
    if cues:
        parts = []
        for c in cues:
            for w in c["words"]:
                text = html.escape(w.upper(), quote=False)
                parts.append('<span class="accent">%s</span>' % text if c["pill"] == w else text)
        return " ".join(parts)
    if v["label"]:
        return "ITEM %s" % v["label"]["ordinal"].upper()
    return beat_name(v["mirrors_beat"])


def scenes_of(plan):
    out, prev_end = [], 0.0
    vis = plan["visuals"]
    for i, v in enumerate(vis):
        end = round(plan["duration_s"], 2) if i == len(vis) - 1 else v["end_s"]
        s = {"id": v["id"], "start": round(prev_end, 2), "end": round(end, 2)}
        if v["media_source"] == "own_footage":
            s["kind"] = "avatar"                         # own_footage is only allowed with a presenter
        else:
            s.update({"kind": "graphic", "headline": headline(v)})
        s["media_source"] = v["media_source"]
        s["beat"] = v["mirrors_beat"]
        if v["effect"]:
            s["effect"] = v["effect"]
        out.append(s)
        prev_end = end
    return merge_short(out)


def merge_short(scenes):
    """A graphic scene shorter than 1 s joins the scene before it (or the one after, at the start)."""
    out, carry = [], None
    for s in scenes:
        if carry is not None:
            s["start"], carry = carry, None
        if s["kind"] == "graphic" and s["end"] - s["start"] < MIN_GRAPHIC_S - 1e-9:
            if out:
                out[-1]["end"] = s["end"]
            else:
                carry = s["start"]
            continue
        out.append(s)
    if carry is not None and out:
        out[0]["start"] = carry
    return out


def words_for(script_text, duration):
    toks = [t[:100] for t in script_text.split()]
    dt = duration / max(1, len(toks))
    return [{"text": t, "start": round(i * dt, 3), "end": round(i * dt + dt * 0.9, 3)} for i, t in enumerate(toks)]


def plan_md(plan):
    vis = plan["visuals"]
    out = ["# Remake plan", "",
           "Length %.2f s, %d visuals, presenter: %s. Built from `remake_plan.json`; our own words only." % (plan["duration_s"], len(vis), plan["presenter"]),
           "", "## Visuals", "",
           "| Id | Time | Mirrors | Type | Media | Effect | Caption cues (pill in capitals) | Label |", "|---|---|---|---|---|---|---|---|"]
    for v in vis:
        cues = "; ".join("%.2f: %s" % (c["t"], " ".join(w.upper() if w == c["pill"] else w for w in c["words"])) for c in v["caption_cues"]) or "none"
        lab = "%s (%d words)" % (v["label"]["ordinal"], v["label"]["name_words"]) if v["label"] else "none"
        out.append("| %s | %.2f-%.2f | %s | %s | %s | %s | %s | %s |" % (v["id"], v["start_s"], v["end_s"], v["mirrors_beat"], v["shot_type"],
                                                                       v["media_source"], v["effect"] or "none", cues, lab))
    out += ["", "## Shoot list", ""]
    for name, rows in shoot_list(vis):
        out.append("- %s: %s" % (name, ", ".join("%s (%.1f s)" % (v["id"], v["end_s"] - v["start_s"]) for v in rows) or "none"))
    out += ["", "## Build list", ""]
    for name, rows in build_list(vis):
        out.append("- %s: %s" % (name, ", ".join(v["id"] for v in rows) or "none"))
    effects = sorted({v["effect"] for v in vis if v["effect"]})
    out.append("- effects: %s" % (", ".join(effects) or "none"))
    pages = plan.get("pages") or []
    out += ["", "## Pages to capture", ""]
    out += ["- %s: %s" % (p["id"], p["url"]) for p in pages] or ["- none"]
    return "\n".join(out) + "\n"


def answer_problems(root, plan):
    """The plan's `presenter` against what the person answered. No file means that no answer was given."""
    if not os.path.exists(resolve(root, ANSWER)):
        return []
    said = read_text(root, ANSWER, 10_000).strip("\ufeff \t\r\n.!").lower()
    if said not in PRESENTER:
        print("note: %s is not a plain yes or no, so the plan was not compared with it" % ANSWER)
        return []
    planned = plan.get("presenter") if isinstance(plan, dict) else None
    if planned not in PRESENTER or planned == said:
        return []
    return ["remake_plan.json: the person answered presenter %s and the plan says %s: change the plan, not the answer" % (said, planned)]


def validate_scene_plan(root, blocks_dir, scene_rel, duration, words_rel):
    """Run b-broll-sync's validator. Returns ("ok" | "invalid" | "skipped", printed lines)."""
    node = shutil.which("node")
    script = os.path.join(blocks_dir, "b-broll-sync", "scripts", "validate-scene-plan.js")
    if not node:
        return "skipped", ["note: node is not installed, so the scene plan was not checked with b-broll-sync"]
    if not os.path.isfile(script):
        raise Stop("b-broll-sync is missing under the blocks folder", 3)
    try:
        p = subprocess.run([node, script, scene_rel, "--bed-dur", "%.2f" % duration, "--transcript", words_rel],
                           cwd=root, capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Stop("the scene plan check timed out after 120 seconds", 1)
    except OSError:
        raise Stop("the scene plan check could not start", 2)
    lines = [l for l in (p.stdout + p.stderr).splitlines() if l.strip()]
    if p.returncode not in (0, 1):
        raise Stop("the scene plan check could not run", 2)
    return ("ok" if p.returncode == 0 else "invalid"), lines


def run(argv):
    ap = argparse.ArgumentParser(prog="check_plan.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", default="work/remake_plan.json")
    ap.add_argument("--breakdown", default="prior/breakdown.json")
    ap.add_argument("--script", default="prior/script.md")
    ap.add_argument("--plan-out", default="saves/remake_plan.json")
    ap.add_argument("--md-out", default="saves/plan.md")
    ap.add_argument("--scene-out", default="saves/scene_plan.json")
    ap.add_argument("--stage-dir", default="work")
    ap.add_argument("--blocks-dir", default=DEFAULT_BLOCKS)
    ap.add_argument("--effects-dir", default=DEFAULT_EFFECTS)
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    stage_md = os.path.join(a.stage_dir, "stage_plan.md")
    stage_scene = os.path.join(a.stage_dir, "stage_scene_plan.json")
    stage_words = os.path.join(a.stage_dir, "stage_script_words.json")
    ins = [resolve(root, p) for p in (a.plan, a.breakdown, a.script)]
    outs = [resolve(root, p) for p in (a.plan_out, a.md_out, a.scene_out, stage_md, stage_scene, stage_words)]
    if len(set(ins + outs)) != len(ins + outs):
        raise Stop("all the paths must be different")
    bd = validate_breakdown(read_json(root, a.breakdown))
    plan = read_json(root, a.plan)
    script_text = read_text(root, a.script, 200_000)
    problems = answer_problems(root, plan) + plan_problems(plan, bd, a.effects_dir, script_text)
    print("PLAN: %s" % ("FAIL" if problems else "PASS"))
    for p in problems[:30]:
        print("  " + p)
    if problems:
        return 1
    md = plan_md(plan).encode("utf-8")
    scene = {"version": 1, "bed_duration": round(plan["duration_s"], 2), "scenes": scenes_of(plan)}
    write_atomic(root, stage_md, md)
    write_json(root, stage_scene, scene)
    write_json(root, stage_words, words_for(script_text, plan["duration_s"]))
    status, lines = validate_scene_plan(root, a.blocks_dir, rel(root, resolve(root, stage_scene)), plan["duration_s"],
                                        rel(root, resolve(root, stage_words)))
    for l in lines:
        print("  " + l)
    if status == "invalid":
        print("SCENE PLAN: FAIL")
        return 1
    write_json(root, a.plan_out, plan)                                     # promote: all checks passed
    write_atomic(root, a.md_out, read_bytes(resolve(root, stage_md), 5_000_000))
    write_atomic(root, a.scene_out, read_bytes(resolve(root, stage_scene), 5_000_000))
    print("CHECK PLAN: PASS (%d visuals, %d scenes, scene plan %s)" % (len(plan["visuals"]), len(scene["scenes"]),
                                                                    "checked" if status == "ok" else "not checked"))
    return 0


if __name__ == "__main__":
    main(run)
