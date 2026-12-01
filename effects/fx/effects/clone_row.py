import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ._scene import head, stagger, progress
from ._util import subject


def _gain(P, gain, desat):
    """Dim and slightly desaturate a premultiplied RGBA cutout (returns a new array)."""
    out = P.copy(); rgb = out[..., :3]
    if desat > 0:
        lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
        rgb = rgb + (lum[..., None] - rgb) * desat
    out[..., :3] = rgb * gain
    return out


def _blit(dst, P, x, y, hide, opacity):
    """Composite a premultiplied RGBA cutout onto dst at (x, y), hidden where `hide` (the real subject matte) is 1. In place."""
    H, W = dst.shape[:2]; h, w = P.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    s = P[y0 - y:y1 - y, x0 - x:x1 - x]; vis = (1 - hide[y0:y1, x0:x1])[..., None] * opacity
    a = s[..., 3:4] * vis
    dst[y0:y1, x0:x1] = dst[y0:y1, x0:x1] * (1 - a) + s[..., :3] * vis


def _cut(F, M, s1):
    """Small uint8 premultiplied RGBA cut-out of the subject, shrunk to scale s1: (array, x0, y0) with the top-left in
    frame px, or None for an empty matte. Pixels outside the matte are empty, so nothing else needs to be kept."""
    ys = np.flatnonzero(M.max(1) > 0.004); xs = np.flatnonzero(M.max(0) > 0.004)
    if len(ys) == 0 or len(xs) == 0: return None
    y0, y1, x0, x1 = int(ys[0]), int(ys[-1]) + 1, int(xs[0]), int(xs[-1]) + 1
    m = M[y0:y1, x0:x1]; c = np.dstack([F[y0:y1, x0:x1] * m[..., None], m]).astype(np.float32)
    c = cv2.resize(c, (max(1, int(round(c.shape[1] * s1))), max(1, int(round(c.shape[0] * s1)))), interpolation=cv2.INTER_AREA)
    return (np.clip(c * 255 + 0.5, 0, 255).astype(np.uint8), x0, y0)


def _fetch(entry, box, s1):
    """Float RGBA canvas (scale s1) of the crop box (bx0, by0, bx1, by1) filled from a stored cut-out."""
    bx0, by0, bx1, by1 = box
    out = np.zeros((max(1, int(round((by1 - by0) * s1))), max(1, int(round((bx1 - bx0) * s1))), 4), np.float32)
    if entry is None: return out
    a, x0, y0 = entry; ox, oy = int(round((x0 - bx0) * s1)), int(round((y0 - by0) * s1))
    X0, Y0, X1, Y1 = max(0, ox), max(0, oy), min(out.shape[1], ox + a.shape[1]), min(out.shape[0], oy + a.shape[0])
    if X1 > X0 and Y1 > Y0: out[Y0:Y1, X0:X1] = a[Y0 - oy:Y1 - oy, X0 - ox:X1 - ox].astype(np.float32) / 255
    return out


@register("clone_row", defaults=dict(per_side=3, scale_step=0.72, spread=1.1, rise=0.95, dim=0.14, desat=0.1, delay=0,
                                     fade_body=1.0, intro=0.35, outro=0.2, overlap=0.5))
