import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

_ROWS = ["soft pop", "warm hum", "paper rustle", "tick"]

@register("studio_split", defaults=dict(ui_scale=1.0, title="Studio", tabs=["Effects", "Sound", "Captions"], active=1, rows=None, pick=1,
                                        click_at=1.0, split=0.5, focus=[0.5, 0.42], paper="paper", window="bg",
                                        panel="field", text_color="text", muted="muted", accent="accent",
                                        track_colors=["track1", "track2", "track3"], slide=0.4, font="nunito-bold", radius=22))
def studio_split(ctx, p):
    """Split screen: the top part becomes a light page with a generic editing-app window (the clip itself plays in the
    preview pane, tabs, a list of sound rows with drawn waveforms, a timeline with clips and a moving playhead). A cursor
    glides to row `pick` and clicks it at click_at. The bottom part shows the clip again, cover-cropped on `focus`
    (fractions of the source), so the speaker keeps talking under the app. split: top share of the height."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]; st = ctx.state; F = ctx.frame
    k = ease("out_cubic", ctx.t / max(0.05, p["slide"]))
    sh = int(H * p["split"]); bh = H - sh
    out = np.empty_like(F); out[:sh] = U.rgb(pal, p["paper"])
    out[sh:] = U.cover_crop(F, W, bh, p["focus"][0], p["focus"][1])
    pad = 34 * u; ww, wh = W - 2 * pad, sh - 2 * pad
    key = ("_win", W, H)
    if key not in st: st[key] = _window(p, ww, wh, u, pal)
    win, geo = st[key]; win = win.copy()
    px, py, pw, ph = geo["preview"]
    U.put(win, np.dstack([U.cover_crop(F, int(pw), int(ph), 0.5, 0.35), U.rr(pw, ph, 14 * u)]), px, py)
    rows = geo["rows"]; rx, ry0, rw, rh = geo["list"]
    clicked = ctx.t >= p["click_at"]
    if clicked:
        y = ry0 + rh * p["pick"]
        U.put(win, U.panel(rw, rh - 8 * u, 12 * u, U.rgb(pal, p["accent"]), 0.28, U.rgb(pal, p["accent"]), max(1, int(2 * u))), rx, y + 4 * u)
    tx0, ty0, tw0, th0 = geo["timeline"]
    ph_x = tx0 + tw0 * ((ctx.t / max(0.1, ctx.dur)) * 0.8 + 0.1)
    U.put(win, U.panel(3 * u, th0 + 14 * u, 1, U.rgb(pal, "paper")), ph_x, ty0 - 7 * u)
    # cursor: glides to the picked row, presses (shrinks) on click
    tgt = (rx + rw * 0.18, ry0 + rh * (p["pick"] + 0.55))
    st_ = (rx + rw * 0.7, ry0 + rh * (len(rows) + 0.4))
    m = ease("in_out_cubic", (ctx.t - (p["click_at"] - 0.6)) / 0.55)
    cxp, cyp = lerp(st_[0], tgt[0], m), lerp(st_[1], tgt[1], m)
    press = 0.8 if 0 <= ctx.t - p["click_at"] < 0.15 else 1.0
    _cursor(win, cxp, cyp, 30 * u * press, pal)
    y = pad - (1 - k) * 60 * u
    U.put(out, win, pad, y, k)
    return out

def _window(p, ww, wh, u, pal):
    w = U.panel(ww, wh, p["radius"] * u, U.rgb(pal, p["window"]))
    tc, mc = U.c255(pal, p["text_color"]), U.c255(pal, p["muted"])
    bar = 54 * u
    U.put(w, U.panel(ww, bar, p["radius"] * u, U.rgb(pal, "chrome")), 0, 0)
    U.put(w, U.panel(ww, bar / 2, 0, U.rgb(pal, "chrome")), 0, bar / 2)
    U.put(w, U.text(p["title"], p["font"], 24 * u, U.c255(pal, "ink")), 20 * u, bar / 2, anchor="lm")
    for i in range(3): U.circle(w, ww - 24 * u - i * 22 * u, bar / 2, 6 * u, U.rgb(pal, "muted"))
    ip = 16 * u; tl_h = 86 * u
    top = bar + ip; body_h = wh - top - tl_h - 2 * ip
    pw = min(body_h * 9 / 16 * 1.15, (ww - 3 * ip) * 0.45); ph = body_h
    preview = (ip, top, pw, ph)
    lx = ip * 2 + pw; lw = ww - lx - ip
    U.put(w, U.panel(lw, body_h, 14 * u, U.rgb(pal, p["panel"])), lx, top)
    tx = lx + 18 * u
    for i, t in enumerate(p["tabs"]):
        s = U.text(t, p["font"] if i == p["active"] else "nunito", 20 * u, tc if i == p["active"] else mc)
        U.put(w, s, tx, top + 26 * u, anchor="lm")
        if i == p["active"]: U.put(w, U.panel(s.shape[1], 3 * u, 1, U.rgb(pal, "paper")), tx, top + 44 * u)
        tx += s.shape[1] + 26 * u
    rows = p["rows"] or _ROWS; ry0 = top + 64 * u; rh = min(64 * u, (body_h - 80 * u) / max(1, len(rows)))
    rng = np.random.default_rng(5)
    for i, r in enumerate(rows):
        y = ry0 + rh * i
        U.circle(w, lx + 30 * u, y + rh / 2, 12 * u, U.rgb(pal, "paper"), max(1, int(2 * u)))
        U.put(w, U.text(r, "nunito", 19 * u, tc), lx + 54 * u, y + rh / 2, anchor="lm")
        bx = lx + lw * 0.55
        for j in range(22):
            hh = rng.uniform(0.2, 1.0) * rh * 0.45
            U.put(w, U.panel(3 * u, hh, 1, U.rgb(pal, "paper"), 0.7), bx + j * (lw * 0.4 / 22), y + rh / 2, anchor="lm")
    ty = top + body_h + ip
    U.put(w, U.panel(ww - 2 * ip, tl_h, 12 * u, U.rgb(pal, p["panel"])), ip, ty)
    tw0 = ww - 2 * ip - 60 * u; tx0 = ip + 44 * u; th0 = tl_h - 24 * u
    for j in range(3):
        y = ty + 12 * u + j * (th0 / 3)
        U.put(w, U.panel(tw0, max(1, 1 * u), 0, U.rgb(pal, "paper"), 0.12), tx0, y + th0 / 6)
        xs = rng.uniform(0, 0.8, 2)
        for x in xs:
            U.put(w, U.panel(tw0 * rng.uniform(0.06, 0.14), th0 / 3 - 8 * u, 4 * u, U.rgb(pal, p["track_colors"][j % len(p["track_colors"])])), tx0 + tw0 * x, y + 4 * u)
    return w, dict(preview=preview, rows=rows, list=(lx + 10 * u, ry0, lw - 20 * u, rh), timeline=(tx0, ty + 12 * u, tw0, th0))

def _cursor(c, x, y, s, pal):
    pts = np.array([(0, 0), (0, 1.0), (0.27, 0.76), (0.45, 1.12), (0.58, 1.06), (0.41, 0.71), (0.75, 0.71)], np.float32) * s + (x, y)
    q = np.round(pts * 4).astype(np.int32)
    fill = tuple(float(v) for v in U.rgb(pal, "ink")) + (1.0,)
    rim = tuple(float(v) for v in U.rgb(pal, "paper")) + (1.0,)
    cv2.fillPoly(c, [q], fill, cv2.LINE_AA, shift=2)
    cv2.polylines(c, [q], True, rim, max(1, int(s / 12)), cv2.LINE_AA, shift=2)
