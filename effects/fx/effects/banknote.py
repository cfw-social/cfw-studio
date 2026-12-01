import math
import numpy as np, cv2
from ..core import register
from ..anim import ease
from ..compose import value_noise
from . import _scene as S

# The whole note is one ink-coverage map (0..1) printed on paper. Static parts are drawn once per size and cached.


def _blit(cov, a, x, y):
    """Union a coverage sprite (h, w) into cov at top-left (x, y), clipped."""
    H, W = cov.shape; h, w = a.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    s = a[y0 - y:y1 - y, x0 - x:x1 - x]
    cov[y0:y1, x0:x1] = 1 - (1 - cov[y0:y1, x0:x1]) * (1 - s)


def _text_cov(text, kind, size, cache=True):
    return S.text_sprite(text, kind, int(size), rgb=(1, 1, 1), cache=cache)[..., 3]


def _ink(a):
    """Crop a coverage sprite to the rows and columns that carry ink (so centring uses the glyphs, not the font box)."""
    rows, cols = np.nonzero(a.max(1) > 0.05)[0], np.nonzero(a.max(0) > 0.05)[0]
    return a if len(rows) == 0 or len(cols) == 0 else a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def _put_text(cov, text, kind, cx, cy, max_w, max_h, start=400, size=None):
    size = size or S.fit_text_size(text, kind, max_w, max_h, start)
    a = _text_cov(text, kind, size); h, w = a.shape
    _blit(cov, a, int(round(cx - w / 2)), int(round(cy - h / 2)))
    return size


def _dbox(cov, x0, y0, x1, y1, S_, th):
    """Double-line box: a heavier outer rectangle and a thin inner one."""
    thin = max(1, int(round(S_ * 0.0011)))
    c8 = np.zeros(cov.shape, np.uint8)
    cv2.rectangle(c8, (int(x0), int(y0)), (int(x1), int(y1)), 255, th, cv2.LINE_AA)
    ins = max(2, int(round(S_ * 0.0055)))
    if x1 - x0 > 4 * ins and y1 - y0 > 4 * ins:
        cv2.rectangle(c8, (int(x0 + ins), int(y0 + ins)), (int(x1 - ins), int(y1 - ins)), 255, thin, cv2.LINE_AA)
    cov[:] = 1 - (1 - cov) * (1 - c8.astype(np.float32) / 255)


def _rosette(cov, cx, cy, r, S_, turns=0):
    """A small guilloche rosette: two looping curves and two rings."""
    c8 = np.zeros(cov.shape, np.uint8); thin = max(1, int(round(S_ * 0.0011)))
    th = np.linspace(0, 2 * math.pi * 9, 1800)
    for k, (rr, d) in enumerate(((0.37, 0.8), (0.22, 0.6))):
        R = 1.0; x = (R - rr) * np.cos(th) + d * rr * np.cos((R - rr) / rr * th + turns)
        y = (R - rr) * np.sin(th) - d * rr * np.sin((R - rr) / rr * th + turns)
        pts = np.stack([cx + x * r * 0.92, cy + y * r * 0.92], 1).astype(np.int32)
        cv2.polylines(c8, [pts], False, 255, thin, cv2.LINE_AA)
    cv2.circle(c8, (int(cx), int(cy)), int(r), 255, thin * 2, cv2.LINE_AA)
    cv2.circle(c8, (int(cx), int(cy)), int(r * 0.12), 255, -1, cv2.LINE_AA)
    cov[:] = 1 - (1 - cov) * (1 - c8.astype(np.float32) / 255)


def _band(c8, W, H, o1, o2, S_):
    """Wavy line band (guilloche feel) between inset o1 and o2 along all four sides."""
    thin = max(1, int(round(S_ * 0.0011)))
    yc = (o1 + o2) / 2; amp = (o2 - o1) / 2 * 0.82
    for fam, (per, nk) in enumerate(((S_ * 0.05, 4), (S_ * 0.083, 3), (S_ * 0.031, 2))):
        for k in range(nk):
            ph = k * 2 * math.pi / nk + fam * 0.9
            xs = np.arange(int(o1), int(W - o1), 1.0)
            ys = yc + amp * np.sin(2 * math.pi * xs / per + ph)
            cv2.polylines(c8, [np.stack([xs, ys], 1).astype(np.int32)], False, 255, thin, cv2.LINE_AA)
            cv2.polylines(c8, [np.stack([xs, H - ys], 1).astype(np.int32)], False, 255, thin, cv2.LINE_AA)
            ys2 = np.arange(int(o1), int(H - o1), 1.0)
            xs2 = yc + amp * np.sin(2 * math.pi * ys2 / per + ph)
            cv2.polylines(c8, [np.stack([xs2, ys2], 1).astype(np.int32)], False, 255, thin, cv2.LINE_AA)
            cv2.polylines(c8, [np.stack([W - xs2, ys2], 1).astype(np.int32)], False, 255, thin, cv2.LINE_AA)


