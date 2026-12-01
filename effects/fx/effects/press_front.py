import math
import numpy as np, cv2
from PIL import Image, ImageDraw
from ..core import register
from ..anim import ease, lerp
from .. import text as T
from . import _scene as S

# The page is one ink-coverage map on paper. Everything except the halftone photo is drawn once per size and cached.

_FILLER = [
    "Short videos work best when they make one clear point. Start with the point, show it, and stop. Viewers stay for "
    "the first second and leave in the second, so the opening line does most of the work.",
    "Good pictures help too. Light the face, keep the frame steady, and let the subject fill it. A tidy shot reads "
    "better on a small screen than a clever one.",
    "Cut the pauses. Cut the long run-ups. What is left is usually the video.",
]
_FILLER2 = [
    "Captions carry the story for people watching with the sound off. Keep them short, keep them large, and keep "
    "them on the screen long enough to read twice.",
    "Finish with one small ask. A single question or a single link is easier to answer than a list of five.",
    "Then post it, check the numbers a day later, and make the next one a little better.",
]


def _font(kind, size): return T.font(S.pick_font(kind), max(5, int(round(size))))


def _ink_box(font, s):
    """Offset (dx, dy) of the ink box from the drawing origin, plus its width and height."""
    l, t, r, b = font.getbbox(s); return l, t, r - l, b - t


def _fit_size(s, kind, max_w, max_h, start):
    return S.fit_text_size(s, kind, max_w, max_h, start, lo=5)


def _centre(d, s, kind, size, cx, top, fill=255):
    f = _font(kind, size); l, t, w, h = _ink_box(f, s)
    d.text((cx - w / 2 - l, top - t), s, font=f, fill=fill); return h


def _stretched(img, s, kind, size, cx, top, k, fill=255):
    """Draw text with its ink box stretched vertically by k (taller, narrower-looking letters). Returns ink height."""
    f = _font(kind, size); l, t, w, h = _ink_box(f, s); pad = 4
    tmp = Image.new("L", (w + 2 * pad, h + 2 * pad), 0); ImageDraw.Draw(tmp).text((pad - l, pad - t), s, font=f, fill=fill)
    nh = max(1, int(round((h + 2 * pad) * k))); tmp = tmp.resize((w + 2 * pad, nh), Image.BICUBIC)
    x, y = int(round(cx - w / 2 - pad)), int(round(top - pad * k))
    img.paste(Image.fromarray(np.maximum(np.asarray(img.crop((x, y, x + tmp.width, y + tmp.height))), np.asarray(tmp))), (x, y)); return h * k


def _wrap(words, f, width):
    lines, cur, cw = [], [], 0.0; sp = f.getlength(" ")
    for w in words:
        ww = f.getlength(w)
        if cur and cw + sp + ww > width: lines.append(cur); cur, cw = [w], ww
        else: cur.append(w); cw += (sp if len(cur) > 1 else 0) + ww
    if cur: lines.append(cur)
    return lines


def _one(s):
    """Single-line text: line breaks and tabs become spaces (the drawing calls here cannot lay out breaks)."""
    return S.normalize_newlines(s).replace("\n", " ").replace("\t", " ")


def _draw_column(d, col, x0, y0, x1, y1, bs, S_):
    """Small bold subhead, a rule, then justified body text, stopping at y1. Returns nothing; clips by height."""
    cw = x1 - x0; head = _one(col.get("head", "")); body = S.normalize_newlines(col.get("body", ""))
    y = y0
    if head:
        f = _font("serif-bold", bs * 1.25); h = _ink_box(f, head)[3]
        # shrink the head if it is too wide
        sz = bs * 1.25
        while f.getlength(head) > cw and sz > 5: sz *= 0.93; f = _font("serif-bold", sz)
        l, t, w, h = _ink_box(f, head); d.text((x0 - l, y - t), head, font=f, fill=255); y += h + bs * 0.45
        d.line([(x0, y), (x1, y)], fill=255, width=max(1, int(round(S_ * 0.0011)))); y += bs * 0.6
    f = _font("serif", bs); lh = bs * 1.28
    paras = [q for q in body.split("\n") if q.strip()] or [""]
    # repeat the text if the column is much taller than the copy, so the page never has a hole in it
    avail = int((y1 - y) / lh)
    need = sum(len(_wrap(q.split(), f, cw)) for q in paras)
    out = list(paras)
    while need and need < avail * 0.8 and len(out) < 40:
        out += paras; need += sum(len(_wrap(q.split(), f, cw)) for q in paras)
    sp = f.getlength(" ")
    for q in out:
        lines = _wrap(q.split(), f, cw)
        for i, ln in enumerate(lines):
            if y + lh > y1: return
            if i < len(lines) - 1 and len(ln) > 1:
                gap = (cw - sum(f.getlength(w) for w in ln)) / (len(ln) - 1)
                gap = min(gap, sp * 3.0)
            else: gap = sp
            x = x0
            for w in ln:
                d.text((x, y), w, font=f, fill=255); x += f.getlength(w) + gap
            y += lh
        y += lh * 0.45
        if y + lh > y1: return


