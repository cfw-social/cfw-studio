import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

@register("command_window", defaults=dict(
        prefix="/effects", name="spotlight",
        options=[["glass-cards", "frosted cards beside you"], ["punch", "one giant word behind you"], ["spotlight", "dark room, you stay lit"],
                 ["checklist", "a list that ticks line by line"], ["timeline", "mini editor with a playhead"],
                 ["match-cut", "pages swap, one word stays"], ["toggles", "phone switches under your chin"]],
        commands=[["/effects", "looks for one talking clip"], ["/help", "list commands"], ["/clear", "start fresh"]],
        done=[], done_fmt="clip-{name}.mp4", title="", attach="clip.mp4", attach_sub="Video", attach_at=0.0,
        empty_title="What should we make?", placeholder="Reply…", type_at=0.4, type_dur=1.2, enter_at=None, cut_at=None,
        bg="chrome", chrome="chrome", line="line", ink="ink", muted="muted", accent="accent", ok="ok",
        font="nunito-bold", mono="mono", cursor=True, ui_scale=1.0))
def command_window(ctx, p):
    """A generic desktop app window fills the frame: a slash command is typed character by character into the input,
    a suggestion list filters as you type, enter is pressed, then a HARD CUT at cut_at passes the clip through (with
    whatever effects ran before this one). Put it LAST in the effect list, so it covers the frame until cut_at.
    Typed text is f"{prefix} {name}". done = names already finished, shown as ticked rows (done_fmt). The window chrome
    is generic (three dots, no product name, no logo). ui_scale > 1 enlarges the UI (about 1.3 reads well full-frame 9:16;
    1.0 suits a 1080x960 top pane)."""
    F = ctx.frame; H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]; st = ctx.state
    full = f"{p['prefix']} {p['name']}".strip()
    enter = p["enter_at"] if p["enter_at"] is not None else p["type_at"] + p["type_dur"] + 0.25
    cut = p["cut_at"] if p["cut_at"] is not None else enter + 0.15
    if ctx.t >= cut: return F
    tu = clamp((ctx.t - p["type_at"]) / max(0.05, p["type_dur"]))
    typed = full[:int(math.ceil(tu * len(full)))] if ctx.t >= p["type_at"] else ""
    c = lambda k: U.rgb(pal, p[k]); c8 = lambda k: U.c255(pal, p[k])
    key = ("_win", W, H)
    if key not in st: st[key] = _chrome(p, W, H, u, c, c8, pal)
    out = st[key].copy()
    L, R = 130 * u, W - 40 * u
    # thread: attached clip chip with a live thumbnail, then finished rows
    y = 110 * u
    if ctx.t >= p["attach_at"] and p["attach"]:
        a = ease("out_cubic", (ctx.t - p["attach_at"]) / 0.2)
        t1 = U.text(p["attach"], p["font"], 28 * u, c8("ink")); t2 = U.text(p["attach_sub"], p["font"], 22 * u, c8("muted"))
        tb = 92 * u; cw = tb + 18 * u + max(t1.shape[1], t2.shape[1]) + 40 * u; chh = tb + 28 * u
        chip = U.panel(cw, chh, 18 * u, U.rgb(pal, "paper"), 1.0, c("line"), 1)
        th = np.zeros((int(tb), int(tb), 4), np.float32); th[..., :3] = U.cover_crop(ctx.src, int(tb), int(tb), 0.5, 0.3); th[..., 3] = U.rr(tb, tb, 12 * u)
        U.put(chip, th, 14 * u, 14 * u); U.put(chip, t1, 14 * u + tb + 18 * u, 22 * u); U.put(chip, t2, 14 * u + tb + 18 * u, 22 * u + t1.shape[0] + 4 * u)
        U.put(out, chip, R - cw, y, a); y += chh + 22 * u
    elif p["empty_title"]:
        U.put(out, U.text(p["empty_title"], "fraunces", 50 * u, c8("ink")), (L + R) / 2, 280 * u, 0.85, anchor="ct")
    for nm in list(p["done"])[-4:]:
        d = int(34 * u); dot = np.zeros((d + 4, d + 4, 4), np.float32); U.circle(dot, d / 2 + 2, d / 2 + 2, d / 2, c("ok")); U.check_mark(dot, d / 2 + 2, d / 2 + 2, d * 0.42, U.rgb(pal, "paper"), 3 * u)
        U.put(out, dot, L, y); U.put(out, U.text(p["done_fmt"].format(name=nm), p["mono"], 27 * u, c8("ink")), L + d + 16 * u, y + d / 2 + 2, anchor="lm")
        y += d + 14 * u
    # suggestion list
    ib_h = 140 * u; ib_y = H - 40 * u - ib_h
    if typed:
        rest = typed[len(p["prefix"]) + 1:] if typed.startswith(p["prefix"] + " ") else None
        rows = [r for r in p["commands"] if r[0].startswith(typed)] or p["commands"][:1] if rest is None else \
               [r for r in p["options"] if r[0].startswith(rest.strip())][:4]
        if rows:
            rh = 62 * u; ph = rh * len(rows) + 20 * u
            pan = U.panel(R - L, ph, 18 * u, U.rgb(pal, "paper"), 1.0, c("line"), 1)
            for i, (a_, b_) in enumerate(rows):
                if i == 0: U.put(pan, U.panel(R - L - 4 * u, rh, 0, c("accent") * 0.12 + U.rgb(pal, "paper") * 0.88), 2 * u, 10 * u)
                U.put(pan, U.text(a_, p["mono"], 27 * u, c8("accent") if i == 0 else c8("ink")), 26 * u, 10 * u + rh * (i + 0.5), anchor="lm")
                U.put(pan, U.text(b_, p["font"], 25 * u, c8("muted")), 26 * u + 260 * u, 10 * u + rh * (i + 0.5), anchor="lm")
            U.put(out, pan, L, ib_y - 16 * u - ph)
    # input box
    active = ctx.t >= p["type_at"] - 0.1
    box = U.panel(R - L, ib_h, 22 * u, U.rgb(pal, "paper"), 1.0, c("accent") if active else c("line"), max(1, int(2 * u)))
    if typed:
        ts = U.text(typed, p["mono"], 32 * u, c8("ink")); U.put(box, ts, 26 * u, 24 * u)
        cx = 26 * u + ts.shape[1]
    else:
        ts = U.text(p["placeholder"] if ctx.t >= p["attach_at"] else "Type /", p["font"], 32 * u, c8("muted")); U.put(box, ts, 26 * u, 24 * u); cx = 26 * u
    if active and int(ctx.t * 2.4) % 2 == 0:
        U.put(box, U.panel(3 * u, 36 * u, 0, c("ink")), cx, 30 * u)
    sb = 56 * u; send = U.panel(sb, sb, 14 * u, c("accent"))
    q = (np.array([(0.5, 0.25), (0.5, 0.75)], np.float32) * sb * 4).astype(np.int32)
    mark = tuple(float(v) for v in U.rgb(pal, "paper")) + (1.0,)
    cv2.line(send, tuple(q[0]), tuple(q[1]), mark, max(1, int(5 * u)), cv2.LINE_AA, shift=2)
    hd = (np.array([(0.3, 0.45), (0.5, 0.25), (0.7, 0.45)], np.float32) * sb * 4).astype(np.int32)
    cv2.polylines(send, [hd], False, mark, max(1, int(5 * u)), cv2.LINE_AA, shift=2)
    press = 1 - 0.12 * (1.0 if enter - 0.12 < ctx.t < enter + 0.05 else 0.0)
    U.put(box, U.scaled(send, press), R - L - 18 * u - sb * press, ib_h - 16 * u - sb * press)
    U.put(out, box, L, ib_y)
    if p["cursor"]:
        m = ease("out_cubic", (ctx.t - (p["type_at"] - 0.4)) / 0.4)
        x0, y0 = lerp(0.70 * W, R - 40 * u, m), lerp(ib_y - 200 * u, ib_y + ib_h - 50 * u, m)
        _cursor(out, x0, y0, u, 1 - 0.15 * (enter - 0.12 < ctx.t < enter), pal)
    return out[..., :3]