def _layout(W, H, p):
    """All positions of the note, in pixels, from the frame size."""
    S_ = min(W, H)
    o1, o2 = 0.013 * S_, 0.06 * S_                  # border band edges (a wide, dense band)
    xi, yi = o2 + 0.014 * S_, o2 + 0.014 * S_        # content area inset
    hr, g = 0.056 * S_, 0.012 * S_
    cw = min(0.2 * W, 0.4 * S_)
    Ti, Bi = yi, H - yi; Hi = Bi - Ti
    hp, ht = 0.125 * S_, 0.038 * S_
    ring = 0.036 * S_                                            # ring band around the oval, counted in its height
    avail = Hi - (hr + g + g + hp + g * 0.6 + ht + g + hr) - 2 * ring      # height left for the oval itself
    rx_t = 0.235 * W - ring; ry_t = 0.27 * H - ring        # target: ring and oval about 47 % of the width, 54 % of the height
    ry = min(ry_t, avail / 2); rx = min(rx_t, ry / 1.12)
    if ry > 1.55 * rx: ry = 1.55 * rx                      # tall narrow frames: keep the oval an oval
    extra = max(0.0, avail - 2 * ry)
    hp += extra * 0.3; gx = extra * 0.7 / 3
    y = Ti + hr + g + gx + ring
    L = dict(S=S_, o1=o1, o2=o2, xi=xi, yi=yi, hr=hr, cw=cw)
    L["serial"] = (W / 2, Ti + hr / 2, 0.3 * W, hr)
    L["oval"] = (W / 2, y + ry, rx, ry)
    y += 2 * ry + ring + g + gx
    L["plate"] = (xi, y, W - xi, y + hp); y += hp + g * 0.6 + gx
    L["title"] = (W / 2, y + ht / 2, ht); y += ht + g + gx * 0
    L["bottom_y"] = Bi - hr
    return L


