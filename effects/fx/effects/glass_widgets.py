import numpy as np
from ..core import register
from ..anim import ease, clamp
from . import _ui as U

_DEFAULT_WIDGETS = [
    {"kind": "label", "pos": [0.035, 0.07], "w": 0.30, "h": 0.19, "title": "Today", "value": "One take", "chip": "no edits", "at": 0.05},
    {"kind": "stat", "pos": [0.665, 0.07], "w": 0.30, "h": 0.22, "title": "Take", "value": "01", "sub": "one clip", "at": 0.2},
    {"kind": "progress", "pos": [0.035, 0.50], "w": 0.31, "h": 0.19, "title": "Render", "at": 0.35},
    {"kind": "dots", "pos": [0.655, 0.50], "w": 0.31, "h": 0.19, "title": "Looks", "count": 7, "sub": "same clip", "at": 0.5},
]

@register("glass_widgets", defaults=dict(widgets=None, blur=22, tint="paper", tint_alpha=0.16, rim_alpha=0.45, shadow=0.25,
                                         radius=30, text_color="text", accent="accent", track="paper", font="nunito",
                                         pop=0.45, bob=6, fade_out=0.25, layer="front", ui_scale=1.0))
def glass_widgets(ctx, p):
    """Several small frosted-glass widgets pop in around the subject and bob gently up and down (vertical only, never
    circling). widgets: list of {"kind": label|stat|progress|dots, "pos": [x, y] (top-left, fractions of W and H),
    "w": width / W, "h": height / W, "at": seconds, "title", "value", "sub", "chip", "count", "fill"}.
    progress fills with the effect's progress unless "fill" (0..1) is given; dots light up one by one.
    layer front = over the subject; behind = the subject passes in front of the widgets (needs a matte).
    ui_scale (default 1.0) scales the text and padding inside the widgets (widget sizes stay as given).
    Tint, text, accent, track, and the glass rim are palette roles, at any ui_scale."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]
    out = F.copy()
    tc = U.c255(pal, p["text_color"]); ac = U.c255(pal, p["accent"]); acf = U.rgb(pal, p["accent"])
    tint = U.rgb(pal, p["tint"]); trk = U.rgb(pal, p["track"])
    fo = 1.0
    if p["fade_out"] > 0 and ctx.t > ctx.dur - p["fade_out"]:
        fo = clamp((ctx.dur - ctx.t) / p["fade_out"])
    prog = clamp((ctx.t - 0.6) / max(0.1, ctx.dur - 1.0))
    for wd in (p["widgets"] or _DEFAULT_WIDGETS):
        at = wd.get("at", 0.0)
        k = ease("out_back", (ctx.t - at) / max(0.05, p["pop"])) if ctx.t >= at else 0.0
        if k <= 0: continue
        op = clamp(k * 1.4) * fo
        sc = 0.6 + 0.4 * k
        w, h = wd.get("w", 0.3) * W, wd.get("h", 0.2) * W
        cx = wd["pos"][0] * W + w / 2
        cy = wd["pos"][1] * H + h / 2 + np.sin((ctx.t + at * 3) * 2.2) * p["bob"] * u
        sw, sh = w * sc, h * sc
        x0, y0 = cx - sw / 2, cy - sh / 2
        U.frost(out, x0, y0, sw, sh, p["radius"] * u * sc, p["blur"], tint, p["tint_alpha"], p["rim_alpha"], p["shadow"], op, u, rim_color=U.rgb(pal, p["text_color"]))
        card = _content(wd, int(w), int(h), u, tc, ac, acf, trk, p["font"], prog, ctx.t, U.c255(pal, "paper"))
        U.put(out, U.scaled(card, sc), x0, y0, op)
    if p["layer"] == "behind":
        mm = m[..., None]; out = out * (1 - mm) + F * mm
    return out

def _content(wd, w, h, u, tc, ac, acf, trk, font, prog, t, paper):
    c = np.zeros((h, w, 4), np.float32); pad = 24 * u; kind = wd.get("kind", "label")
    if wd.get("title"):
        U.put(c, U.text(wd["title"], font, 24 * u, tc), pad, pad, 0.9)
    y = pad + 34 * u
    if kind == "label":
        if wd.get("value"): U.put(c, U.text(wd["value"], font, 32 * u, tc), pad, y); y += 48 * u
        if wd.get("chip"):
            ts = U.text(wd["chip"], font, 22 * u, paper)
            chip = U.panel(ts.shape[1] + 24 * u, ts.shape[0] + 8 * u, 99, acf)
            U.put(chip, ts, 12 * u, 4 * u); U.put(c, chip, pad, y + 6 * u)
    elif kind == "stat":
        v = U.text(wd.get("value", "01"), font, 100 * u, tc); U.put(c, v, pad - 4 * u, y - 6 * u); y += v.shape[0] - 6 * u
        if wd.get("sub"): U.put(c, U.text(wd["sub"], font, 24 * u, tc), pad, y, 0.85)
    elif kind == "progress":
        f = clamp(wd["fill"]) if wd.get("fill") is not None else prog
        U.put(c, U.text(f"{int(round(f * 100))}%", font, 54 * u, tc), pad, y - 4 * u)
        by = h - pad - 14 * u; bw = w - 2 * pad
        U.put(c, U.panel(bw, 14 * u, 7 * u, trk, 0.25), pad, by)
        if f > 0.01: U.put(c, U.panel(max(14 * u, bw * f), 14 * u, 7 * u, trk, 1.0), pad, by)
    elif kind == "dots":
        n = int(wd.get("count", 7)); lit = int(prog * (n - 0.01)) if wd.get("lit") is None else int(wd["lit"])
        gap = (w - 2 * pad) / n; r = min(15 * u, gap * 0.42)
        for i in range(n):
            cx, cy = pad + gap * (i + 0.5), y + 40 * u
            if i <= lit:
                g = np.zeros_like(c); U.circle(g, cx, cy, r * 1.6, acf)
                import cv2
                g[..., 3] = cv2.GaussianBlur(g[..., 3], (0, 0), max(1, 6 * u)) * 0.6; U.put(c, g, 0, 0)
                U.circle(c, cx, cy, r, acf)
            else:
                d = U.panel(2 * r, 2 * r, r, trk, 0.3); U.put(c, d, cx - r, cy - r)
        if wd.get("sub"): U.put(c, U.text(wd["sub"], font, 22 * u, tc), pad, h - pad - 26 * u, 0.85)
    return c
