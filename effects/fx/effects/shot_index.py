import math
import cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import over
from ._scene import rgbf, rrect, put, line, text_w, progress, mix

def _blit(dst, text, kind, size, rgb, x, base_y, opacity=1.0, anchor="l"):
    """Draw text with its baseline at base_y; x is the left edge (anchor l), centre (c) or right edge (r). In place on dst."""
    if not text: return
    spr, pad, b, w = line(text, kind, int(round(size)), tuple(round(float(c), 3) for c in rgb))
    x0 = x if anchor == "l" else x - w / 2 if anchor == "c" else x - w
    over(dst, spr, int(round(x0 - pad)), int(round(base_y - b)), opacity)


def _rows(items):
    rows, n = [], 0
    for it in items:
        d = {"text": it} if isinstance(it, str) else dict(it)
        d["text"] = str(d.get("text", ""))
        if d.get("number", True): n += 1; d["num"] = n
        else: d["num"] = None
        rows.append(d)
    return rows, n

def _active(ctx, p, rows):
    """-> (current index, previous index, seconds since the change)."""
    n = len(rows); t = ctx.t
    if p["active"] is not None:
        a = int(clamp(p["active"], 0, n - 1)); return a, a, 1e9
    if p["schedule"]:
        sc = sorted((float(a), int(b)) for a, b in p["schedule"]); cur, prev, t0 = sc[0][1], sc[0][1], -1e9
        for k, (s, i) in enumerate(sc):
            if s <= t: prev = sc[k - 1][1] if k > 0 else i; cur = i; t0 = s
        return int(clamp(cur, 0, n - 1)), int(clamp(prev, 0, n - 1)), t - t0
    k = min(n - 1, int(ctx.u * n)); return k, max(0, k - 1), t - k * ctx.dur / n

@register("shot_index", defaults=dict(items=["Step one", "Step two", "Step three", "Step four", "Step five", "Step six"],
                                      title="IN THIS VIDEO", side="right", width=0.29, active=None, schedule=None,
                                      footer="", footer_chip_at=None, intro=0.0, outro=0.0, slide=0.15,
                                      panel="bg", highlight="text", chip="accent"))
