import math
import numpy as np, cv2
from PIL import Image, ImageDraw
from ..core import register
from ..anim import ease, lerp, clamp
from .. import text as _T
from . import _scene as S

K_LO = 3.0          # sheet resolution: pixels per sheet unit (one unit = one frame pixel at the word view)
HI_SWITCH = 12.0    # zoom (frame px per unit) above which a sharper local sheet around the dive point is used


def _items(text, fontname, size, line_gap):
    """Per-letter placement at font size `size` px: list of dict(ch, x, y, bb=(x0,y0,x1,y1)) with the baseline origin at (x, y)."""
    f = _T.font(fontname, int(size)); asc, desc = f.getmetrics(); out = []; y = 0.0
    for line in text.split("\n"):
        for i, ch in enumerate(line):
            if ch.isspace(): continue
            x = float(f.getlength(line[:i])); bb = f.getbbox(ch, anchor="ls")
            out.append(dict(ch=ch, x=x, y=y, bb=(x + bb[0], y + bb[1], x + bb[2], y + bb[3])))
        y += (asc + desc) * line_gap
    return out


def _has_ink(text, fontname):
    """True when at least one character of `text` has a glyph with a non-empty ink box in this font."""
    return any(i["bb"][2] > i["bb"][0] and i["bb"][3] > i["bb"][1] for i in _items(text, fontname, 100, 1.0))


def _sdf(mask_u8):
    """Signed distance in pixels (positive inside the glyphs) from an antialiased 0..255 mask."""
    a = mask_u8.astype(np.float32) / 255.0; ins = (a >= 0.5).astype(np.uint8)
    din = cv2.distanceTransform(ins, cv2.DIST_L2, 5); dout = cv2.distanceTransform(1 - ins, cv2.DIST_L2, 5)
    sdf = np.where(ins > 0, din - 0.5, -(dout - 0.5)).astype(np.float32)
    edge = (a > 0.02) & (a < 0.98); sdf[edge] = np.clip(a[edge] - 0.5, -0.5, 0.5)
    return sdf


def _draw(items, fontname, size, ox, oy, scale, shape, only=None):
    """Glyphs drawn into an L image. Sheet unit (x, y) lands at pixel (ox + x*scale, oy + y*scale)."""
    im = Image.new("L", (shape[1], shape[0]), 0); d = ImageDraw.Draw(im); f = _T.font(fontname, int(size))
    for k, it in enumerate(items):
        if only is not None and k != only: continue
        d.text((ox + it["x"] * scale, oy + it["y"] * scale), it["ch"], font=f, fill=255, anchor="ls")
    return np.asarray(im)


def _build(ctx, p):
    W, H = ctx.W, ctx.H; fontname = S.pick_font(p["font"]); text = str(p["text"])
    ref = _items(text, fontname, 200, p["line_gap"])
    x0 = min(i["bb"][0] for i in ref); x1 = max(i["bb"][2] for i in ref)
    fs_u = 200.0 * (p["fit"] * W) / max(1.0, x1 - x0)                                    # font size in sheet units
    it = _items(text, fontname, fs_u * K_LO, p["line_gap"])
    bx0 = min(i["bb"][0] for i in it); bx1 = max(i["bb"][2] for i in it)
    by0 = min(i["bb"][1] for i in it); by1 = max(i["bb"][3] for i in it)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    for i in it:                                                                          # unit coordinates, ink centre = origin
        i["x"] = (i["x"] - cx) / K_LO; i["y"] = (i["y"] - cy) / K_LO
        i["bb"] = tuple((v - c) / K_LO for v, c in zip(i["bb"], (cx, cy, cx, cy)))
    iw, ih = (bx1 - bx0) / K_LO, (by1 - by0) / K_LO; pad = 0.14 * iw
    wl, hl = int((iw + 2 * pad) * K_LO), int((ih + 2 * pad) * K_LO)
    lo = _draw(it, fontname, fs_u * K_LO, wl / 2, hl / 2, K_LO, (hl, wl))
    sdf_lo = _sdf(lo)
    n = len(it); k = p["dive_letter"]; k = n // 2 if k is None else int(k) % n
    dl = _draw(it, fontname, fs_u * K_LO, wl / 2, hl / 2, K_LO, (hl, wl), only=k)
    dt = cv2.distanceTransform((dl > 127).astype(np.uint8), cv2.DIST_L2, 5)
    j = np.unravel_index(int(np.argmax(dt)), dt.shape)
    P = ((j[1] - wl / 2) / K_LO, (j[0] - hl / 2) / K_LO); r = float(dt.max()) / K_LO
    # sharp local sheet around the dive point (used at high zoom, where the coarse sheet would show wobbly edges)
    half = 1.5 * 0.5 * math.hypot(W, H) / HI_SWITCH; K_hi = float(min(12.0, 2800.0 / (2 * half)))
    nh = int(2 * half * K_hi); hx0, hy0 = P[0] - half, P[1] - half
    hi = _draw(it, fontname, fs_u * K_hi, -hx0 * K_hi, -hy0 * K_hi, K_hi, (nh, nh))
    sdf_hi = _sdf(hi)
    dh = _draw(it, fontname, fs_u * K_hi, -hx0 * K_hi, -hy0 * K_hi, K_hi, (nh, nh), only=k)
    dth = cv2.distanceTransform((dh > 127).astype(np.uint8), cv2.DIST_L2, 5)
    w = int(3 * K_hi); c0 = int(half * K_hi); win = dth[c0 - w:c0 + w, c0 - w:c0 + w]
    jj = np.unravel_index(int(np.argmax(win)), win.shape)
    if win.max() > 0:
        P = (hx0 + (c0 - w + jj[1]) / K_hi, hy0 + (c0 - w + jj[0]) / K_hi); r = float(win.max()) / K_hi
    return dict(sdf_lo=sdf_lo, M0=(wl / 2, hl / 2), pad=pad, hi=sdf_hi, hi_o=(hx0, hy0), K_hi=K_hi, nh=nh,
                P=P, r=r * 0.92, first=it[0], items=it, fs_u=fs_u)


