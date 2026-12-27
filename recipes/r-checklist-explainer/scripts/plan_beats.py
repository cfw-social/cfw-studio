#!/usr/bin/env python3
"""Write the ten-beat plan. Effect order is fixed. Copy comes from files, not from this script.

  python3 plan_beats.py --duration 36 --out work/beat_list.json

Optional files (absent means the effect default, never a brand line). A typed answer is
inputs/<name>/<name>.txt or .md:
  checklist           one item per line; or checklist.json {"items": ["...", ...]}
  word                the limelight word; else the first long word of work/narration.txt
  end_card            button label on the end card
  cta                 call to action; 24 characters or fewer also sets the button's done label; or cta.json {"text"}
  comment             the typed comment
  app                 the owner on line 1, the project name on line 2; or app.json {"owner", "name"}
  work/options.json   {"ui_scale": 1.4} optional
"""
import argparse
import json
import os
import sys

from beats import BEATS, windows

GENERIC_ITEMS = ["Point one", "Point two", "Point three", "Point four"]


def _read(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read().strip()


def _typed(name):
    """One typed answer. CFW saves it as a .md file."""
    base = os.path.join("inputs", name, name)
    return _read(base + ".txt") or _read(base + ".md")


def _lines(name):
    return [line.strip() for line in _typed(name).splitlines() if line.strip()]


def _json(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def word_from_narration(path="work/narration.txt"):
    for raw in _read(path).split():
        token = "".join(ch for ch in raw if ch.isalpha())
        if len(token) >= 4:
            return token.upper()
    return ""


def load_copy():
    items = _lines("checklist")
    data = _json("inputs/checklist/checklist.json")
    if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
        items = [str(x) for x in data["items"] if str(x).strip()]
    end_card = _typed("end_card")
    cta = _typed("cta")
    saved = _json("inputs/cta/cta.json")
    if isinstance(saved, dict) and isinstance(saved.get("text"), str) and saved["text"].strip():
        cta = saved["text"].strip()
    comment = _typed("comment")
    app = _json("inputs/app/app.json")
    if not isinstance(app, dict):
        app = dict(zip(("owner", "name"), _lines("app")))
    options = _json("work/options.json")
    if not isinstance(options, dict):
        options = {}
    supplied = _typed("word").split()
    word = "".join(ch for ch in supplied[0] if ch.isalpha()).upper() if supplied else word_from_narration()
    try:
        ui_scale = float(options.get("ui_scale", 1.0))
    except (TypeError, ValueError):
        ui_scale = 1.0
    return {
        "items": items or GENERIC_ITEMS,
        "word": word,
        "end_card": end_card,
        "cta": cta,
        "comment": comment,
        "owner": str(app.get("owner") or ""),
        "name": str(app.get("name") or ""),
        "ui_scale": ui_scale,
    }


def effect_params(effect, copy):
    """Params for one effect. Omitted keys keep the effect's own defaults."""
    if effect == "progress_list":
        return {"items": copy["items"], "ui_scale": copy["ui_scale"]}
    if effect == "glass_widgets":
        return {"ui_scale": copy["ui_scale"]}
    if effect == "comment_sheet":
        return {"comment": copy["comment"]} if copy["comment"] else {}
    if effect == "app_card":
        params = {}
        if copy["owner"]:
            params["owner"] = copy["owner"]
        if copy["name"]:
            params["name"] = copy["name"]
        return params
    if effect == "studio_split":
        return {}
    if effect == "clone_wall":
        return {}
    if effect == "limelight":
        return {"word": copy["word"], "bg_blur": 2, "beam": False, "sparkles": 0}
    if effect == "editor_timeline":
        return {}
    if effect == "backdrop_words":
        return {"text": copy["word"] or "ON", "glow": "glow", "drift": 0, "bg_dim": 0.2}
    if effect == "follow_button":
        params = {}
        if copy["end_card"]:
            params["label"] = copy["end_card"]
        if copy["cta"] and len(copy["cta"]) <= 24:
            params["done_label"] = copy["cta"]
        return params
    raise ValueError("unknown effect %s" % effect)


def plan(duration, copy):
    if not copy.get("word"):
        raise ValueError("limelight needs a word: inputs/word/ or work/narration.txt")
    rows = []
    for (effect, folder, needs_matte), (start, end) in zip(BEATS, windows(duration)):
        rows.append({
            "effect": effect,
            "folder": folder,
            "start": start,
            "end": end,
            "needs_matte": needs_matte,
            "params": effect_params(effect, copy),
        })
    return {
        "duration": duration,
        "effects": [row[0] for row in BEATS],
        "end_card": copy.get("end_card") or "",
        "cta": copy.get("cta") or "",
        "beats": rows,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description="Write the checklist-explainer beat list.")
    p.add_argument("--duration", type=float, required=True)
    p.add_argument("--out", default="work/beat_list.json")
    args = p.parse_args(argv)
    if args.duration <= 0:
        sys.stderr.write("plan_beats.py: FAILED - duration must be positive\n")
        return 1
    try:
        copy = load_copy()
        body = plan(args.duration, copy)
    except ValueError as exc:
        sys.stderr.write("plan_beats.py: FAILED - %s\n" % exc)
        return 1
    folder = os.path.dirname(args.out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=1)
        fh.write("\n")
    print("beats: %s" % " ".join(body["effects"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
