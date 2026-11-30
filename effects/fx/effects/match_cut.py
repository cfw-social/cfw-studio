import textwrap
import numpy as np
from ..core import register
from ..anim import clamp
from .. import text as T
from . import _ui as U

# Generic, made-up editorial pages (no real publication). Each page is drawn procedurally; photo slots show the clip.
_PAGES = [
    {"bg": "#F4EFE6", "fg": "#111111", "accent": "#B91C1C", "font": "fraunces", "masthead": "The Morning Draft",
     "rule": "IDEAS · VIDEO · TOOLS · NOTES", "kicker": "VIDEO", "headline": "One clip, many looks", "right": "by command",
     "body": "A short talking take gets a new look from one typed line.", "photos": "right"},
    {"bg": "#0B0F14", "fg": "#C9F7C5", "accent": "#8BA3B8", "font": "mono",
     "lines": ["$ render clip.mp4", "> look: match-cut", "> lock word: on", "done"], "left": "keep", "right": "locked",
     "body": "// every page changes. the word does not.", "photos": "none", "side_color": "#FFFFFF"},
    {"bg": "#E11D2E", "fg": "#FFFFFF", "accent": "#FFFFFF", "font": "antonio", "masthead": "FIELD NOTES",
     "kicker": "ISSUE 01 · SMALL TOOLS", "headline": "SAME TAKE.", "right": "MODE", "photos": "grid4"},
    {"bg": "#FFFFFF", "fg": "#111111", "accent": "#666666", "font": "fraunces", "masthead": "Margins",
     "kicker": "Short essays on making small things", "headline": "On one take and the", "right": "of tiny tools",
     "photos": "wide", "photo_bw": True},
    {"bg": "#1E1B4B", "fg": "#FFFFFF", "accent": "#C4B5FD", "font": "nunito", "masthead": "Signal", "logo": "#A78BFA",
     "kicker": "AI · VIDEO", "headline": "Edits you can type, not drag.", "left": "Built for",
     "body": "One upload. One command. A fresh look each time.", "photos": "none"},
    {"bg": "#0EA5E9", "fg": "#FFFFFF", "accent": "#0B1B2B", "font": "antonio", "masthead": "THE WEEKLY LOOP",
     "headline": "EDIT LESS.", "right": "MORE.", "photos": "two", "side_color": "#0B1B2B", "headline_color": "#0B1B2B"},
]

@register("match_cut", defaults=dict(word="FOCUS", pages=None, cut=0.38, burst=None, box=[0.5, 0.44], box_w=0.34, box_h=0.11,
                                     box_color="#FFE14D", word_color="#111111", word_font="antonio", box_shadow=True,
                                     photo_focus=[0.5, 0.25], hold_clip=True))
def match_cut(ctx, p):
    """Fast hard cuts between full-frame editorial page layouts while one boxed word stays locked in exactly the same
    screen position (a match cut on the word). Each page's own text sits left / right of the box so the word reads
    as part of every page. After `burst` seconds (default: effect length - 1 s) the clip returns with the word still
    held. Photo slots on the pages show the current clip. pages: list of page dicts (see _PAGES in the source for keys:
    bg, fg, accent, font, masthead, rule, kicker, headline, left, right, body, lines, photos none|right|wide|grid4|two,
    photo_bw, logo, side_color, headline_color). Not a tracking effect: nothing follows the subject."""
    F = ctx.frame; H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx); st = ctx.state
    pages = p["pages"] or _PAGES
    burst = p["burst"] if p["burst"] is not None else max(0.0, ctx.dur - 1.0)
    bw, bh = p["box_w"] * W, p["box_h"] * W
    bx, by = p["box"][0] * W - bw / 2, p["box"][1] * H - bh / 2
    if ctx.t < burst:
        idx = int(ctx.t / max(0.05, p["cut"])) % len(pages)
        key = ("_page", idx, W, H)
        if key not in st: st[key] = _page(pages[idx], W, H, u, bx, by, bw, bh, pal)
        canvas, photos = st[key]
        out = canvas[..., :3].copy()
        for (x, y, w, h, bwf) in photos:
            im = U.cover_crop(ctx.src, int(w), int(h), *p["photo_focus"])
            if bwf:
                g = im @ np.array([0.299, 0.587, 0.114], np.float32); im = np.clip((np.repeat(g[..., None], 3, 2) - 0.5) * 1.1 + 0.5, 0, 1)
            out[int(y):int(y) + im.shape[0], int(x):int(x) + im.shape[1]] = im
    else:
        if not p["hold_clip"]: return F
        out = F.copy()
    key = ("_box", W, H)
    if key not in st:
        b = U.panel(bw, bh, 0, U.rgb(pal, p["box_color"]))
        size = T.fit_size(p["word"], p["word_font"], bw * 0.86, bh * 0.8, start=int(bh))
        U.put(b, U.text(p["word"], p["word_font"], size, U.c255(pal, p["word_color"])), bw / 2, bh / 2, anchor="cm")
        st[key] = b
    if p["box_shadow"]:
        U.put(out, U.panel(bw, bh, 0, (0, 0, 0), 0.25), bx, by + 6 * u)
    U.put(out, st[key], bx, by)
    return out