def _static(W, H, p):
    """The printed parts that never change: border, boxes, ring, rosettes, plate frame, title, footer, serial, tint."""
    L = _layout(W, H, p); S_ = L["S"]; thick = max(1, int(round(S_ * 0.0024)))
    c8 = np.zeros((H, W), np.uint8)
    # border: two outer rules, wavy band, two inner rules
    for inset, th in ((0.004 * S_, thick + 1), (L["o1"], 1)):
        cv2.rectangle(c8, (int(inset), int(inset)), (int(W - 1 - inset), int(H - 1 - inset)), 255, th, cv2.LINE_AA)
    _band(c8, W, H, L["o1"], L["o2"], S_)
    for inset, th in ((L["o2"], max(1, thick)), (L["o2"] + 0.0075 * S_, 1)):
        cv2.rectangle(c8, (int(inset), int(inset)), (int(W - 1 - inset), int(H - 1 - inset)), 255, th, cv2.LINE_AA)
    cov = c8.astype(np.float32) / 255
    xi, yi, hr, cw = L["xi"], L["yi"], L["hr"], L["cw"]
    # corner boxes (frames only; the running number is drawn per frame)
    boxes = [(xi, yi, xi + cw, yi + hr), (W - xi - cw, yi, W - xi, yi + hr),
             (xi, H - yi - hr, xi + cw, H - yi), (W - xi - cw, H - yi - hr, W - xi, H - yi)]
    for b in boxes: _dbox(cov, *b, S_, thick)
    scx, scy, sw, sh = L["serial"]
    sx0, sx1 = scx - sw / 2, scx + sw / 2
    _dbox(cov, sx0, scy - sh / 2, sx1, scy + sh / 2, S_, thick)
    _put_text(cov, p["serial"], "serif-bold", scx, scy, sw * 0.86, sh * 0.5, 120)
    # footer (centre of the bottom row)
    fw = W - 2 * (xi + cw) - 0.04 * W
    fx0, fx1 = W / 2 - fw / 2, W / 2 + fw / 2
    fy0, fy1 = H - yi - hr, H - yi
    _dbox(cov, fx0, fy0, fx1, fy1, S_, max(1, thick - 1))
    _put_text(cov, p["footer"], "serif", W / 2, (fy0 + fy1) / 2, fw * 0.9, hr * 0.62, 90)
    # oval ring: concentric rules and a band of fine radial ticks
    cx, cy, rx, ry = L["oval"]; c8 = np.zeros((H, W), np.uint8); thin = max(1, int(round(S_ * 0.0011)))
    def ell(k, th): cv2.ellipse(c8, (int(cx), int(cy)), (int(rx + k), int(ry + k * ry / rx)), 0, 0, 360, 255, th, cv2.LINE_AA)
    ring0, ring1 = 0.01 * S_, 0.032 * S_
    ell(0, thick); ell(ring0, thin); ell(ring1, thick); ell(ring1 + 0.007 * S_, thin)
    for a in np.linspace(0, 2 * math.pi, 220, endpoint=False):
        ca, sa = math.cos(a), math.sin(a); k0, k1 = ring0 + 0.002 * S_, ring1 - 0.002 * S_
        p0 = (cx + ca * (rx + k0), cy + sa * (ry + k0 * ry / rx)); p1 = (cx + ca * (rx + k1), cy + sa * (ry + k1 * ry / rx))
        cv2.line(c8, (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), 255, 1, cv2.LINE_AA)
    cov = 1 - (1 - cov) * (1 - c8.astype(np.float32) / 255)
    # rosettes either side of the oval
    ringo = ring1 + 0.01 * S_
    for side, turns in ((-1, 0.0), (1, 1.3)):
        edge_in = (xi + 0.01 * S_) if side < 0 else (W - xi - 0.01 * S_)
        mid = (edge_in + cx + side * (rx + ringo)) / 2; gap = abs(cx + side * (rx + ringo) - edge_in)
        r = min(gap * 0.42, 0.09 * S_, ry * 0.3)
        if r > 0.012 * S_: _rosette(cov, mid, cy + ry * 0.45, r, S_, turns)
    # plate frame and title
    px0, py0, px1, py1 = L["plate"]
    _dbox(cov, px0, py0, px1, py1, S_, thick)
    tcx, tcy, tht = L["title"]
    _put_text(cov, p["title"], "serif", tcx, tcy, W * 0.62, tht * 0.95, 160)
    # faint line tint over the paper, left clear inside the boxes, plate and oval
    tint = np.zeros((H, W), np.float32); step = max(2, int(round(S_ * 0.0075)))
    tint[::step] = 0.09
    tint = cv2.GaussianBlur(tint, (0, 0), 0.5) * (0.75 + 0.5 * value_noise(H, W, S_ * 0.12, 4, 2))
    clear = np.zeros((H, W), np.uint8)
    for b in boxes + [(fx0, fy0, fx1, fy1), (sx0, scy - sh / 2, sx1, scy + sh / 2), (px0, py0, px1, py1)]:
        cv2.rectangle(clear, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), 255, -1)
    cv2.ellipse(clear, (int(cx), int(cy)), (int(rx + ring1 + 0.01 * S_), int(ry + (ring1 + .01 * S_) * ry / rx)), 0, 0, 360, 255, -1)
    inner = np.zeros((H, W), np.uint8); cv2.rectangle(inner, (int(L["o2"]), int(L["o2"])), (int(W - L["o2"]), int(H - L["o2"])), 255, -1)
    tint *= ((inner > 0) & (clear == 0)).astype(np.float32)
    cov = 1 - (1 - cov) * (1 - tint)
    # the oval window itself
    m = np.zeros((H, W), np.uint8)
    cv2.ellipse(m, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, 255, -1, cv2.LINE_AA)
    cov = cov * (1 - m.astype(np.float32) / 255)          # nothing printed inside the window except the portrait
    return dict(cov=cov.astype(np.float32), L=L, boxes=boxes, oval_mask=m.astype(np.float32) / 255)