def _static(W, H, p):
    S_ = min(W, H); img = Image.new("L", (W, H), 0); d = ImageDraw.Draw(img)
    th = max(1, int(round(S_ * 0.0016))); thin = max(1, int(round(S_ * 0.0009)))
    mx = 0.045 * W; my = 0.03 * S_
    cwid = W - 2 * mx; y = my
    # masthead and the two ears
    mast = _one(p["masthead"]).strip()
    if mast:
        ms = _fit_size(mast, "serif-bold", 0.5 * W, 0.085 * H, 400)
        mh = _centre(d, mast, "serif-bold", ms, W / 2, y)
    else: mh = 0.05 * S_                                                    # blank masthead: no title, the row keeps its height
    ear_w, ear_h = 0.165 * W, max(mh * 0.95, 0.04 * S_)
    ey0 = y + mh / 2 - ear_h / 2
    for side, lines in ((0, p["ear_left"]), (1, p["ear_right"])):
        ex0 = mx if side == 0 else W - mx - ear_w
        lines = [_one(s) for s in lines if str(s).strip()][:3]
        if not lines: continue
        d.rectangle([ex0, ey0, ex0 + ear_w, ey0 + ear_h], outline=255, width=thin)
        fs = min(_fit_size(max(lines, key=len), "serif", ear_w * 0.86, ear_h * 0.9 / max(1, len(lines)) * 0.95, 80), 0.018 * S_ * 1.2) if lines else 8
        tot = sum(_ink_box(_font("serif", fs), s)[3] for s in lines) + fs * 0.35 * (len(lines) - 1)
        yy = ey0 + (ear_h - tot) / 2
        for s in lines: yy += _centre(d, s, "serif", fs, ex0 + ear_w / 2, yy) + fs * 0.35
    y += mh + 0.012 * S_
    # dateline row between two rules
    d.line([(mx, y), (W - mx, y)], fill=255, width=thin); y += 0.006 * S_
    items = [_one(s) for s in p["dateline"] if str(s).strip()][:3]
    ds = max(5, min(0.017 * S_, min(_fit_size(s, "sans-bold", cwid / 3.3, 0.03 * S_, 60) for s in items) if items else 8))
    f = _font("sans-bold", ds); dh = 0
    for i, s in enumerate(items):
        l, t, w, h = _ink_box(f, s); dh = max(dh, h)
        x = mx if i == 0 else (W - mx - w if i == len(items) - 1 else W / 2 - w / 2)
        d.text((x - l, y - t), s, font=f, fill=255)
    y += dh + 0.006 * S_
    d.line([(mx, y), (W - mx, y)], fill=255, width=thin); y += 0.014 * S_
    # headline: more lines on tall pages, and stretched taller until the body takes about half the page
    words = str(p["headline"]).upper().split()
    nl = 1 if H / W < 1.25 or len(words) < 2 else 2
    per = max(1, math.ceil(len(words) / nl)); lns = [" ".join(words[i:i + per]) for i in range(0, len(words), per)]
    hs = min((_fit_size(s_, "serif-bold", cwid, 0.5 * H, 500) for s_ in lns), default=5)
    sub = _one(p["subhead"]).strip(); ss = _fit_size(sub, "serif-italic", cwid * 0.85, 0.06 * S_, 200) if sub else 0
    y_top = y; ytry = y
    for kst in (1.0, 1.25, 1.5, 1.8, 2.1, 2.5, 3.0):
        ytry = y_top
        for s_ in lns: ytry += _ink_box(_font("serif-bold", hs), s_)[3] * kst + hs * 0.14
        ytry += 0.004 * S_ + ((_ink_box(_font("serif-italic", ss), sub)[3] + 0.012 * S_) if sub else 0) + 0.018 * S_
        if ytry >= H * (1 - p["body"]) or ytry - y_top >= 0.22 * H: break
    for s_ in lns: y += _stretched(img, s_, "serif-bold", hs, W / 2, y, kst) + hs * 0.14
    y += 0.004 * S_
    if sub: y += _centre(d, sub, "serif-italic", ss, W / 2, y) + 0.012 * S_
    d.line([(mx, y), (W - mx, y)], fill=255, width=th); d.line([(mx, y + 0.006 * S_), (W - mx, y + 0.006 * S_)], fill=255, width=thin)
    y += 0.018 * S_
    # body: narrow text columns either side of the photo
    by0, by1 = y, H - my
    cw_col = 0.215 * W; gut = 0.02 * W
    cols = list(p["columns"] or [])
    while len(cols) < 2: cols.append(dict(head="", body=""))
    bs = max(5.0, min(0.0185 * S_, 0.032 * cw_col))
    xl0, xl1 = mx, mx + cw_col; xr0, xr1 = W - mx - cw_col, W - mx
    _draw_column(d, cols[0], xl0, by0, xl1, by1, bs, S_)
    _draw_column(d, cols[1], xr0, by0, xr1, by1, bs, S_)
    d.line([(xl1 + gut / 2, by0), (xl1 + gut / 2, by1)], fill=255, width=thin); d.line([(xr0 - gut / 2, by0), (xr0 - gut / 2, by1)], fill=255, width=thin)
    # photo frame and caption
    cap = _one(p["caption"]).strip(); px0, px1 = xl1 + gut, xr0 - gut
    cs = max(5.0, min(0.0165 * S_, _fit_size(cap, "serif-italic", (px1 - px0) * 0.95, 0.03 * S_, 100))) if cap else 5.0
    cap_h = (cs * 1.5) if cap else 0
    py0 = by0; py1 = max(py0 + 2.0 * thin, by1 - cap_h)                  # a very short headline can leave the body area tiny
    d.rectangle([px0 - thin * 3, py0 - thin * 3, px1 + thin * 3, py1 + thin * 3], outline=255, width=thin)
    if cap: _centre(d, cap, "serif-italic", cs, W / 2, py1 + cs * 0.5)
    cov = np.asarray(img, np.float32) / 255
    return dict(cov=cov, photo=(int(px0), int(py0), int(px1), int(py1)))


