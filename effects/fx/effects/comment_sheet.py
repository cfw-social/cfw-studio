import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

@register("comment_sheet", defaults=dict(ui_scale=1.0, title="Comments", placeholder="Start the conversation.", comments=None,
                                         user="you", comment="Great work, thank you!", type_at=0.6, type_dur=1.0, post_at=None,
                                         reactions=["heart", "clap", "fire", "star", "smile", "check"], pos=[0.5, 0.06], width=0.74,
                                         sheet="panel", sheet_alpha=0.97, text_color="text", muted="muted",
                                         field="field", post="accent", avatar="secondary", radius=30, font="nunito-bold", slide=0.4))
def comment_sheet(ctx, p):
    """A dark social-style comments sheet slides down over the top of the frame: grab handle, title, either a placeholder
    line or a short list of comments, a row of drawn reaction icons, and a comment field where `comment` types out with a
    caret. "Post" lights up while typing; at post_at (default 0.4 s after typing ends) the comment jumps into the list.
    comments: [{"user": "...", "text": "..."}]. Reaction icons are simple drawn shapes, not any app's emoji artwork."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]; out = ctx.frame.copy()
    k = ease("out_cubic", ctx.t / max(0.05, p["slide"]))
    tc, mc = U.c255(pal, p["text_color"]), U.c255(pal, p["muted"])
    sw = p["width"] * W; pad = 28 * u
    post_at = p["post_at"] if p["post_at"] is not None else p["type_at"] + p["type_dur"] + 0.4
    posted = ctx.t >= post_at
    rows = list(p["comments"] or [])
    if posted: rows = rows + [{"user": p["user"], "text": p["comment"], "new": True}]
    rh = 74 * u; body_h = max(110 * u, rh * len(rows) + 20 * u)
    sh = 40 * u + 46 * u + body_h + 74 * u + 80 * u
    sp = U.panel(sw, sh, p["radius"] * u, U.rgb(pal, p["sheet"]), p["sheet_alpha"])
    U.put(sp, U.panel(70 * u, 9 * u, 4.5 * u, U.rgb(pal, "muted")), sw / 2, 16 * u, anchor="ct")
    U.put(sp, U.text(p["title"], p["font"], 28 * u, tc), sw / 2, 52 * u, anchor="cm")
    y = 86 * u
    if not rows:
        U.put(sp, U.text(p["placeholder"], "nunito", 22 * u, mc), sw / 2, y + body_h / 2, anchor="cm")
    for i, r in enumerate(rows):
        ry = y + 10 * u + rh * i
        pop = ease("out_back", (ctx.t - post_at) / 0.35) if r.get("new") else 1.0
        av = 46 * u; U.circle(sp, pad + av / 2, ry + av / 2 + 6 * u, av / 2 * clamp(pop, 0, 1.1), U.rgb(pal, p["avatar"]))
        U.put(sp, U.text(r.get("user", ""), p["font"], 20 * u, mc), pad + av + 16 * u, ry + 4 * u, clamp(pop))
        U.put(sp, U.text(r.get("text", ""), "nunito", 24 * u, tc), pad + av + 16 * u, ry + 30 * u, clamp(pop))
    y += body_h
    icons = p["reactions"]; n = len(icons); step = (sw - 2 * pad) / max(1, n)
    for i, ic in enumerate(icons):
        _icon(sp, ic, pad + step * (i + 0.5), y + 36 * u, 22 * u, u, pal)
    y += 74 * u
    fh = 58 * u; av = 40 * u
    U.circle(sp, pad + av / 2, y + fh / 2, av / 2, U.rgb(pal, p["avatar"]))
    U.put(sp, U.text(p["user"][:1].upper(), p["font"], 20 * u, U.c255(pal, "paper")), pad + av / 2, y + fh / 2, anchor="cm")
    fx0 = pad + av + 14 * u; fw = sw - fx0 - pad
    U.put(sp, U.panel(fw, fh, fh / 2, U.rgb(pal, p["field"])), fx0, y)
    if not posted:
        nch = int(len(p["comment"]) * clamp((ctx.t - p["type_at"]) / max(1e-3, p["type_dur"])))
        typed = p["comment"][:nch]
        if typed:
            tx = U.text(typed, p["font"], 22 * u, tc); U.put(sp, tx, fx0 + 22 * u, y + fh / 2, anchor="lm"); cx = fx0 + 22 * u + tx.shape[1]
        else:
            U.put(sp, U.text("Add a comment...", "nunito", 22 * u, mc), fx0 + 22 * u, y + fh / 2, anchor="lm"); cx = fx0 + 20 * u
        if ctx.t >= p["type_at"] - 0.3 and int(ctx.t * 2.5) % 2 == 0:
            U.put(sp, U.panel(3 * u, 30 * u, 1, U.rgb(pal, "paper")), cx + 2 * u, y + fh / 2, anchor="lm")
        pc = U.c255(pal, p["post"]) if typed else mc
    else:
        U.put(sp, U.text("Add a comment...", "nunito", 22 * u, mc), fx0 + 22 * u, y + fh / 2, anchor="lm"); pc = mc
    U.put(sp, U.text("Post", p["font"], 22 * u, pc), fx0 + fw - 22 * u, y + fh / 2, anchor="rm")
    x = p["pos"][0] * W - sw / 2; yy = p["pos"][1] * H - (1 - k) * (sh + 60 * u)
    shd = np.zeros((int(sh + 100 * u), int(sw + 100 * u), 4), np.float32)
    shd[int(50 * u):int(50 * u) + sp.shape[0], int(50 * u):int(50 * u) + sp.shape[1], 3] = sp[..., 3]
    shd[..., 3] = cv2.GaussianBlur(shd[..., 3], (0, 0), max(1, 22 * u)) * 0.4
    U.put(out, shd, x - 50 * u, yy - 50 * u + 14 * u, k)
    U.put(out, sp, x, yy, k)
    return out

def _icon(c, kind, cx, cy, r, u, pal):
    """Small drawn reaction glyphs on an RGBA canvas. Colours are palette roles."""
    def rgb(role):
        return tuple(float(v) for v in U.rgb(pal, role))
    if kind == "heart":
        col = rgb("hot")
        U.circle(c, cx - r * 0.42, cy - r * 0.2, r * 0.48, col); U.circle(c, cx + r * 0.42, cy - r * 0.2, r * 0.48, col)
        pts = np.array([(cx - r * 0.88, cy - r * 0.05), (cx + r * 0.88, cy - r * 0.05), (cx, cy + r * 0.85)], np.float32)
        cv2.fillPoly(c, [np.round(pts * 4).astype(np.int32)], col + (1.0,), cv2.LINE_AA, shift=2)
    elif kind == "fire":
        col = rgb("accent")
        U.circle(c, cx, cy + r * 0.25, r * 0.6, col)
        pts = np.array([(cx - r * 0.6, cy + r * 0.2), (cx + r * 0.6, cy + r * 0.2), (cx + r * 0.1, cy - r * 0.95)], np.float32)
        cv2.fillPoly(c, [np.round(pts * 4).astype(np.int32)], col + (1.0,), cv2.LINE_AA, shift=2)
        U.circle(c, cx, cy + r * 0.38, r * 0.3, rgb("highlight"))
    elif kind == "star":
        a = np.arange(10) * np.pi / 5 - np.pi / 2; rad = np.where(np.arange(10) % 2 == 0, r, r * 0.45)
        pts = np.stack([cx + np.cos(a) * rad, cy + np.sin(a) * rad], 1).astype(np.float32)
        cv2.fillPoly(c, [np.round(pts * 4).astype(np.int32)], rgb("highlight") + (1.0,), cv2.LINE_AA, shift=2)
    elif kind == "smile":
        U.circle(c, cx, cy, r * 0.9, rgb("highlight"))
        ink = rgb("ink")
        U.circle(c, cx - r * 0.3, cy - r * 0.2, r * 0.11, ink); U.circle(c, cx + r * 0.3, cy - r * 0.2, r * 0.11, ink)
        cv2.ellipse(c, (int(cx * 4), int((cy + r * 0.1) * 4)), (int(r * 0.45 * 4), int(r * 0.35 * 4)), 0, 15, 165, ink + (1.0,), max(1, int(2.5 * u)), cv2.LINE_AA, shift=2)
    elif kind == "check":
        U.circle(c, cx, cy, r * 0.9, rgb("ok")); U.check_mark(c, cx, cy, r * 0.75, U.rgb(pal, "paper"), 3.5 * u)
    else:  # clap / anything else: two tilted rounded palms
        for s in (-1, 1):
            pal_ = U.panel(r * 0.7, r * 1.4, r * 0.32, rgb("accent"))
            M = cv2.getRotationMatrix2D((pal_.shape[1] / 2, pal_.shape[0] / 2), s * 18, 1.0)
            pal_ = cv2.warpAffine(pal_, M, (pal_.shape[1] + 8, pal_.shape[0] + 8))
            U.put(c, pal_, cx + s * r * 0.28, cy, anchor="cm")
