import numpy as np
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

@register("checklist", defaults=dict(title="Editing your clip", counter="{done} of {n} done",
                                     items=["Trimmed the start", "Added captions", "Warmed the skin tone", "Leveled the audio", "Saved the vertical cut"],
                                     ticks=None, first=0.45, pos=[0.07, 0.50], width=0.86, row_h=0.085, radius=34,
                                     panel="panel", panel_alpha=0.72, blur=20, text_color="text", check="ok",
                                     font="nunito", slide=0.45, reframe=None))
def checklist(ctx, p):
    """A to-do list panel slides in and ticks its items one by one (check pops, line brightens, counter counts up).
    ticks: list of seconds, one per item; default spreads them from `first` to 0.45 s before the end.
    pos / width are fractions of W/H; row_h is a fraction of W. reframe {"scale": 1.1, "x": -0.2, "y": 0} moves the clip
    first to make room for a side panel (for example pos [0.48, 0.12], width 0.48 on a square or 4:5 frame)."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx)
    out = ctx.frame
    if p["reframe"]:
        rf = p["reframe"]; out, _ = U.reframe(out, rf.get("scale", 1.0), rf.get("x", 0.0), rf.get("y", 0.0))
    out = out.copy()
    items = list(p["items"]); n = len(items)
    ticks = p["ticks"] or [p["first"] + i * (max(0.1, ctx.dur - 0.9) / max(1, n)) for i in range(n)]
    done = sum(ctx.t >= tk for tk in ticks)
    k = ease("out_cubic", ctx.t / max(0.05, p["slide"]))
    rowh = p["row_h"] * W; pad = 34 * u
    pw = p["width"] * W; ph = pad * 2 + 110 * u + rowh * n
    x = p["pos"][0] * W + (1 - k) * 120 * u; y = p["pos"][1] * H
    tc = U.c255(pal, p["text_color"]); ck = U.rgb(pal, p["check"]); paper = U.rgb(pal, "paper")
    U.frost(out, x, y, pw, ph, p["radius"] * u, p["blur"], U.rgb(pal, p["panel"]), p["panel_alpha"], 0.18, 0.3, k, u)
    U.put(out, U.text(p["title"], p["font"], 26 * u, tc), x + pad, y + pad, 0.7 * k)
    U.put(out, U.text(p["counter"].format(done=done, n=n), p["font"], 44 * u, tc), x + pad, y + pad + 34 * u, k)
    ry = y + pad + 110 * u
    for i, it in enumerate(items):
        on = ctx.t >= ticks[i]
        cy = ry + rowh * (i + 0.5); cx = x + pad + 25 * u; r = 25 * u
        if i:
            U.put(out, U.panel(pw - 2 * pad, max(1, 1.2 * u), 0, paper, 0.1), x + pad, ry + rowh * i, k)
        if on:
            s = ease("out_back", (ctx.t - ticks[i]) / 0.3); rr = r * lerp(0.8, 1.0, s)
            d = int(2 * rr + 6); dot = np.zeros((d, d, 4), np.float32)
            U.circle(dot, rr + 3, rr + 3, rr, ck); U.check_mark(dot, rr + 3, rr + 3, rr * 0.9, paper, 5 * u)
            U.put(out, dot, cx - rr - 3, cy - rr - 3, k)
        else:
            ring = np.zeros((int(2 * r + 6), int(2 * r + 6), 4), np.float32)
            U.circle(ring, r + 3, r + 3, r - 1.5 * u, paper, max(1, int(3 * u)))
            U.put(out, ring, cx - r - 3, cy - r - 3, 0.35 * k)
        U.put(out, U.text(it, p["font"], 34 * u, tc), cx + r + 20 * u, cy, (1.0 if on else 0.55) * k, anchor="lm")
    return out