def _photo_fields(w, h, S_):
    """Halftone geometry for a w x h photo rectangle: sample points (cell centres) and distance to them, 45 degree screen."""
    c = max(2.4, S_ / 110.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); r2 = math.sqrt(2)
    u = (xx + yy) / r2 / c; v = (xx - yy) / r2 / c
    ur, vr = np.round(u), np.round(v)
    xc = (ur + vr) * c / r2; yc = (ur - vr) * c / r2
    dist = np.sqrt((u - ur) ** 2 + (v - vr) ** 2)
    return dict(xc=np.clip(xc, 0, w - 1).astype(np.float32), yc=np.clip(yc, 0, h - 1).astype(np.float32), dist=dist.astype(np.float32), c=c)


def _halftone(ctx, p, f, w, h):
    F, m = ctx.frame, ctx.mask; W, H = ctx.W, ctx.H
    hx, hy, hw, hh = S.head(ctx)
    ch = max(8.0, hh * p["photo_zoom"]); cwid = ch * w / h
    cxs, cys = hx, hy + hh * p["photo_shift"]
    sx, sy = w / cwid, h / ch
    M = np.float32([[sx, 0, -(cxs - cwid / 2) * sx], [0, sy, -(cys - ch / 2) * sy]])
    img = cv2.warpAffine(F, M, (w, h), flags=cv2.INTER_AREA if sx < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    lum = img @ np.array([0.299, 0.587, 0.114], np.float32)
    lum = cv2.GaussianBlur(lum, (0, 0), f["c"] * 0.45)
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 98)
    lum = np.clip((lum - lo) / max(1e-3, hi - lo), 0, 1) ** p["photo_gamma"]
    cell = cv2.remap(lum, f["xc"], f["yc"], cv2.INTER_LINEAR)
    r = np.sqrt(np.clip(1 - cell, 0, 1)) * 0.74 * p["dots"]
    return np.clip((r - f["dist"]) * f["c"] + 0.5, 0, 1)


