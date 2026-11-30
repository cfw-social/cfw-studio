"""Small drawing helpers shared by the UI-style overlays (glass_widgets, checklist, editor_timeline, match_cut,
toggles, command_window). Everything is float32: frames HxWx3, sprites hxwx4 straight alpha, all in [0,1].
Sizes are written for a 1080 px wide frame and scaled by unit(ctx) = W / 1080."""
import numpy as np, cv2
from ..compose import rounded_rect_mask, over
from ..palette import colorf
from .. import text as T

_RR = {}

def unit(ctx): return ctx.W / 1080.0

def rr(w, h, r):
    """Cached rounded-rect alpha (h, w) float32."""
    w, h, r = max(2, int(w)), max(2, int(h)), max(0, int(r))
    k = (w, h, min(r, w // 2, h // 2))
    if k not in _RR:
        if len(_RR) > 256: _RR.clear()
        _RR[k] = rounded_rect_mask(*k)
    return _RR[k]

def rgb(pal, c):
    """Colour param -> float RGB. Accepts a palette role, swatch, '#hex', or (r,g,b) 0-255."""
    return colorf(pal, c)

def panel(w, h, r, fill, alpha=1.0, border=None, border_px=0):
    """Solid rounded panel sprite (h, w, 4)."""
    w, h = max(2, int(w)), max(2, int(h))
    s = np.zeros((h, w, 4), np.float32); s[..., :3] = fill
    m = rr(w, h, r); s[..., 3] = m * alpha
    if border is not None and border_px > 0:
        k = np.ones((2 * border_px + 1, 2 * border_px + 1), np.uint8)
        rim = np.clip(m - cv2.erode(m, k), 0, 1)[..., None]
        s[..., :3] = s[..., :3] * (1 - rim) + np.asarray(border, np.float32) * rim
        s[..., 3:4] = np.maximum(s[..., 3:4], rim * min(1.0, alpha + 0.3))
    return s

def frost(out, x, y, w, h, r, blur=22, tint=(1, 1, 1), tint_alpha=0.16, rim_alpha=0.45, shadow=0.25, opacity=1.0, u=1.0, rim_color=(1, 1, 1)):
    """Frosted-glass rounded rect composited onto `out` in place: blurred backdrop, tint, bright rim, soft shadow.
    rim_color is float RGB. Callers that follow a palette pass a role; the default is white."""
    H, W = out.shape[:2]; x, y, w, h = int(x), int(y), int(w), int(h)
    if w < 4 or h < 4 or opacity <= 0: return out
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return out
    m = rr(w, h, r)
    if shadow > 0:
        dy = int(18 * u); pad = int(40 * u)
        sx0, sy0, sx1, sy1 = max(0, x - pad), max(0, y - pad + dy), min(W, x + w + pad), min(H, y + h + pad + dy)
        if sx1 > sx0 and sy1 > sy0:
            sm = np.zeros((sy1 - sy0, sx1 - sx0), np.float32)
            ox, oy = x - sx0, y + dy - sy0
            a0, b0 = max(0, ox), max(0, oy); a1, b1 = min(sm.shape[1], ox + w), min(sm.shape[0], oy + h)
            if a1 > a0 and b1 > b0: sm[b0:b1, a0:a1] = m[b0 - oy:b1 - oy, a0 - ox:a1 - ox]
            sm = cv2.GaussianBlur(sm, (0, 0), max(1.0, 22 * u)) * shadow * opacity
            out[sy0:sy1, sx0:sx1] *= (1 - sm[..., None])
    mg = int(blur * 3 * u) + 2
    bx0, by0, bx1, by1 = max(0, x0 - mg), max(0, y0 - mg), min(W, x1 + mg), min(H, y1 + mg)
    bl = cv2.GaussianBlur(out[by0:by1, bx0:bx1], (0, 0), max(0.5, blur * u))[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0]
    t = np.asarray(tint, np.float32)
    g = np.linspace(1.0, 0.7, h, dtype=np.float32)[y0 - y:y1 - y, None, None]
    glass = bl * (1 - tint_alpha * g) + t * tint_alpha * g
    k = max(1, int(round(1.5 * u)))
    mm = m[y0 - y:y1 - y, x0 - x:x1 - x]
    rim = np.clip(m - cv2.erode(m, np.ones((2 * k + 1, 2 * k + 1), np.uint8)), 0, 1)[y0 - y:y1 - y, x0 - x:x1 - x][..., None] * rim_alpha
    glass = glass * (1 - rim) + np.asarray(rim_color, np.float32) * rim
    a = (mm * opacity)[..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - a) + np.clip(glass, 0, 1) * a
    return out

def text(s, font, size, color, stroke=0, stroke_color=(0, 0, 0), align="left"):
    """Text sprite (h, w, 4). color: (r,g,b) ints 0-255. Cached by fx.text."""
    return T.render(str(s), font, max(6, int(size)), tuple(int(v) for v in color), int(stroke), tuple(int(v) for v in stroke_color), align=align, pad=4)

def c255(pal, c):
    return tuple(int(round(v * 255)) for v in colorf(pal, c))

def put(dst, spr, x, y, opacity=1.0, anchor="lt"):
    """Composite a sprite onto an RGB frame (or onto an RGBA canvas) at (x, y). anchor: lt | lm (left-middle) | rm | cm | ct."""
    h, w = spr.shape[:2]; x, y = float(x), float(y)
    if anchor[0] == "r": x -= w
    elif anchor[0] == "c": x -= w / 2
    if anchor[1] == "m": y -= h / 2
    x, y = int(round(x)), int(round(y))
    if dst.shape[2] == 4:
        from ..sprites import paste
        if opacity < 1: spr = spr.copy(); spr[..., 3] *= opacity
        return paste(dst, spr, x, y)
    return over(dst, spr, x, y, opacity)

def scaled(spr, k):
    if abs(k - 1) < 1e-3: return spr
    h, w = spr.shape[:2]
    return cv2.resize(np.ascontiguousarray(spr), (max(2, int(w * k)), max(2, int(h * k))), interpolation=cv2.INTER_LINEAR)

def check_mark(canvas, cx, cy, r, color, thick):
    """White-ish check stroke centred at (cx, cy), radius r, on an RGB or RGBA canvas."""
    pts = np.array([(cx - 0.45 * r, cy + 0.02 * r), (cx - 0.12 * r, cy + 0.35 * r), (cx + 0.5 * r, cy - 0.35 * r)], np.float32)
    col = tuple(float(v) for v in color) + ((1.0,) if canvas.shape[2] == 4 else ())
    cv2.polylines(canvas, [np.round(pts * 4).astype(np.int32)], False, col, max(1, int(thick)), cv2.LINE_AA, shift=2)

def circle(canvas, cx, cy, r, color, thick=-1):
    col = tuple(float(v) for v in color) + ((1.0,) if canvas.shape[2] == 4 else ())
    cv2.circle(canvas, (int(round(cx * 4)), int(round(cy * 4))), max(1, int(round(r * 4))), col, thick if thick < 0 else max(1, int(thick)), cv2.LINE_AA, shift=2)

def reframe(F, scale=1.0, dx=0.0, dy=0.0):
    """Zoom the frame about its centre and shift it by (dx, dy) fractions of W/H, edges replicated.
    Used to make room for a side panel. Returns (frame, M) so a mask can be warped the same way."""
    if abs(scale - 1) < 1e-4 and dx == 0 and dy == 0: return F, None
    H, W = F.shape[:2]
    M = np.float32([[scale, 0, (1 - scale) * W / 2 + dx * W], [0, scale, (1 - scale) * H / 2 + dy * H]])
    return cv2.warpAffine(F, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), M

def warp_mask(m, M):
    if M is None: return m
    return cv2.warpAffine(m, M, (m.shape[1], m.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

def cover_crop(F, w, h, fx=0.5, fy=0.3):
    """Cover-resize frame F into w x h, focus point (fx, fy) as fractions of F."""
    ih, iw = F.shape[:2]; s = max(w / iw, h / ih)
    rw, rh = max(w, int(iw * s + 0.5)), max(h, int(ih * s + 0.5))
    r = cv2.resize(F, (rw, rh), interpolation=cv2.INTER_AREA)
    x = int(min(max(fx * rw - w / 2, 0), rw - w)); y = int(min(max(fy * rh - h / 2, 0), rh - h))
    return r[y:y + h, x:x + w]