def clone_row(ctx, p):
    """Live copies of the subject line up behind them, like a row of the same person receding to both sides.
    Every copy is the current frame's cut-out, so they all move and talk in sync with the real subject.
    per_side = copies on each side. scale_step = size of each copy compared with the one before (0.72 = 28% smaller).
    spread = how far the nearest copy sits from the subject, in head widths (farther copies step in less and less).
    rise = how close the copies' heads are pulled up to the real head height (1 = same height, 0 = standing on the base line).
    dim and desat = how much darker and greyer each step gets. fade_body = fade the copies' lower body (1 = on, 0 = off).
    delay = frames of lag between neighbouring copies (0 = all in sync); the history kept is small uint8 cut-outs, only
    per_side * delay + 1 of them.
    overlap = how much the copies' pop-in and tuck-away overlap in time (0 = one after another, 1 = all together).
    intro and outro = fractions of the effect used to pop the copies out and tuck them back."""
    F, M = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; st = ctx.state
    n = max(0, int(p["per_side"])); out = np.array(F, np.float32)
    if n == 0: return out
    _, _, (bx0, by0, bx1, by1) = subject(ctx); hx, hy, hw, hh = head(ctx)
    bx0, bx1 = int(max(0, bx0 - 0.1 * (bx1 - bx0))), int(min(W, bx1 + 0.1 * (bx1 - bx0)))
    by0, by1 = int(max(0, by0)), int(min(H, max(by1, by0 + 8)))
    if bx1 - bx0 < 8: bx0, bx1 = 0, W
    yb = float(by1); s_step = float(p["scale_step"]); d = int(p["delay"])
    box = (bx0, by0, bx1, by1); s_hist = max(s_step, s_step ** n)          # the largest copy scale
    # history for delayed copies: small uint8 cut-outs at the largest copy scale, per_side * delay + 1 of them
    if d > 0:
        buf = st.setdefault("_buf", {}); buf[ctx.i] = _cut(F, M, s_hist)
        for k in [k for k in buf if k < ctx.i - d * n]: del buf[k]
    else: cur = np.dstack([F * M[..., None], M]).astype(np.float32)
    # sideways offsets (px): the first step is `spread` head widths, later steps shrink with the scale
    steps = np.array([float(p["spread"]) * hw * s_step ** j for j in range(n)]); offs = np.cumsum(steps)
    lim = 0.5 * W
    if offs[-1] > lim: offs *= lim / offs[-1]
    I = float(p["intro"]); O = float(p["outro"])
    u = progress(ctx)
    pin = 1.0 if I <= 0 else clamp(u / I); pout = 0.0 if O <= 0 else clamp((u - (1 - O)) / O)
    for k in range(n, 0, -1):                                     # farthest first
        s = s_step ** k; tk = stagger(pout, n - k, n, p["overlap"]); pk = stagger(pin, k - 1, n, p["overlap"])
        v = ease("out_back", pk) * (1 - ease("in_cubic", tk)); al = clamp(pk * 3) * (1 - clamp(tk * 3 - 0.2))
        if v <= 0.01 or al <= 0: continue
        if d > 0: crop = _fetch(buf.get(ctx.i - d * k, buf[min(buf)]), box, s_hist)
        else: crop = np.ascontiguousarray(cur[by0:by1, bx0:bx1])
        ch, cw = (by1 - by0), (bx1 - bx0)
        tw, th = max(2, int(round(cw * s))), max(2, int(round(ch * s)))
        P = cv2.resize(crop, (tw, th), interpolation=cv2.INTER_AREA)
        if p["fade_body"] > 0:                                    # heads and shoulders stay, the lower body melts away
            y_f0 = hy + 1.4 * hh - by0; y_f1 = hy + 3.2 * hh - by0
            ramp = np.clip((y_f1 - np.arange(ch, dtype=np.float32)) / max(1.0, y_f1 - y_f0), 0, 1)
            ramp = 1 - p["fade_body"] * (1 - ramp); ramp = cv2.resize(ramp[:, None], (1, th), interpolation=cv2.INTER_AREA)
            P = P * ramp[:, :, None]
        P = _gain(P, float(np.clip(1 - p["dim"] * k, 0.15, 1)), float(min(0.7, p["desat"] * k)))
        dy = p["rise"] * (hy - (yb + (hy - yb) * s))             # lift so the head ends near the real head height
        for side in (-1, 1):
            cx = hx + side * offs[k - 1] * v
            x = int(round(bx0 * s + cx - hx * s)); y = int(round(by0 * s + yb - yb * s + dy))
            _blit(out, P, x, y, M, al)
    m = M[..., None]
    return np.clip(out * (1 - m) + F * m, 0, 1).astype(np.float32)
