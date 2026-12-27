#!/usr/bin/env python3
"""Turn work/beat_list.json and work/palette.json into one fx recipe file.

  python3 build_fx_recipe.py --src prior/talking_head.mp4 --voice work/voice.wav --out work/fx_recipe.json
                              [--matte work/matte.mp4] [--beats work/beat_list.json] [--palette work/palette.json]

One segment. Effects start and end on the beat times. The voice file is the audio bed.
A matte, when passed, is the person (white = subject) for clone_wall, limelight and the neon words.
The file holds whole paths: fx reads a relative path from the folder the recipe file is in.
"""
import argparse
import json
import os
import sys


def build(beats, src, voice, palette, matte=""):
    body = beats if "beats" in beats else {"beats": beats}
    rows = body["beats"]
    if not rows:
        raise ValueError("no beats")
    duration = rows[-1]["end"]
    effects = []
    for row in rows:
        effects.append({
            "name": row["effect"],
            "start": row["start"],
            "end": row["end"],
            "params": row.get("params") or {},
        })
    segment = {"src": src, "in": 0.0, "dur": duration, "effects": effects}
    if matte:
        segment["matte"] = matte
    pal = palette.get("palette") if isinstance(palette, dict) and "palette" in palette else palette
    return {
        "out": "work/effects.mp4",
        "size": [1080, 1920],
        "fps": 30,
        "palette": pal,
        "seg": {"backend": "ensemble"},
        "segments": [segment],
        "audio": {"voice": voice},
    }


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the fx recipe JSON for the checklist explainer.")
    p.add_argument("--beats", default="work/beat_list.json")
    p.add_argument("--palette", default="work/palette.json")
    p.add_argument("--src", required=True)
    p.add_argument("--voice", required=True)
    p.add_argument("--matte", default="")
    p.add_argument("--out", default="work/fx_recipe.json")
    args = p.parse_args(argv)
    try:
        recipe = build(_load(args.beats), os.path.abspath(args.src), os.path.abspath(args.voice),
                       _load(args.palette), os.path.abspath(args.matte) if args.matte else "")
        recipe["out"] = os.path.abspath(recipe["out"])
    except (OSError, ValueError) as exc:
        sys.stderr.write("build_fx_recipe.py: FAILED - %s\n" % exc)
        return 1
    folder = os.path.dirname(args.out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(recipe, fh, indent=1)
        fh.write("\n")
    print("fx recipe: %d effects" % len(recipe["segments"][0]["effects"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
