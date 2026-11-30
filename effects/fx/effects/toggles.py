import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from . import _ui as U

_ROWS = [{"label": "Warm light", "color": "accent", "icon": "sun"},
         {"label": "Captions", "color": "secondary", "icon": "Aa"},
         {"label": "Vertical cut", "color": "hot", "icon": "bar"}]

@register("toggles", defaults=dict(rows=None, flips=None, first=0.6, pos=[0.14, 0.60], width=0.72, row_h=0.104, radius=36,
                                   card="paper", card_alpha=0.95, text_color="ink", on_color="ok", off_color="line",
                                   divider="line", font="nunito-bold", slide=0.45, reframe=None))
def toggles(ctx, p):
    """A phone-style settings card slides up (under the chin on a talking-head clip) and its switches flip on one by one:
    the knob springs across and the track turns green. rows: [{"label", "color" (icon tile), "icon": sun|bar|dot or
    up to 3 characters}]. flips: seconds per row; default spreads them from `first` to 0.6 s before the end.
    Generic drawing, not any phone maker's artwork."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx); st = ctx.state
    out = ctx.frame
    if p["reframe"]:
        rf = p["reframe"]; out, _ = U.reframe(out, rf.get("scale", 1.0), rf.get("x", 0.0), rf.get("y", 0.0))
    out = out.copy()
    rows = p["rows"] or _ROWS; n = len(rows)
    flips = p["flips"] or [p["first"] + i * (max(0.1, ctx.dur - 1.2) / max(1, n)) for i in range(n)]
    k = ease("out_cubic", ctx.t / max(0.05, p["slide"]))
    cw = p["width"] * W; rh = p["row_h"] * W; ch = rh * n
    x = p["pos"][0] * W; y = p["pos"][1] * H + (1 - k) * 200 * u
    key = ("_card", W, H)
    if key not in st: st[key] = _card(p, rows, int(cw), rh, u, pal)
    card = st[key].copy()
    tw, th = 112 * u, 66 * u; kn = 58 * u
    on_c, off_c = U.rgb(pal, p["on_color"]), U.rgb(pal, p["off_color"])
    for i in range(n):
        s = ease("out_back", (ctx.t - flips[i]) / 0.35) if ctx.t >= flips[i] else 0.0
        tx, ty = cw - 34 * u - tw, rh * i + (rh - th) / 2
        U.put(card, U.panel(tw, th, th / 2, on_c if s > 0.5 else off_c), tx, ty)
        kx = tx + 4 * u + (tw - kn - 8 * u) * clamp(s, 0, 1.08)
        sh = U.panel(kn, kn, kn / 2, U.rgb(pal, "ink"), 0.25); sh[..., 3] = cv2.GaussianBlur(sh[..., 3], (0, 0), max(1, 3 * u))
        U.put(card, sh, kx, ty + 4 * u + 3 * u)
        U.put(card, U.panel(kn, kn, kn / 2, U.rgb(pal, "paper")), kx, ty + 4 * u)
    shadow = np.zeros((int(ch + 120 * u), int(cw + 120 * u), 4), np.float32)
    shadow[int(60 * u):int(60 * u) + card.shape[0], int(60 * u):int(60 * u) + card.shape[1], 3] = card[..., 3] > 0
    shadow[..., 3] = cv2.GaussianBlur(shadow[..., 3], (0, 0), max(1, 24 * u)) * 0.35
    U.put(out, shadow, x - 60 * u, y - 60 * u + 20 * u, k)
    U.put(out, card, x, y, k)
    return out

def _card(p, rows, cw, rh, u, pal):
    n = len(rows); ch = int(rh * n)
    c = U.panel(cw, ch, p["radius"] * u, U.rgb(pal, p["card"]), p["card_alpha"])
    tc = U.c255(pal, p["text_color"]); dv = U.rgb(pal, p["divider"])
    for i, r in enumerate(rows):
        y0 = rh * i
        if i: U.put(c, U.panel(cw, max(1, int(1.2 * u)), 0, dv), 0, y0)
        ts = 58 * u; tx, ty = 34 * u, y0 + (rh - ts) / 2
        tile = U.panel(ts, ts, 14 * u, U.rgb(pal, r.get("color", "secondary")))
        ic = r.get("icon", "dot"); m = ts / 2; mark = U.rgb(pal, "paper")
        if ic == "sun":
            U.circle(tile, m, m, ts * 0.17, mark)
            for a in range(8):
                ang = a * np.pi / 4; p0 = (m + np.cos(ang) * ts * 0.27, m + np.sin(ang) * ts * 0.27); p1 = (m + np.cos(ang) * ts * 0.38, m + np.sin(ang) * ts * 0.38)
                cv2.line(tile, (int(p0[0] * 4), int(p0[1] * 4)), (int(p1[0] * 4), int(p1[1] * 4)), (float(mark[0]), float(mark[1]), float(mark[2]), 1.0), max(1, int(4 * u)), cv2.LINE_AA, shift=2)
        elif ic == "bar":
            U.put(tile, U.panel(ts * 0.3, ts * 0.56, 4 * u, mark), m, m, anchor="cm")
        elif ic == "dot":
            U.circle(tile, m, m, ts * 0.2, mark)
        else:
            U.put(tile, U.text(str(ic)[:3], p["font"], 28 * u, U.c255(pal, "paper")), m, m, anchor="cm")
        U.put(c, tile, tx, ty)
        U.put(c, U.text(r.get("label", ""), p["font"], 40 * u, tc), tx + ts + 26 * u, y0 + rh / 2, anchor="lm")
    return c