def _warp(sdf, K, o, z, c, W, H, shift=(0.0, 0.0)):
    """Sheet SDF -> output px SDF. Output pixel = z * (sheet unit - c) + (W/2, H/2); o = pixel of sheet unit (0, 0)."""
    s = z / K
    M = np.float32([[s, 0, W / 2 - z * o[0] / K - z * c[0] + shift[0]], [0, s, H / 2 - z * o[1] / K - z * c[1] + shift[1]]])
    return cv2.warpAffine(sdf, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=-4000.0) * s


def _camera(ctx, p, g):
    """(zoom, centre) of the virtual camera over the sheet at ctx.u."""
    W, H = ctx.W, ctx.H; u = S.progress(ctx); f = g["first"]; bb = f["bb"]
    lh = max(1.0, bb[3] - bb[1]); z0 = p["start_zoom"] or max(1.8, 1.12 * H / lh)
    c0 = ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
    P, r = g["P"], g["r"]
    dive_at = clamp(p["dive_at"], 0.2, 0.95); pull = clamp(p["pull"], 0.05, dive_at)
    if u < pull:
        a = ease("in_out_cubic", u / pull)
        return math.exp(lerp(math.log(z0), 0.0, a)), (lerp(c0[0], 0.0, a), lerp(c0[1], 0.0, a))
    if u < dive_at: return 1.0, (0.0, 0.0)
    v = (u - dive_at) / (1 - dive_at)
    sh = 0.012 * min(W, H)
    zend = (1.1 * 0.5 * math.hypot(W, H) + 4 * sh) / max(r, 1e-3)
    b = v ** 1.5 if v < 1 else 1.0                                                     # accelerates into the letter
    z = math.exp(math.log(zend) * b)
    S0 = (P[0], P[1])                                                                  # P's screen offset from the centre at zoom 1
    Sc = (S0[0] * (1 - b), S0[1] * (1 - b))
    return z, (P[0] - Sc[0] / z, P[1] - Sc[1] / z)


@register("letter_dive", defaults=dict(text="dive.", font="serif-bold", dive_letter=None, sheet="paper", fit=0.9,
                                       pull=0.45, dive_at=0.6, start_zoom=None, shadow=0.55, line_gap=0.95))
def letter_dive(ctx, p):
    """The picture becomes a huge sheet of paper with a word cut out of it, and the live video shows through the letters.
    The camera starts very close on the first letter, slides along the word, pulls back until the whole word fits
    (about `fit` of the width), holds, then dives into one letter until the hole fills the frame. It ends on the plain
    live frame, so use it as a transition into the next beat.
    text = the word (use \\n for lines; empty or blank text returns the frame unchanged); font = a kind (serif-bold,
    sans-black, ...), a name from fx.text.FONTS or the path of a font file (via pick_font); line_gap = line spacing
    multiplier for several lines; dive_letter =
    index of the letter to dive through (default the middle one); sheet = paper colour (role, #hex or RGB);
    fit = word width as a fraction of the frame; pull / dive_at = share of the time when the pull-back ends and the dive
    starts; start_zoom = zoom of the opening shot (default: first letter taller than the frame); shadow = strength of
    the soft inner shadow that gives the paper some thickness."""
    F = ctx.frame; W, H = ctx.W, ctx.H; st = ctx.state
    if not _has_ink(str(p["text"]), S.pick_font(p["font"])): return F.copy()     # no word (or only blanks / zero-width marks): nothing to cut out
    if "_ld" not in st: st["_ld"] = _build(ctx, p)
    g = st["_ld"]; z, c = _camera(ctx, p, g)
    vw, vh = 0.5 * W / z, 0.5 * H / z; hx0, hy0 = g["hi_o"]; nh = g["nh"] / g["K_hi"]; m = 3.0 / g["K_hi"]
    use_hi = z > HI_SWITCH and c[0] - vw > hx0 + m and c[0] + vw < hx0 + nh - m and c[1] - vh > hy0 + m and c[1] + vh < hy0 + nh - m
    S_ = min(W, H); sh = 0.012 * S_
    if use_hi: sdf_img, K, o = g["hi"], g["K_hi"], (-hx0 * g["K_hi"], -hy0 * g["K_hi"])
    else: sdf_img, K, o = g["sdf_lo"], K_LO, g["M0"]
    d = _warp(sdf_img, K, o, z, c, W, H)
    d2 = _warp(sdf_img, K, o, z, c, W, H, shift=(0.6 * sh, 0.8 * sh))                 # SDF seen from the light (top-left)
    a = np.clip(d + 0.5, 0, 1)[..., None]
    dark = p["shadow"] * np.exp(-np.maximum(d2, 0) / sh); amb = 0.35 * p["shadow"] * np.exp(-np.maximum(d, 0) / (0.45 * sh))
    dark = (1 - (1 - np.clip(dark, 0, 1)) * (1 - np.clip(amb, 0, 1)))[..., None]
    rgb = tuple(round(float(v), 3) for v in S.rgbf(ctx, p["sheet"]))
    sheet = S.paper(H, W, rgb)
    return (sheet * (1 - a) + F * (1 - dark) * a).astype(np.float32)
