import math
import numpy as np, cv2
from ..core import register
from ..anim import ease
from ._scene import rgbf, head, progress

@register("blade_slice", defaults=dict(through=None, angle=-20.0, offset=0.045, gap="bg", line="text", gap_dark=0.35,
                                       spread=0.003, draw=0.15, split=0.45, back_at=0.75, glow=0.5))
def blade_slice(ctx, p):
    """One thin light line cuts the frame. The two halves slide apart along the cut and keep playing, then slide back.
    through: [x, y] as fractions of the frame the cut passes through (default: the subject's neck, about 0.85 head
    heights below the head centre; the frame centre when there is no subject). angle: cut angle in
    degrees (negative = rising to the right). offset: how far each half slides, as a fraction of the width.
    gap: colour that shows where the halves leave a gap (darkened by gap_dark). line: colour of the hairline and the rims (default: the text palette role).
    spread: tiny opening between the halves (fraction of the short side). glow: strength of the soft glow of the line.
    draw / split / back_at: the line draws in over the first `draw` of the effect, the halves split until `split`, and
    slide back from `back_at` on (all as fractions of the effect length). The last rendered frame is the plain frame."""
    F = ctx.frame; H, W = ctx.H, ctx.W; S = min(W, H); u = progress(ctx)
    if p["through"] is None:                                   # the neck: ~0.85 head heights under the head centre
        if (ctx.mask[::4, ::4] > 0.5).sum() >= 12: hx, hy, _, hh = head(ctx); px, py = hx, hy + 0.85 * hh
        else: px, py = W / 2, H / 2
    else: px, py = p["through"][0] * W, p["through"][1] * H
    th = math.radians(p["angle"]); d = np.array([math.cos(th), math.sin(th)], np.float32); n = np.array([-d[1], d[0]], np.float32)
    # slide amount 0..1: out_expo apart, then in_out_cubic back
    sp = ease("out_expo", (u - p["draw"]) / max(1e-3, p["split"] - p["draw"]))
    sp *= 1 - ease("in_out_cubic", (u - p["back_at"]) / max(1e-3, 0.95 - p["back_at"]))
    prog = ease("out_cubic", u / max(1e-3, p["draw"]))
    fade = 1 - ease("in_out_cubic", (u - p["back_at"]) / max(1e-3, 1.0 - p["back_at"]))
    if (prog <= 0 and sp <= 0) or (u >= 1.0 and sp <= 0): return F.copy()
    key = ("_grid", H, W)
    if key not in ctx.state:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); ctx.state[key] = (xx, yy)
    xx, yy = ctx.state[key]
    side = (xx - px) * n[0] + (yy - py) * n[1]                 # signed distance to the cut (negative = upper half)
    along = (xx - px) * d[0] + (yy - py) * d[1]
    off = p["offset"] * W * sp; sg = p["spread"] * S * sp
    lc = np.array(rgbf(ctx, p["line"]), np.float32)
    gapc = np.array(rgbf(ctx, p["gap"]), np.float32) * (1 - p["gap_dark"])
    out = F.copy()
    if sp > 1e-4:
        cover = np.ones((H, W), np.float32)
        def shifted(sgn):
            T = sgn * (off * d - sg * n)
            M = np.float32([[1, 0, T[0]], [0, 1, T[1]]])
            img = cv2.warpAffine(F, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            cov = cv2.warpAffine(cover, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            return img, cov
        up, cu = shifted(+1); lo, cl = shifted(-1)
        au = np.clip(0.5 - (side + sg), 0, 1); al = np.clip(0.5 + (side - sg), 0, 1)     # 1 px soft edges
        gapa = np.clip(1 - au - al, 0, 1)
        base = np.empty_like(F); base[...] = gapc
        out = base * gapa[..., None] + up * (au * cu)[..., None] + lo * (al * cl)[..., None]
        # exposed strip where a half slid off the frame: show the gap colour (already in base); keep alpha sums honest
        miss = np.clip(1 - gapa - au * cu - al * cl, 0, 1)[..., None]; out = out + base * miss
        rim_w = max(1.0, S / 700.0)
        rim = np.clip(1 - (np.abs(side) - sg - 0.5) / rim_w, 0, 1) * np.clip(np.abs(side) - sg + 0.5, 0, 1)
        rim = rim * 1.0 * fade
        out = out * (1 - rim[..., None]) + lc * rim[..., None]
    # hairline + glow, drawn along the cut from one edge to the other
    Ld = 0.5 * math.hypot(W, H)
    head_pos = -Ld + 2 * Ld * prog
    on = np.clip((head_pos - along) / 2.0 + 0.5, 0, 1) if prog < 1 else 1.0
    lw = max(1.0, S / 500.0)
    core = np.clip(1 - (np.abs(side) - lw * 0.5), 0, 1)
    glow = np.exp(-(side / (lw * 6)) ** 2) * p["glow"] * 0.6
    a = np.clip(core + glow, 0, 1) * on * (fade if sp > 0 or u > p["back_at"] else 1.0)
    if sp > 1e-4: a = a * np.clip(1 - sp * 1.0, 0, 1)            # once split, the rims carry the line
    out = out * (1 - a[..., None]) + lc * a[..., None]
    return np.clip(out, 0, 1).astype(np.float32)