def _chrome(p, W, H, u, c, c8, pal):
    out = np.zeros((H, W, 4), np.float32); out[..., :3] = c("bg"); out[..., 3] = 1
    bar = 74 * u
    U.put(out, U.panel(W, bar, 0, c("chrome")), 0, 0); U.put(out, U.panel(W, max(1, u), 0, c("line")), 0, bar)
    for i, role in enumerate(("hot", "highlight", "ok")):
        U.circle(out, 39 * u + i * 34 * u, 37 * u, 11 * u, U.rgb(pal, role))
    if p["title"]:
        U.put(out, U.text(p["title"], p["font"], 24 * u, c8("muted")), W / 2, bar / 2, anchor="cm")
    U.put(out, U.panel(92 * u, H - bar, 0, c("chrome")), 0, bar + 1)
    U.put(out, U.panel(max(1, u), H - bar, 0, c("line")), 92 * u, bar)
    plus = U.panel(50 * u, 50 * u, 14 * u, c("accent")); U.put(plus, U.text("+", "nunito", 38 * u, U.c255(pal, "paper")), 25 * u, 25 * u, anchor="cm")
    U.put(out, plus, 21 * u, bar + 24 * u)
    for i in range(4): U.put(out, U.panel(40 * u, 40 * u, 10 * u, c("line")), 26 * u, bar + 110 * u + i * 62 * u)
    return out

def _cursor(out, x, y, u, k, pal):
    pts = np.array([(1, 1), (1, 22), (6.5, 17), (10, 26), (13.5, 24.5), (10, 16), (17, 16)], np.float32) * 2 * u * k
    pts = pts + (x, y)
    q = np.round(pts * 4).astype(np.int32)
    sh = np.zeros(out.shape[:2], np.float32); cv2.fillPoly(sh, [q + int(8 * u)], 0.35, cv2.LINE_AA, shift=2)
    sh = cv2.GaussianBlur(sh, (0, 0), max(1, 2 * u)); out[..., :3] *= (1 - sh[..., None])
    fill = tuple(float(v) for v in U.rgb(pal, "ink")) + (1.0,)
    rim = tuple(float(v) for v in U.rgb(pal, "paper")) + (1.0,)
    cv2.fillPoly(out, [q], fill, cv2.LINE_AA, shift=2)
    cv2.polylines(out, [q], True, rim, max(1, int(3 * u)), cv2.LINE_AA, shift=2)
