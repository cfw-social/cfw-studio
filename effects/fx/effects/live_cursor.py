"""live_cursor: a design-tool cursor drags a selection box around the subject, with live size numbers."""
import functools, math
import numpy as np, cv2
from ..anim import ease, clamp, lerp
from ..compose import centroid
from ..core import register
from . import _scene as S

_ARROW = [(0.0, 0.0), (0.0, 0.86), (0.20, 0.68), (0.33, 0.98), (0.46, 0.92), (0.33, 0.62), (0.60, 0.62)]

@functools.lru_cache(maxsize=32)
def _cursor(size, edge_rgb, fill_rgb):
    """Arrow filled with the fill colour with a dark outline. Returns (rgba, tip_x, tip_y)."""
    ss = 4; pad = max(2, size // 8); w = int(size * 0.7) + 2 * pad; h = size + 2 * pad
    pts = (np.array(_ARROW, np.float64) * size + pad) * ss; pts = pts.astype(np.int32)
    dark = np.zeros((h * ss, w * ss), np.uint8); white = np.zeros_like(dark)
    cv2.fillPoly(dark, [pts], 255); cv2.polylines(dark, [pts], True, 255, max(2, int(size * 0.14 * ss)), cv2.LINE_AA)
    cv2.fillPoly(white, [pts], 255)
    ad = cv2.resize(dark, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    aw = cv2.resize(white, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    s = np.empty((h, w, 4), np.float32)
    s[..., :3] = np.array(edge_rgb, np.float32) * (1 - aw[..., None]) + np.array(fill_rgb, np.float32) * aw[..., None]
    s[..., 3] = np.maximum(ad, aw); s.setflags(write=False)
    return s, pad, pad

def _box_target(ctx, p, st):
    """Target box (x0, y0, x1, y1) in frame px for this frame."""
    W, H = ctx.W, ctx.H; tg = p["target"]
    if isinstance(tg, (list, tuple)):
        return tg[0] * W, tg[1] * H, (tg[0] + tg[2]) * W, (tg[1] + tg[3]) * H
    if tg == "subject":
        c = centroid(ctx.mask[::4, ::4])
        if c is None: cur = st.get("_sbox") or (0.3 * W, 0.2 * H, 0.7 * W, 0.8 * H)
        else:
            cur = tuple(v * 4 for v in c[2]); prev = st.get("_sbox")
            if prev: cur = tuple(a * 0.75 + b * 0.25 for a, b in zip(prev, cur))
        st["_sbox"] = cur
        return cur
    cx, cy, w, h = S.head(ctx)
    y0 = cy - h / 2; bw = 1.5 * w; bh = 1.9 * h
    return cx - bw / 2, y0, cx + bw / 2, y0 + bh

def _tag_size(S_):
    """Font size and height of the cursor's name tag for a frame whose shorter side is S_."""
    fs = max(8, int(S_ * 0.03)); return fs, int(fs * 1.75)

def _keep_inside(box, W, H, S_):
    """Pull the box into the frame (margin 4% of S, extra room on top for the size pill).
    The bottom-right corner, where the cursor rests, stays at least a tag height (and the cursor's own size) from the right and bottom edges."""
    mg = S_ * 0.04; cs = max(14, int(S_ * 0.062)); mb = max(mg, _tag_size(S_)[1] + 2.0, cs * 1.15 + 2.0); x0, y0, x1, y1 = box
    return max(x0, mg), max(y0, mg + S_ * 0.06), max(min(x1, W - mb), mg + 4), max(min(y1, H - mb), mg + S_ * 0.06 + 4)

@register("live_cursor", defaults=dict(target="head", name="You", color="accent", tag_color="bg", tag_text="text",
                                       glide=0.12, drag_end=0.5, fade_out=0.15, thickness=None))
def live_cursor(ctx, p):
    """A design-tool arrow cursor glides in, then drags a selection box around the subject.
    The box has a thin outline, eight small square handles and a pill with the live size ("W x H").
    The cursor wears a small name tag. When the drag ends it rests on the bottom-right handle, then everything fades. The bottom-right corner is kept a
    tag height away from the right and bottom edges, and the tag flips to the left or above the cursor when it would
    run out of the frame.
    target: "head" (head and shoulders), "subject" (matte box) or [x, y, w, h] as fractions of the frame.
    name: text on the cursor tag. color: outline and pill colour (a palette role, "#rrggbb" or RGB).
    tag_color / tag_text: tag fill and text colours. glide / drag_end: end of the glide-in and of the drag (fractions of
    the effect). fade_out: the last fraction that fades out. thickness: outline width in px (default about S/400)."""
    F = ctx.frame; H, W = ctx.H, ctx.W; S_ = min(W, H); st = ctx.state; u = S.progress(ctx)
    x0, y0, x1, y1 = _keep_inside(_box_target(ctx, p, st), W, H, S_)
    acc = S.rgbf(ctx, p["color"]); line_rgb = S.mix(acc, (1, 1, 1), 0.45)
    dark = S.rgbf(ctx, "outline"); tagc = S.rgbf(ctx, p["tag_color"]); tagt = S.rgbf(ctx, p["tag_text"])
    g = max(p["glide"], 1e-3); d1 = max(p["drag_end"], g + 1e-3)       # d1 > g always: the drag has a length even for glide = drag_end = 0
    e = ease("in_out_cubic", (u - g) / (d1 - g))
    op = clamp((1 - u) / max(p["fade_out"], 1e-3), 0, 1)
    tipx, tipy = lerp(x0, x1, e), lerp(y0, y1, e)               # the corner the cursor is dragging
    if u < g:                                                    # glide in from off-frame
        a = ease("out_cubic", u / g); sx, sy = W + 0.05 * S_, H * 0.85
        cx, cy = lerp(sx, x0, a), lerp(sy, y0, a)
    else:
        cx, cy = tipx, tipy
        if u > d1:
            cx += S_ * 0.004 * math.sin(2 * math.pi * ctx.t * 0.9); cy += S_ * 0.004 * math.cos(2 * math.pi * ctx.t * 0.7)
    L = np.zeros((H, W, 4), np.float32)
    bw, bh = tipx - x0, tipy - y0
    if u >= g and bw > 2 and bh > 2:
        th = int(round(p["thickness"] if p["thickness"] else max(1.0, S_ / 400)))
        m = np.zeros((H, W), np.uint8)
        cv2.rectangle(m, (int(round(x0)), int(round(y0))), (int(round(tipx)), int(round(tipy))), 255, th, cv2.LINE_AA)
        L[..., 3] = m.astype(np.float32) / 255; L[..., :3] = line_rgb
        hs = max(5, int(round(S_ / 60)))
        hsprite = S.rrect(hs, hs, max(1, hs // 6), S.rgbf(ctx, "paper"), border=max(1, hs // 6), border_rgb=dark)
        mx, my = (x0 + tipx) / 2, (y0 + tipy) / 2
        for hx, hy in ((x0, y0), (mx, y0), (tipx, y0), (x0, my), (tipx, my), (x0, tipy), (mx, tipy), (tipx, tipy)):
            S.blit(L, hsprite, hx - hs / 2, hy - hs / 2)
        fs = max(8, int(S_ * 0.026)); sp, pad, base, tw = S.line("%d x %d" % (round(bw), round(bh)), "sans-bold", fs, S.key(S.rgbf(ctx, "outline")))
        ph, pw = int(fs * 1.7), int(tw + fs * 1.3)
        pill = S.rrect(pw, ph, ph // 4, acc)
        px = int(round(min(max((x0 + tipx) / 2 - pw / 2, 2), max(2, W - pw - 2)))); py = int(round(max(2, y0 - ph - S_ * 0.012)))
        S.blit(L, pill, px, py); S.blit(L, sp, px + (pw - tw) / 2 - pad, py + ph / 2 + 0.36 * fs - base)
    cs = max(14, int(S_ * 0.062)); spr, ox, oy = _cursor(cs, S.key(dark), S.key(S.rgbf(ctx, "paper")))
    fs, th_ = _tag_size(S_); name = str(p["name"])
    if name:
        tsp, tpad, tbase, tw = S.line(name, "sans-bold", fs, S.key(tagt))
        tw_ = int(tw + fs * 1.4)
        tag = S.rrect(tw_, th_, th_ // 3, tagc, border=1, border_rgb=S.mix(tagc, (1, 1, 1), 0.35))
        tx, ty = cx + cs * 0.42, cy + cs * 0.95                     # below and right of the arrow ...
        if 0 <= cx <= W and 0 <= cy <= H:                                # once the cursor is in the frame, keep its tag in too
            if tx + tw_ > W - 2: tx = cx - cs * 0.30 - tw_             # flipped to the left near the right edge
            if ty + th_ > H - 2: ty = cy - cs * 0.20 - th_             # and above near the bottom edge
            tx, ty = min(max(tx, 2), max(2, W - tw_ - 2)), min(max(ty, 2), max(2, H - th_ - 2))
        S.blit(L, tag, tx, ty); S.blit(L, tsp, tx + (tw_ - tw) / 2 - tpad, ty + th_ / 2 + 0.36 * fs - tbase)
    S.blit(L, spr, cx - ox, cy - oy)
    a = L[..., 3:4] * op
    return (F * (1 - a) + L[..., :3] * a).astype(np.float32)