def shot_index(ctx, p):
    """A tall list panel on one side of the frame names every beat of the video and lights up the current one.
    items: names (a plain string, or {"text": ..., "number": false} to show a dot and skip it in the count).
    title: small caps header; the counter at its right reads "current / total". side: "right" or "left".
    width: panel width as a fraction of the frame width (capped at 0.42 of the height on wide frames).
    The lit row is `active` (0-based index) if given, else the row in `schedule` (list of [seconds, index]), else the
    rows are spread evenly over the effect. The light bar slides to the next row over `slide` seconds.
    footer: bold line under the list; from footer_chip_at (seconds) it turns into a coloured chip with a small pop;
    a negative footer_chip_at means it is already a chip (no pop).
    intro / outro: SECONDS (unlike most effects, which use a fraction of the window) to slide the panel in / out (0 = none), so several windows in a row can each draw it
    without it moving again. panel / highlight / chip: colours (palette role, '#rrggbb' or RGB)."""
    F = ctx.frame; H, W = ctx.H, ctx.W; st = ctx.state
    rows, total = _rows(p["items"]); n = len(rows)
    if n == 0: return F.copy()
    pw = int(round(min(p["width"] * W, 0.42 * H))); u0 = pw / 300.0
    pad = int(round(18 * u0)); has_footer = bool(p["footer"])
    head_h = int(round(34 * u0)); foot_h = int(round(46 * u0)) if has_footer else 0
    row_max = 38 * u0; avail_max = 0.86 * H - head_h - foot_h - 2 * pad
    row_h = min(row_max, avail_max / n); list_h = row_h * n
    ph = int(round(head_h + foot_h + 2 * pad + list_h))
    px = int(round(W - pw - 0.015 * W)) if p["side"] == "right" else int(round(0.015 * W)); py = int(round(0.07 * H))
    tx = rgbf(ctx, "text")
    pcol = tuple(rgbf(ctx, p["panel"]))                                             # the panel role colour itself
    key = ("_si", W, H, pw, ph, n, p["title"], tuple(r["text"] for r in rows), has_footer, str(p["panel"]), tuple(round(c, 3) for c in pcol))
    if st.get("_key") != key:
        bw1 = max(1, int(round(1.2 * u0)))
        base = rrect(pw, ph, int(round(14 * u0)), pcol, 0.95, border=bw1, border_rgb=mix(pcol, tx, 0.22))
        pan = base[..., :3].copy(); fs = max(7, int(round(12 * u0)))
        _blit(pan, p["title"], "mono", fs, mix(pcol, tx, 0.7), pad, pad + head_h * 0.45 + 0.36 * fs)
        ry = int(pad + head_h - 2 * u0); lw = max(1, int(round(u0)))
        pan[ry:ry + lw, pad:pw - pad] = mix(pcol, tx, 0.25)
        if has_footer:
            fy = int(ph - pad - foot_h + 2 * u0); pan[fy:fy + lw, pad:pw - pad] = mix(pcol, tx, 0.25)
        fsz = int(max(7, min(row_h * 0.74, 30 * u0)))                               # cap height ~ 55-60% of the row pitch
        numw = text_w("00", "mono", fsz * 0.6); room = pw - 2 * pad - numw - 10 * u0
        longest = max((text_w(r["text"], "sans-bold", fsz) for r in rows), default=1)   # the bold lit row is the widest
        if longest > room: fsz = int(max(6, fsz * room / longest)); numw = text_w("00", "mono", fsz * 0.6)
        st["_key"] = key; st["_base"] = (base[..., 3].copy(), pan); st["_fsz"] = fsz; st["_numw"] = numw
    alpha, pan0 = st["_base"]; fsz = st["_fsz"]; numw = st["_numw"]
    pan = pan0.copy()
    cur, prev, dt = _active(ctx, p, rows)
    k = ease("out_cubic", dt / p["slide"]) if p["slide"] > 0 else 1.0
    by_c = pad + head_h + row_h * (prev + (cur - prev) * k + 0.5)                   # light bar centre (panel px)
    hl = rgbf(ctx, p["highlight"]); dark = tuple(c * 0.6 for c in pcol)
    bh = int(round(row_h * 0.86)); bx = int(round(pad * 0.45)); bw = pw - 2 * bx
    if bh >= 4:
        over(pan, rrect(bw, bh, int(round(min(bh * 0.28, 7 * u0))), hl, 1.0), bx, int(round(by_c - bh / 2)))
    for i, r in enumerate(rows):
        yc = pad + head_h + row_h * (i + 0.5); base_y = yc + 0.36 * fsz
        ov = clamp(1 - abs(by_c - yc) / (0.55 * row_h))                              # how much bar sits under this row
        norm = tx if i < cur else mix(pcol, tx, 0.62)                               # passed = bright, upcoming = ~60 %
        if i == cur: norm = tx
        col = mix(norm, dark, ov)
        if r["num"] is None:
            cv2.circle(pan, (int(pad + 2.5 * u0), int(yc)), max(1, int(round(1.8 * u0))), col, -1, cv2.LINE_AA)
        else:
            _blit(pan, f"{r['num']:02d}", "mono", fsz * 0.6, mix(col, pcol, 0.3 * (1 - ov)), pad, base_y)
        _blit(pan, r["text"], "sans-bold" if ov > 0.5 else "sans", fsz, col, pad + numw + 10 * u0, base_y)
    num = next((rows[j]["num"] for j in range(cur, -1, -1) if rows[j]["num"] is not None), 0)
    cs = max(7, int(round(12 * u0)))
    _blit(pan, f"{num:02d} / {total:02d}", "mono", cs, mix(pcol, tx, 0.7), pw - pad, pad + head_h * 0.45 + 0.36 * cs, anchor="r")
    if has_footer:
        cy = ph - pad - foot_h * 0.45; fs2 = max(8, int(round(14 * u0)))
        fa = p["footer_chip_at"]; ck = None if fa is None else (1e9 if float(fa) < 0 else ctx.t - float(fa))
        if ck is None or ck < 0:
            _blit(pan, p["footer"], "sans-bold", fs2, tx, pw / 2, cy + 0.36 * fs2, anchor="c")
        else:
            cw, ch = pw - 2 * pad, int(foot_h * 0.8)
            chip = rrect(cw, ch, int(round(ch * 0.25)), rgbf(ctx, p["chip"]), 1.0)
            rgb = chip[..., :3].copy(); _blit(rgb, p["footer"], "sans-bold", fs2, dark, cw / 2, ch / 2 + 0.36 * fs2, anchor="c")
            chip[..., :3] = rgb
            q = clamp(ck / 0.28); sc = 1.0 + 0.14 * math.sin(math.pi * q) * (1 - q) ** 0.5 * 2 if ck < 0.28 else 1.0
            pan = put(pan, chip, pw / 2, cy, sc)
    sl = 0.0
    if p["intro"] > 0: sl = 1 - ease("out_cubic", ctx.t / p["intro"])
    te = progress(ctx) * ctx.dur                                                    # = dur on the last rendered frame, so the slide-out completes
    if p["outro"] > 0 and te > ctx.dur - p["outro"]: sl = max(sl, ease("in_cubic", (te - (ctx.dur - p["outro"])) / p["outro"]))
    x = int(round(px + (1 if p["side"] == "right" else -1) * sl * (pw + 0.05 * W)))
    out = F.copy()
    x0, y0, x1, y1 = max(0, x), max(0, py), min(W, x + pw), min(H, py + ph)
    if x1 <= x0 or y1 <= y0: return out
    a = alpha[y0 - py:y1 - py, x0 - x:x1 - x][..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - a) + pan[y0 - py:y1 - py, x0 - x:x1 - x] * a
    return out
