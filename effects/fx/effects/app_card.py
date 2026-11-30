import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

_ROWS = [["README.md", "what this project does"], ["scripts/", "the small helpers"], ["assets/", "fonts and images"],
         ["examples/", "sample runs"], ["LICENSE", "open licence"]]

@register("app_card", defaults=dict(ui_scale=1.0, owner="your-name", name="your-project", button="Save", tagline="A short line that says what this is.",
                                    chips=["video", "editing", "templates"], rows=None, highlight=None, at=0.1, drop=0.45,
                                    zoom_at=1.4, zoom=1.3, zoom_dur=0.6, focus=None, pos=[0.5, 0.17], width=0.86,
                                    card="#0D1117", border="#30363D", text_color="#E6EDF3", muted="#8B949E", link="#58A6FF",
                                    chip="#1F6FEB", marker="#E3D83A", marker_alpha=0.55, avatar="#E25A8B", radius=22, font="nunito-bold"))
def app_card(ctx, p):
    """A dark app-screen card (a generic project page: avatar, owner / name path, a button, a tagline, topic chips and a
    file list) drops in above the subject. At zoom_at the card pushes in toward the highlighted phrase (default the
    project name) while a marker stroke sweeps over it. Generic drawing: no site logo, icons or artwork.
    focus [fx, fy] (fractions of the card) overrides where the push-in aims."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]; st = ctx.state; out = ctx.frame.copy()
    t = ctx.t - p["at"]
    if t < 0: return out
    key = ("_card", W, H)
    if key not in st: st[key] = _draw(p, W, u, pal)
    card, hl = st[key]
    zk = ease("in_out_cubic", (ctx.t - p["zoom_at"]) / max(1e-3, p["zoom_dur"])) if ctx.t >= p["zoom_at"] else 0.0
    if zk > 0 and hl is not None:  # marker sweep over the highlight, after the push-in starts
        c2 = card.copy(); x0, y0, x1, y1 = hl
        mw = (x1 - x0) * clamp(zk * 1.4)
        if mw > 2:
            mk = U.panel(mw, y1 - y0, 4 * u, U.rgb(pal, p["marker"]), p["marker_alpha"])
            U.put(c2, mk, x0, y0)
        card = c2
    k = ease("out_back", t / max(1e-3, p["drop"]))
    a = clamp(t / max(1e-3, p["drop"] * 0.6))
    s = lerp(1.0, p["zoom"], zk)
    ch, cw = card.shape[:2]
    if p["focus"]: fx_, fy_ = p["focus"][0] * cw, p["focus"][1] * ch
    elif hl is not None: fx_, fy_ = (hl[0] + hl[2]) / 2, (hl[1] + hl[3]) / 2
    else: fx_, fy_ = cw / 2, ch / 2
    cx = p["pos"][0] * W; cy = p["pos"][1] * H + ch / 2 - (1 - k) * 160 * u
    # push in: scale about the card centre, then slide so the focus point drifts toward the frame centre-x
    spr = U.scaled(card, s) if s != 1 else card
    ox = (fx_ - cw / 2) * (s - 1) * zk; oy = (fy_ - ch / 2) * (s - 1) * zk * 0.5
    sh = np.zeros((spr.shape[0] + int(80 * u), spr.shape[1] + int(80 * u), 4), np.float32)
    sh[int(40 * u):int(40 * u) + spr.shape[0], int(40 * u):int(40 * u) + spr.shape[1], 3] = spr[..., 3]
    sh[..., 3] = cv2.GaussianBlur(sh[..., 3], (0, 0), max(1, 20 * u)) * 0.45
    U.put(out, sh, cx - ox, cy - oy + 16 * u, a, anchor="cm")
    U.put(out, spr, cx - ox, cy - oy, a, anchor="cm")
    return out

def _draw(p, W, u, pal):
    cw = int(p["width"] * W); pad = int(28 * u); rows = p["rows"] or _ROWS
    rh = int(46 * u); ch = int(pad * 2 + 70 * u + 50 * u + 54 * u + rh * len(rows) + 16 * u)
    c = U.panel(cw, ch, p["radius"] * u, U.rgb(pal, p["card"]), 1.0, U.rgb(pal, p["border"]), max(1, int(1.5 * u)))
    tc, mc, lc = U.c255(pal, p["text_color"]), U.c255(pal, p["muted"]), U.c255(pal, p["link"])
    y = pad
    av = 40 * u; U.circle(c, pad + av / 2, y + av / 2 + 4 * u, av / 2, U.rgb(pal, p["avatar"]))
    U.put(c, U.text(p["owner"][:1].upper(), p["font"], 22 * u, (255, 255, 255)), pad + av / 2, y + av / 2 + 4 * u, anchor="cm")
    o = U.text(p["owner"] + " /", "nunito", 28 * u, lc); n = U.text(p["name"], p["font"], 28 * u, lc)
    ox = pad + av + 14 * u; U.put(c, o, ox, y + av / 2 + 4 * u, anchor="lm")
    nx = ox + o.shape[1] + 6 * u; U.put(c, n, nx, y + av / 2 + 4 * u, anchor="lm")
    hl = None
    if p["highlight"] in (None, p["name"]):
        hl = (int(nx - 4 * u), int(y + av / 2 + 4 * u - n.shape[0] / 2), int(nx + n.shape[1] + 4 * u), int(y + av / 2 + 4 * u + n.shape[0] / 2))
    b = U.text(p["button"], "nunito", 22 * u, tc); bw, bh = b.shape[1] + 30 * u, 44 * u
    U.put(c, U.panel(bw, bh, 8 * u, (0.13, 0.15, 0.18), 1.0, U.rgb(pal, p["border"]), max(1, int(1.2 * u))), cw - pad - bw, y)
    U.put(c, b, cw - pad - bw / 2, y + bh / 2, anchor="cm")
    y += int(70 * u)
    tg = U.text(p["tagline"], "nunito", 24 * u, tc); U.put(c, tg, pad, y)
    if p["highlight"] and p["highlight"] != p["name"] and p["highlight"] in p["tagline"]:
        pre = U.text(p["tagline"].split(p["highlight"])[0], "nunito", 24 * u, tc); hw = U.text(p["highlight"], "nunito", 24 * u, tc)
        hl = (int(pad + pre.shape[1] - 12 * u), int(y), int(pad + pre.shape[1] - 4 * u + hw.shape[1]), int(y + tg.shape[0]))
    y += int(50 * u); x = pad
    for chp in p["chips"]:
        t = U.text(chp, "nunito", 18 * u, (88, 166, 255)); w = t.shape[1] + 20 * u
        U.put(c, U.panel(w, 34 * u, 17 * u, U.rgb(pal, p["chip"]), 0.22), x, y); U.put(c, t, x + w / 2, y + 17 * u, anchor="cm"); x += w + 10 * u
    y += int(54 * u)
    tb = U.panel(cw - 2 * pad, rh * len(rows), 10 * u, (0, 0, 0), 0.0, U.rgb(pal, p["border"]), max(1, int(1.2 * u)))
    U.put(c, tb, pad, y)
    for i, (a, d) in enumerate(rows):
        ry = y + rh * i
        if i: U.put(c, U.panel(cw - 2 * pad, max(1, int(1.2 * u)), 0, U.rgb(pal, p["border"])), pad, ry)
        U.put(c, U.text(a, "nunito", 20 * u, tc), pad + 16 * u, ry + rh / 2, anchor="lm")
        U.put(c, U.text(d, "nunito", 19 * u, mc), pad + (cw - 2 * pad) * 0.42, ry + rh / 2, anchor="lm")
    return c, hl
