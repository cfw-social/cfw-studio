"""Shared helpers for b-svg-diagram: text width, ramps, the style block, a PNG preview.

Standard library only. Imported by svg_check.py and svg_make.py (same folder).
"""
import os
import shutil
import subprocess

WIDTH = 680                 # the one fixed viewBox width
PAD_BOTTOM = 24             # space below the lowest element
PAD_BOTTOM_RANGE = (16, 48)
SIZES = {"th": 14, "ts": 12, "sub": 12}
BOX_PAD = 16                # left and right padding inside a box
CANVAS = {"light": "#FFFFFF", "dark": "#1A1A18"}   # assumed page colours for contrast

# name: (light fill, light stroke, light title, light sub, dark fill, dark stroke, dark title, dark sub)
RAMPS = {
    "gray":  ("#F1EFE8", "#5F5E5A", "#2C2C2A", "#5F5E5A", "#2C2C2A", "#B4B2A9", "#F1EFE8", "#B4B2A9"),
    "teal":  ("#E1F5EE", "#0F6E56", "#04342C", "#0F6E56", "#04342C", "#5DCAA5", "#9FE1CB", "#5DCAA5"),
    "amber": ("#FAEEDA", "#854F0B", "#412402", "#854F0B", "#412402", "#EF9F27", "#FAC775", "#EF9F27"),
    "coral": ("#FAECE7", "#993C1D", "#4A1B0C", "#993C1D", "#4A1B0C", "#F0997B", "#F5C4B3", "#F0997B"),
    "blue":  ("#E6F1FB", "#185FA5", "#042C53", "#185FA5", "#042C53", "#85B7EB", "#B5D4F4", "#85B7EB"),
}
NEUTRAL = "gray"            # the neutral ramp never counts toward the 2-3 ramp limit
MAX_RAMPS = 3

_NARROW = set("il.,;:'|!1tfjI()[]/ ")
_WIDE = set("mwMW@%")


def char_units(ch):
    if ch == " ":
        return 0.28
    if ch in _NARROW:
        return 0.30
    if ch in _WIDE:
        return 0.86
    if ch.isupper():
        return 0.68
    if ch.isdigit():
        return 0.56
    return 0.53


def text_width(text, size, weight=400):
    """Estimated rendered width in px. Deliberately a little generous."""
    w = sum(char_units(c) for c in text) * size
    if weight >= 500:
        w *= 1.06
    return w


def box_width(labels, size_title=14, size_sub=12, pad=BOX_PAD, minimum=0):
    """Box width from the longest label. labels is a list of (text, 'th'|'sub'|'ts')."""
    widest = 0.0
    for text, cls in labels:
        size = SIZES.get(cls, 12)
        widest = max(widest, text_width(text, size, 500 if cls == "th" else 400))
    return max(minimum, int(widest + 2 * pad + 0.999))


def viewbox_height(lowest, pad=PAD_BOTTOM):
    return int(lowest + pad + 0.999)


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def style_block(ramps_used):
    """One <style> element: light rules, then a dark-mode block. Colours live here only."""
    light = [
        ".th{font-size:14px;font-weight:500;fill:#2C2C2A}",
        ".ts{font-size:12px;fill:#444441}",
        ".sub{font-size:12px;fill:#5F5E5A}",
        ".conn{fill:none;stroke:#5F5E5A;stroke-width:1}",
        ".leader{fill:none;stroke:#888780;stroke-width:0.5;stroke-dasharray:3 3}",
        ".axis{fill:none;stroke:#888780;stroke-width:1}",
        ".arrowhead{fill:#5F5E5A}",
    ]
    dark = [
        ".th{fill:#F1EFE8}",
        ".sub{fill:#B4B2A9}",
        ".ts{fill:#D3D1C7}",
        ".conn{stroke:#B4B2A9}",
        ".leader{stroke:#888780}",
        ".axis{stroke:#888780}",
        ".arrowhead{fill:#B4B2A9}",
    ]
    for name in sorted(set(ramps_used) | {NEUTRAL}):
        lf, ls, lt, lsub, df, ds, dt, dsub = RAMPS[name]
        c = ".c-" + name
        light += [f"{c} .shape{{fill:{lf};stroke:{ls};stroke-width:0.5}}",
                  f"{c} .th{{fill:{lt}}}", f"{c} .sub{{fill:{lsub}}}"]
        dark += [f"{c} .shape{{fill:{df};stroke:{ds}}}",
                 f"{c} .th{{fill:{dt}}}", f"{c} .sub{{fill:{dsub}}}"]
    return ("<style>\n" + "\n".join(light) + "\n@media (prefers-color-scheme: dark){\n"
            + "\n".join(dark) + "\n}\n</style>")


def wrap_svg(title, desc, body, lowest, ramps_used, extra_defs=""):
    height = viewbox_height(lowest)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH * 2}" height="{height * 2}" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="Helvetica, Arial, sans-serif" role="img">\n'
        f"<title>{esc(title)}</title>\n<desc>{esc(desc)}</desc>\n"
        f"{style_block(ramps_used)}\n"
        f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path class="arrowhead" d="M1 1L9 5L1 9z"/></marker>'
        f"{extra_defs}</defs>\n{body}\n</svg>\n"
    )


def render_png(svg_path, png_path, scale=2):
    """Preview PNG with rsvg-convert. Returns 0 done, 3 tool missing, 1 failed.

    Passes paths as separate arguments. Never builds a command from diagram text.
    """
    tool = shutil.which("rsvg-convert")
    if not tool:
        return 3
    r = subprocess.run([tool, "-z", str(scale), "-o", png_path, svg_path],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return 0 if r.returncode == 0 and os.path.isfile(png_path) else 1
