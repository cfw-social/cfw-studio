import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

@register("follow_button", defaults=dict(label="Follow", done_label="Following", tap_at=0.9, at=0.1, pos=[0.5, 0.2],
                                         scale=1.0, color="accent", done_color="ok", text_color="paper",
                                         ripple="paper", font="nunito-bold", plus=True, check=True))
def follow_button(ctx, p):
    """A pill button pops in (default upper middle), a tap ripple rings out at tap_at, the pill squashes and its label
    flips from `label` (with a +) to `done_label` (with a check). Generic button, no platform artwork; silent by design,
    so it can sit on a visual end card."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["scale"]; out = ctx.frame.copy()
    t = ctx.t - p["at"]
    if t < 0: return out
    done = ctx.t >= p["tap_at"]
    k = ease("out_back", t / 0.35)
    lab = p["done_label"] if done else p["label"]
    tx = U.text(lab, p["font"], 34 * u, U.c255(pal, p["text_color"]))
    ic = 26 * u if (p["plus"] and not done) or (p["check"] and done) else 0
    bw = tx.shape[1] + ic + 64 * u; bh = 74 * u
    col = U.rgb(pal, p["done_color"] if done else p["color"])
    btn = U.panel(bw, bh, bh / 2, col)
    x0 = (bw - tx.shape[1] - ic - (10 * u if ic else 0)) / 2
    if ic and not done:
        c = x0 + ic / 2; m = bh / 2
        U.put(btn, U.panel(ic, 4.5 * u, 2, U.rgb(pal, "paper")), c, m, anchor="cm"); U.put(btn, U.panel(4.5 * u, ic, 2, U.rgb(pal, "paper")), c, m, anchor="cm")
    elif ic:
        U.check_mark(btn, x0 + ic / 2, bh / 2, ic * 0.55, U.rgb(pal, "paper"), 4.5 * u)
    U.put(btn, tx, x0 + ic + (10 * u if ic else 0), bh / 2, anchor="lm")
    dt = ctx.t - p["tap_at"]
    sq = 1.0 - 0.1 * np.sin(np.pi * clamp(dt / 0.22)) if 0 <= dt <= 0.22 else 1.0
    cx, cy = p["pos"][0] * W, p["pos"][1] * H
    U.put(out, U.scaled(btn, clamp(k, 0, 1.15) * sq), cx, cy, clamp(t / 0.15), anchor="cm")
    if 0 <= dt <= 0.6:
        r = lerp(20 * u, 110 * u, ease("out_cubic", dt / 0.6)); a = 1 - dt / 0.6
        d = int(2 * r + 12); ring = np.zeros((d, d, 4), np.float32)
        U.circle(ring, r + 6, r + 6, r, U.rgb(pal, p["ripple"]), max(1, int(4 * u)))
        U.circle(ring, r + 6, r + 6, r * 0.25, U.rgb(pal, p["ripple"]))
        U.put(out, ring, cx + bw * 0.18, cy, 0.85 * a, anchor="cm")
    return out
