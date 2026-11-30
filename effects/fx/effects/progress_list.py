import numpy as np
from ..core import register
from ..anim import ease, clamp, lerp
from . import _ui as U

_ITEMS = ["/intro", "/cards", "/punch", "/limelight", "/checklist", "/timeline", "/toggles", "/outro"]

@register("progress_list", defaults=dict(ui_scale=1.0, title="Looks to try", subtitle="one clip, one command each", items=None, steps=None,
                                         first=0.3, visible=8, pos=[0.58, 0.40], width=0.38, row_h=0.052, radius=28,
                                         panel="paper", panel_alpha=0.96, text_color="ink", muted="muted",
                                         check="accent", badge="ink", badge_text="paper", font="nunito-bold",
                                         chip=True, chip_pos=[0.04, 0.045], chip_label=None, chip_alpha=0.82, slide=0.4))
def progress_list(ctx, p):
    """A white side panel lists every step of a run; as each step time arrives the step before it ticks, the current row
    turns bold, the "03/08" badge counts up and the list scrolls so the current row stays in view. With chip=True a small
    dark pill top-left repeats the counter and the current step's name. items: list of strings; steps: seconds, one per
    item (default: spread from `first` to the end). Generic drawing; the list words are the caller's."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx) * p["ui_scale"]; out = ctx.frame.copy()
    items = list(p["items"] or _ITEMS); n = len(items)
    steps = p["steps"] or [p["first"] + i * (max(0.1, ctx.dur - p["first"]) / max(1, n)) for i in range(n)]
    cur = max(0, sum(ctx.t >= s for s in steps) - 1) if ctx.t >= steps[0] else -1
    k = ease("out_cubic", ctx.t / max(0.05, p["slide"]))
    tc, mc = U.c255(pal, p["text_color"]), U.c255(pal, p["muted"]); ck = U.rgb(pal, p["check"])
    vis = max(1, min(int(p["visible"]), n)); rh = p["row_h"] * W; pad = 26 * u; head = 96 * u
    pw = p["width"] * W; ph = head + rh * vis + pad
    x = p["pos"][0] * W + (1 - k) * 90 * u; y = p["pos"][1] * H
    # scroll so the current row sits in view (eased between steps)
    target = clamp(cur - (vis - 2), 0, n - vis) if cur >= 0 else 0
    prev = ctx.state.get("_scroll", float(target)); scroll = prev + (target - prev) * 0.25
    ctx.state["_scroll"] = scroll
    card = U.panel(pw, ph, p["radius"] * u, U.rgb(pal, p["panel"]), p["panel_alpha"])
    bt = U.text(f"{max(0, cur + 1):02d}/{n:02d}", "mono", 20 * u, U.c255(pal, p["badge_text"]))
    bw, bh = bt.shape[1] + 22 * u, bt.shape[0] + 8 * u
    ts = 34 * u; tt = U.text(p["title"], p["font"], ts, tc); room = pw - 2 * pad - bw - 12 * u
    if tt.shape[1] > room: tt = U.text(p["title"], p["font"], max(10, ts * room / tt.shape[1]), tc)  # shrink to clear the badge
    U.put(card, tt, pad, pad - 6 * u)
    U.put(card, U.text(p["subtitle"], "nunito", 18 * u, mc), pad, pad + 38 * u)
    U.put(card, U.panel(bw, bh, bh / 2, U.rgb(pal, p["badge"])), pw - pad - bw, pad)
    U.put(card, bt, pw - pad - bw / 2, pad + bh / 2, anchor="cm")
    body = np.zeros((int(rh * vis), int(pw), 4), np.float32)
    for i, it in enumerate(items):
        ry = (i - scroll) * rh
        if ry < -rh or ry > rh * vis: continue
        cy = ry + rh / 2; cx = pad + 14 * u; r = 13 * u
        done, now = i < cur, i == cur
        d = int(2 * r + 8); dot = np.zeros((d, d, 4), np.float32)
        if done:
            s = ease("out_back", (ctx.t - steps[i + 1]) / 0.3) if i + 1 < n else 1.0
            U.circle(dot, r + 4, r + 4, r * lerp(0.7, 1.0, clamp(s, 0, 1.1)), ck)
            U.check_mark(dot, r + 4, r + 4, r * 0.9, U.rgb(pal, "paper"), 3.2 * u)
        else:
            U.circle(dot, r + 4, r + 4, r - 1, U.rgb(pal, p["muted"]), max(1, int(2.2 * u)))
        U.put(body, dot, cx - r - 4, cy - r - 4)
        col = tc if (now or done) else mc
        U.put(body, U.text(it, p["font"] if now else "nunito", (25 if now else 23) * u, col), cx + r + 14 * u, cy, 1.0 if not done else 0.75, anchor="lm")
    U.put(card, body, 0, head)
    U.put(out, card, x, y, k)
    if p["chip"] and cur >= 0:
        lab = p["chip_label"] or items[cur].lstrip("/").replace("-", " ").capitalize()
        num = U.text(f"{cur + 1:02d}/{n:02d}", "mono", 22 * u, U.c255(pal, "paper"))
        txt = U.text(lab, p["font"], 28 * u, U.c255(pal, "paper"))
        cw = num.shape[1] + txt.shape[1] + 58 * u; chh = max(num.shape[0], txt.shape[0]) + 16 * u
        pill = U.panel(cw, chh, chh / 2, U.rgb(pal, "ink"), p["chip_alpha"])
        U.put(pill, U.panel(num.shape[1] + 16 * u, chh - 10 * u, (chh - 10 * u) / 2, ck), 5 * u, 5 * u)
        U.put(pill, num, 13 * u, chh / 2, anchor="lm")
        U.put(pill, txt, num.shape[1] + 36 * u, chh / 2, anchor="lm")
        pop = ease("out_back", (ctx.t - steps[cur]) / 0.25)
        U.put(out, U.scaled(pill, lerp(0.85, 1.0, clamp(pop, 0, 1.1))), p["chip_pos"][0] * W, p["chip_pos"][1] * H, k)
    return out