@register("press_front", defaults=dict(masthead="The Morning Page", ear_left=["Morning", "Edition"], ear_right=["Free", "Today"],
                                       dateline=["YOUR TOWN", "TODAY", "ONE PAGE"], headline="BIG NEWS TODAY",
                                       subhead="read all about it.", columns=None, caption="Our reporter, on camera.",
                                       photo_zoom=1.7, photo_shift=0.3, body=0.6, photo_gamma=0.52, dots=1.0,
                                       ink="outline", paper="paper", intro=0.15, fade_out=0.08, seed=0))
def press_front(ctx, p):
    """The frame becomes a newspaper front page and the live video is its halftone photo.
    The page has a big masthead with a small boxed ear on each side, a dateline row, a huge headline with an italic
    subhead under it, and three columns: a narrow text column on each side and the photo in the middle. The photo is the
    moving frame cropped around the head, drawn as black dots on paper (45 degree screen, dot size follows darkness).
    At the start the page drops in, a little larger and turned, and settles flat.
    masthead / headline / subhead / caption: the page text. ear_left / ear_right: up to three short lines each.
    dateline: three small items across the page. columns: [{"head": "...", "body": "..."}, ...] for the left and right
    text columns (default: neutral filler). If the copy is short it repeats, so a column is never left empty.
    body: share of the page height the columns and photo take (the headline grows to fill the rest).
    photo_zoom: crop height as a multiple of the head height. photo_shift: moves the crop down. photo_gamma: lower is
    brighter. dots: dot size multiplier. ink: ink colour (role, hex or RGB). paper: sheet colour.
    intro: fraction of the effect length the drop-in takes (0 = none). fade_out: fraction at the end that fades back
    to the plain frame (0 = none); both are timed so the fade-out ends exactly on the last rendered frame.
    seed: changes the paper grain."""
    F = ctx.frame; H, W = ctx.H, ctx.W; st = ctx.state; u = S.progress(ctx); S_ = min(W, H)
    cols = p["columns"] or [dict(head="The first page", body="\n".join(_FILLER)), dict(head="Also today", body="\n".join(_FILLER2))]
    key = (W, H, p["masthead"], tuple(map(str, p["ear_left"])), tuple(map(str, p["ear_right"])), tuple(map(str, p["dateline"])),
           p["headline"], p["subhead"], p["caption"], repr(cols), p["body"])
    if st.get("_pf_key") != key:
        st.clear(); st["_pf_key"] = key
        q = dict(p); q["columns"] = cols
        st["_pf"] = _static(W, H, q)
        x0, y0, x1, y1 = st["_pf"]["photo"]; st["_pf_f"] = _photo_fields(x1 - x0, y1 - y0, S_)
    g = st["_pf"]; x0, y0, x1, y1 = g["photo"]
    ink = np.array(S.rgbf(ctx, p["ink"]), np.float32)
    paper = np.array(S.paper(H, W, tuple(round(v, 3) for v in S.rgbf(ctx, p["paper"])), S.seed_int(p["seed"])))
    cov = g["cov"].copy()
    if x1 - x0 > 4 and y1 - y0 > 4:
        ph = _halftone(ctx, p, st["_pf_f"], x1 - x0, y1 - y0)
        cov[y0:y1, x0:x1] = np.maximum(cov[y0:y1, x0:x1], ph)
    page = paper * (1 - cov[..., None]) + ink * cov[..., None]
    k = 1.0; ang = 0.0
    if p["intro"] > 0:
        e = ease("out_cubic", u / p["intro"]); k = lerp(1.12, 1.0, e); ang = lerp(2.0, 0.0, e)
    if k > 1.0004 or abs(ang) > 0.004:
        M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, k)
        page = cv2.warpAffine(page.astype(np.float32), M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    a = ease("out_cubic", (1 - u) / p["fade_out"]) if p["fade_out"] > 0 else 1.0
    return (F * (1 - a) + page * a).astype(np.float32) if a < 1 else page.astype(np.float32)