def _page(pg, W, H, u, bx, by, bw, bh, pal):
    c = np.zeros((H, W, 4), np.float32); c[..., :3] = U.rgb(pal, pg.get("bg", "#FFFFFF")); c[..., 3] = 1
    fg = U.c255(pal, pg.get("fg", "#111111")); ac = U.c255(pal, pg.get("accent", pg.get("fg", "#111111")))
    hc = U.c255(pal, pg.get("headline_color", pg.get("fg", "#111111")))
    sc = U.c255(pal, pg.get("side_color", pg.get("fg", "#111111")))
    font = pg.get("font", "fraunces"); m = 60 * u; y = 0.035 * H
    top_limit = by - 30 * u
    if pg.get("masthead"):
        x = m
        if pg.get("logo"):
            U.put(c, U.panel(44 * u, 44 * u, 10 * u, U.rgb(pal, pg["logo"])), m, y + 8 * u); x = m + 60 * u
        s = T.fit_size(pg["masthead"], font, W - x - m, 0.07 * H, start=int(110 * u))
        spr = U.text(pg["masthead"], font, s, fg, align="center")
        U.put(c, spr, W / 2 if not pg.get("logo") else x, y, anchor="ct" if not pg.get("logo") else "lt"); y += spr.shape[0] + 14 * u
    if pg.get("rule"):
        U.put(c, U.panel(W - 2 * m, max(2, 2 * u), 0, np.array(fg) / 255), m, y)
        spr = U.text(pg["rule"], "nunito", 24 * u, fg); U.put(c, spr, W / 2, y + 10 * u, anchor="ct"); y += spr.shape[0] + 26 * u
    if pg.get("kicker"):
        spr = U.text(pg["kicker"], "nunito", 24 * u, ac); U.put(c, spr, m, y + 10 * u); y += spr.shape[0] + 26 * u
    if pg.get("lines"):
        for ln in pg["lines"]:
            spr = U.text(ln, "mono", 30 * u, fg); U.put(c, spr, m - 10 * u, y); y += spr.shape[0] + 10 * u
    if pg.get("headline") and y < top_limit:
        avail = top_limit - y
        best = None
        for wrap in (40, 26, 18, 12):
            txt = "\n".join(textwrap.wrap(pg["headline"], wrap))
            s = T.fit_size(txt, font, W - 2 * m, avail, start=int(150 * u))
            if best is None or s > best[1]: best = (txt, s)
        spr = np.array(T.render(best[0], font, best[1], hc, 0, align="left", spacing=0.02, pad=4))
        U.put(c, spr, m, y)
    side_w = bx - 18 * u - m
    for key, anchor, x in (("left", "rm", bx - 18 * u), ("right", "lm", bx + bw + 18 * u)):
        if pg.get(key):
            s = T.fit_size(pg[key], font, side_w, bh * 1.0, start=int(bh * 0.95))
            U.put(c, U.text(pg[key], font, s, sc), x, by + bh / 2, anchor=anchor)
    yb = by + bh + 50 * u
    photos = []; ph_top = max(yb, 0.60 * H); ph_h = min(0.30 * H, H - ph_top - 40 * u); bwf = bool(pg.get("photo_bw"))
    kind = pg.get("photos", "none")
    if pg.get("body"):
        bw_txt = (W / 2 - m - 20 * u) if kind == "right" else (W - 2 * m)
        wrap = max(10, int(bw_txt / (17 * u)))
        spr = U.text("\n".join(textwrap.wrap(pg["body"], wrap)), "nunito" if font != "mono" else "mono", 32 * u, fg if font != "mono" else ac)
        U.put(c, spr, m, ph_top if kind == "right" else yb)
        if kind != "right": ph_top = max(ph_top, yb + spr.shape[0] + 30 * u); ph_h = min(0.30 * H, H - ph_top - 40 * u)
    if ph_h > 60 * u:
        if kind == "right": photos.append((W / 2, ph_top, W / 2 - m, ph_h, bwf))
        elif kind == "wide": photos.append((m, ph_top, W - 2 * m, ph_h, bwf))
        elif kind == "two":
            w2 = (W - 2 * m - 40 * u) / 2
            photos += [(m, ph_top, w2, ph_h, bwf), (m + w2 + 40 * u, ph_top, w2, ph_h, bwf)]
        elif kind == "grid4":
            w4 = (W - 2 * m - 60 * u) / 4
            photos += [(m + j * (w4 + 20 * u), ph_top, w4, ph_h, bwf) for j in range(4)]
    photos = [(int(x), int(y), int(w), int(h), b) for (x, y, w, h, b) in photos]
    return c, photos