def _portrait_fields(g, p):
    cx, cy, rx, ry = g["L"]["oval"]; S_ = g["L"]["S"]
    x0, y0 = int(cx - rx) - 1, int(cy - ry) - 1; w, h = int(2 * rx) + 3, int(2 * ry) + 3
    gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
    a1 = math.radians(p["engrave_angle"]); a2 = a1 + math.radians(62)
    n = int(p["engrave_lines"]); pp = max(1.6, 2 * ry / n) if n > 0 else 1.6
    d1 = gx * math.cos(a1) + gy * math.sin(a1); d1 += pp * 0.1 * np.sin(2 * math.pi * (gy * math.cos(a1) - gx * math.sin(a1)) / (13 * pp))
    d2 = gx * math.cos(a2) + gy * math.sin(a2)
    return dict(x0=x0, y0=y0, w=w, h=h, pp=pp, d1=d1.astype(np.float32), d2=d2.astype(np.float32),
                mask=g["oval_mask"][y0:y0 + h, x0:x0 + w] if y0 >= 0 and x0 >= 0 else None)


def _portrait(ctx, p, f):
    """Engraved portrait coverage for the oval window (region array)."""
    F, m = ctx.frame, ctx.mask; W, H = ctx.W, ctx.H
    hx, hy, hw, hh = S.head(ctx)
    ch = max(8.0, hh * p["zoom"]); cwid = ch * f["w"] / f["h"]
    cxs, cys = hx, hy + hh * p["shift"]
    sx = f["w"] / cwid; sy = f["h"] / ch
    M = np.float32([[sx, 0, -(cxs - cwid / 2) * sx], [0, sy, -(cys - ch / 2) * sy]])
    img = cv2.warpAffine(F, M, (f["w"], f["h"]), flags=cv2.INTER_AREA if sx < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    mk = cv2.warpAffine(m, M, (f["w"], f["h"]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    lum = img @ np.array([0.299, 0.587, 0.114], np.float32)
    lum = cv2.GaussianBlur(lum, (0, 0), max(0.6, f["pp"] * 0.25))
    ov = f["mask"] > 0.5
    sel = lum[ov] if ov.sum() > 50 else lum.ravel()
    lo, hi = np.percentile(sel, 3), np.percentile(sel, 97)
    lum = np.clip((lum - lo) / max(1e-3, hi - lo), 0, 1) ** 1.15       # darker overall: heavier engraving in the shadows
    dark = 1 - lum
    sm = cv2.GaussianBlur(mk, (0, 0), max(1.0, f["pp"]))[..., None][..., 0]
    dark = dark * sm + (0.56 + 0.35 * (dark - 0.5)) * (1 - sm)         # quieter, even tone behind the subject
    dark = np.clip((dark - 0.5) * p["contrast"] + 0.5, 0, 1)
    pp = f["pp"]
    v = (f["d1"] / pp) % 1.0; dist = np.abs(v - 0.5) * 2
    c1 = np.clip((np.clip(dark * 1.3, 0, 1) - dist) / (2.2 / pp) + 0.5, 0, 1)
    v2 = (f["d2"] / (pp * 1.15)) % 1.0; dist2 = np.abs(v2 - 0.5) * 2
    th2 = np.clip((dark - 0.5) * 2.4, 0, 1)
    c2 = np.clip((th2 - dist2) / (2.2 / pp) + 0.5, 0, 1) * (th2 > 0)
    cov = 1 - (1 - c1) * (1 - 0.9 * c2)
    return cov * f["mask"]


@register("banknote", defaults=dict(serial="A 00000000 Z", count_to=100000, count_suffix=".", title="ONE BIG NUMBER",
                                    footer="THIS NOTE IS NOT MONEY", count_end=0.72, ink="outline", paper="paper",
                                    engrave_lines=84, engrave_angle=14.0, contrast=1.5, zoom=1.75, shift=0.3,
                                    fade_in=0.06, fade_out=0.06, seed=0))
def banknote(ctx, p):
    """The whole frame becomes an engraved banknote, and the live video is the portrait in its oval window.
    The note has a wavy-line border, four corner boxes and a small serial box, a ringed oval portrait window, two
    rosettes, a wide plate with a big number that counts up, a title line and a small footer box. The portrait is the
    moving frame cropped around the head and shoulders, redrawn as an engraving: parallel lines that get thicker where
    the picture is darker, with a second crossing set in the darkest places.
    serial: text in the small box at the top. count_to: the number the plate counts up to (thousands separators are
    added). count_suffix: text after the number. count_end: fraction of the effect length when the count ends.
    title: line under the plate. footer: text in the small bottom box.
    ink: the one printing colour (role, hex or RGB). paper: sheet colour.
    engrave_lines: engraving lines across the oval height. engrave_angle: line direction in degrees.
    contrast: portrait contrast. zoom: crop height as a multiple of the head height. shift: moves the crop down (shoulders).
    fade_in / fade_out: fraction of the effect length for the cut to the note and back (0 = no fade); the fade-out
    ends exactly on the last rendered frame. seed: changes the paper grain."""
    F = ctx.frame; H, W = ctx.H, ctx.W; st = ctx.state; u = S.progress(ctx)
    key = ("_bn", W, H, p["serial"], p["title"], p["footer"], p["zoom"], p["engrave_lines"], p["engrave_angle"])
    if st.get("_bn_key") != key:
        st.clear(); st["_bn_key"] = key
        st["_bn"] = _static(W, H, p); g = st["_bn"]
        st["_bn_f"] = _portrait_fields(g, p)
    g = st["_bn"]; f = st["_bn_f"]; L = g["L"]; S_ = L["S"]
    ink = np.array(S.rgbf(ctx, p["ink"]), np.float32)
    paper = np.array(S.paper(H, W, tuple(round(v, 3) for v in S.rgbf(ctx, p["paper"])), S.seed_int(p["seed"])))
    cov = g["cov"].copy()
    # portrait
    if f["mask"] is not None and int(p["engrave_lines"]) > 0:       # engrave_lines = 0 draws no portrait lines
        pc = _portrait(ctx, p, f)
        y0, x0 = f["y0"], f["x0"]; h, w = pc.shape
        y1, x1 = min(H, y0 + h), min(W, x0 + w)
        cov[y0:y1, x0:x1] = 1 - (1 - cov[y0:y1, x0:x1]) * (1 - pc[:y1 - y0, :x1 - x0])
    # running number in the plate and the four corner boxes
    val = p["count_to"] * ease("out_cubic", u / max(1e-6, p["count_end"]))
    num = f"{int(round(val)):,}" + str(p["count_suffix"])
    full = f"{int(p['count_to']):,}" + str(p["count_suffix"])
    px0, py0, px1, py1 = L["plate"]
    size = st.get("_bn_psize")
    if size is None or st.get("_bn_pfull") != full:
        st["_bn_psize"] = size = S.fit_text_size(full, "serif-bold", (px1 - px0) * 0.9, (py1 - py0) * 0.86, 600); st["_bn_pfull"] = full
        ih = _ink(_text_cov(full, "serif-bold", size)).shape[0]                      # fit the ink height, not the font box
        if ih > (py1 - py0) * 0.72: st["_bn_psize"] = size = max(6, int(size * (py1 - py0) * 0.72 / ih))
    a = _ink(_text_cov(num, "serif-bold", size, cache=False)); h, w = a.shape
    _blit(cov, a, int(round((px0 + px1) / 2 - w / 2)), int(round((py0 + py1) / 2 - h / 2)))
    csize = st.get("_bn_csize")
    if csize is None or st.get("_bn_cfull") != full:
        b = g["boxes"][0]; st["_bn_csize"] = csize = S.fit_text_size(full, "serif-bold", (b[2] - b[0]) * 0.8, (b[3] - b[1]) * 0.55, 200); st["_bn_cfull"] = full
    a = _ink(_text_cov(num, "serif-bold", csize, cache=False)); h, w = a.shape
    for b in g["boxes"]: _blit(cov, a, int(round((b[0] + b[2]) / 2 - w / 2)), int(round((b[1] + b[3]) / 2 - h / 2)))
    note = paper * (1 - cov[..., None]) + ink * cov[..., None]
    fi = ease("out_cubic", u / p["fade_in"]) if p["fade_in"] > 0 else 1.0
    fo = ease("out_cubic", (1 - u) / p["fade_out"]) if p["fade_out"] > 0 else 1.0
    a = min(fi, fo)
    return (F * (1 - a) + note * a).astype(np.float32) if a < 1 else note.astype(np.float32)
