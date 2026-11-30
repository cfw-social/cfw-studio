#!/usr/bin/env python3
"""Resolve the reel palette from brief.json through the shared fx conversion.

  python3 palette_resolve.py [--brief brief.json] [--out work/palette.json]

No palette in the brief uses the navy-amber preset. A brand palette
{bg, fg, accent} or {primary, secondary, accent} is mapped by
effects/fx/palette.py. Missing roles stay navy-amber. Explicit roles in the
same object win. Prints JSON: palette, bg, fg, accent (each colour #RRGGBB).
"""
import argparse
import importlib.util
import json
import os
import sys

_FX = None


def fx_palette():
    """Load effects/fx/palette.py. That module uses the standard library only."""
    global _FX
    if _FX is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.abspath(os.path.join(here, "..", "..", "..", "effects", "fx", "palette.py"))
        spec = importlib.util.spec_from_file_location("cfw_fx_palette", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("palette_resolve.py: shared palette converter not found")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _FX = mod
    return _FX


def brand_palette(brief):
    brand = brief.get("brand") if isinstance(brief, dict) else None
    if not isinstance(brand, dict):
        return None
    pal = brand.get("palette")
    return pal if isinstance(pal, dict) and pal else None


def resolve(brief):
    """Return {palette, bg, fg, accent}. `palette` is the fx palette object."""
    mod = fx_palette()
    src = brand_palette(brief)
    pal = mod.load_palette(src)
    return {
        "palette": pal,
        "bg": mod.role_hex(pal, "bg"),
        "fg": mod.role_hex(pal, "text"),
        "accent": mod.role_hex(pal, "accent"),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description="Resolve the checklist-explainer palette.")
    p.add_argument("--brief", default="brief.json")
    p.add_argument("--out", default="")
    args = p.parse_args(argv)
    if os.path.isfile(args.brief):
        with open(args.brief, encoding="utf-8") as fh:
            brief = json.load(fh)
    else:
        brief = {}
    got = resolve(brief)
    if args.out:
        folder = os.path.dirname(args.out)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
            fh.write("\n")
    print(json.dumps({k: got[k] for k in ("bg", "fg", "accent")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
