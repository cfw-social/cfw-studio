#!/usr/bin/env python3
"""Resolve the faceless card palette ONCE from brief.json. Standard library only.

Orders carry palettes in more than one shape: {bg, fg, accent} or Social's
{primary, secondary, accent}. Left to guesswork, a step could paint every card in the
brand's near-black ink (#111111): the frames then sit under the gate's luma floor and the
captions vanish into the card. Colour names are converted by the shared fx helper
(effects/fx/palette.py, standard library only) and missing colours fall back to the
navy-amber preset, not to one brand's slate and orange. This picks the same colours every time:

  ACCENT  the shared conversion (accent, or primary when accent is absent), else navy-amber accent
  BG      the card canvas: palette.bg/background/canvas/surface, else the lightest other palette
          colour when it is light (luma >= 160), else the darkest one, else navy-amber bg.
          A canvas darker than luma 20 is lifted to luma 24 (frames must clear the floor of 16
          after the grade).
  FG      ink on the canvas: palette.fg/text/foreground/ink, else the other palette colour with the
          most contrast to BG; when that contrast is under 100 luma: #111111 on light, navy-amber
          text on dark.
  BAND    the caption band every card paints at y 1392-1920: BG when BG is dark, else FG when FG
          is dark (luma <= 60), else #111111.
  CAP_FG  caption text over BAND: the lightest of BG/FG, at least luma 200 (else navy-amber text).

  brand_palette.py --brief brief.json [--out work/palette.json]   -> prints the palette as JSON
  (also importable: brand_palette.resolve(palette_dict) returns the same dict)
"""
import argparse
import importlib.util
import json
import os
import re
import sys

HEX = re.compile(r"^#?([0-9A-Fa-f]{6})$")
LIGHT_INK = "#111111"
_FX = None


def _fx_palette():
    """Load effects/fx/palette.py without importing the rest of fx."""
    global _FX
    if _FX is None:
        path = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                            "..", "..", "..", "effects", "fx", "palette.py"))
        spec = importlib.util.spec_from_file_location("cfw_fx_palette", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("brand_palette.py: shared palette converter not found")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _FX = mod
    return _FX


def _navy(role):
    mod = _fx_palette()
    return mod.role_hex(mod.load_palette(None), role)


DEFAULT_BG, DEFAULT_FG, DEFAULT_ACCENT = _navy("bg"), _navy("text"), _navy("accent")


def norm(v):
    if not isinstance(v, str):
        return None
    m = HEX.match(v.strip().replace("##", "#"))
    return "#" + m.group(1).upper() if m else None


def luma(h):
    r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    return 0.299 * r + 0.587 * g + 0.114 * b


def lift(h, target=24.0):
    """Mix toward white until luma >= target (keeps the hue of a near-black brand colour)."""
    r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    for k in range(0, 101):
        f = k / 100.0
        c = tuple(int(round(x + (255 - x) * f)) for x in (r, g, b))
        if 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] >= target:
            return "#%02X%02X%02X" % c
    return "#FFFFFF"


def first(p, keys):
    for k in keys:
        v = norm(p.get(k))
        if v:
            return v
    return None


def resolve(palette):
    p = palette if isinstance(palette, dict) else {}
    notes = []
    roles = _fx_palette().brand_to_roles(p)
    accent = norm(roles.get("accent")) or DEFAULT_ACCENT
    bg = norm(roles.get("bg")) or first(p, ("bg", "background", "canvas", "surface"))
    fg = norm(roles.get("text")) or first(p, ("fg", "text", "foreground", "ink"))
    others = []
    for k, v in p.items():
        h = norm(v)
        if h and h not in (accent, bg, fg) and h not in others:
            others.append(h)
    if not bg:
        light = [h for h in others if luma(h) >= 160]
        if light:
            bg = max(light, key=luma)
            notes.append("canvas = lightest palette colour %s" % bg)
        elif others:
            bg = min(others, key=luma)
            notes.append("canvas = darkest palette colour %s" % bg)
        else:
            bg = DEFAULT_BG
            notes.append("canvas = default %s" % bg)
    if luma(bg) < 20:
        lifted = lift(bg)
        notes.append("canvas %s (luma %.0f) lifted to %s so frames clear the luma floor" % (bg, luma(bg), lifted))
        bg = lifted
    if not fg:
        cands = [h for h in others if h != bg]
        fg = max(cands, key=lambda h: abs(luma(h) - luma(bg))) if cands else None
        if not fg or abs(luma(fg) - luma(bg)) < 100:
            fg = LIGHT_INK if luma(bg) >= 128 else DEFAULT_FG
    if luma(bg) <= 60:
        band = bg
    elif luma(fg) <= 60:
        band = fg
    else:
        band = LIGHT_INK
    cap = max((bg, fg), key=luma)
    if luma(cap) < 200:
        cap = DEFAULT_FG
    return {"BG": bg, "FG": fg, "ACCENT": accent, "BAND": band, "CAP_FG": cap, "notes": notes}


def main(argv=None):
    a = argparse.ArgumentParser(description="Resolve the faceless card palette from brief.json.")
    a.add_argument("--brief", default="brief.json")
    a.add_argument("--out", default="")
    args = a.parse_args(argv)
    try:
        if not os.path.isfile(args.brief):
            sys.stderr.write("brand_palette.py: FAILED - brief %s not found (not guessing a palette)\n" % args.brief)
            return 2
        with open(args.brief, encoding="utf-8") as fh:
            b = json.load(fh)
    except ValueError as e:
        sys.stderr.write("brand_palette.py: FAILED - brief %s is not valid JSON: %s\n" % (args.brief, e))
        return 2
    brand = b.get("brand") if isinstance(b, dict) and isinstance(b.get("brand"), dict) else {}
    d = resolve(brand.get("palette"))
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
    for n in d["notes"]:
        sys.stderr.write("[palette] %s\n" % n)
    print(json.dumps({k: d[k] for k in ("BG", "FG", "ACCENT", "BAND", "CAP_FG")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
