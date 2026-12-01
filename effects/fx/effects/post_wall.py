import numpy as np, cv2
from ..core import register
from ..anim import clamp
from ..compose import over
from ._scene import rrect, text_sprite, rgbf, seeded, seed_int, progress


def _tones(ctx, p):
    t, a = np.array(rgbf(ctx, p["tile_a"]), np.float32), np.array(rgbf(ctx, p["tile_b"]), np.float32)
    grey = np.array(rgbf(ctx, "muted"), np.float32)
    return np.stack([t, a, (t + a) / 2, grey, (grey + a) / 2])


def _wall(ctx, p, S, W, H):
    """Static parts: geometry, lit-tile patch, empty-cell outline patch, fill order (cached)."""
    cols, rows = max(1, int(p["cols"])), max(1, int(p["rows"])); sd = seed_int(p["seed"])
    ax0, ay0, ax1, ay1 = p["area"]; mx = p["margin"] * S
    hd = 0.1 * S; aw, ah = max(1.0, (ax1 - ax0) * W - 2 * mx), max(1.0, (ay1 - ay0) * H - hd - mx)
    cell = int(min(aw / cols, ah / rows))
    if cell < 1: cell = 1; cols, rows = max(1, min(cols, int(aw))), max(1, min(rows, int(ah)))      # the grid is wider than the area: draw fewer cells, never smaller than 1 px
    gw, gh = cell * cols, cell * rows
    gx, gy = int(round(ax0 * W + mx + (aw - gw) / 2)), int(round(ay0 * H + hd))
    pad = max(1, int(cell * 0.1)) if cell >= 4 else (1 if cell == 3 else 0)
    tile = rrect(cell - 2 * pad, cell - 2 * pad, max(1, (cell - 2 * pad) * 0.22), (1, 1, 1))
    rng_t = seeded(sd, rows, cols); rng_j = seeded(sd + 1, rows, cols)
    # mostly light and neutral tiles, a few accent ones
    w = np.array([0.42, 0.06, 0.12, 0.30, 0.10]); idx = np.searchsorted(np.cumsum(w), rng_t * w.sum()).clip(0, 4)
    tones = _tones(ctx, p); lit = np.zeros((gh, gw, 4), np.float32); out_ = np.zeros((gh, gw, 4), np.float32)
    ocol = np.array(rgbf(ctx, p["tile_a"]), np.float32)
    ring = np.maximum(tile[..., 3] - cv2.erode(tile[..., 3], np.ones((3, 3), np.uint8)), 0)     # 1 px outline of a tile
    for r in range(rows):
        for c in range(cols):
            y, x = r * cell + pad, c * cell + pad; col = np.clip(tones[idx[r, c]] * (0.78 + 0.3 * rng_j[r, c]), 0, 1)
            sl = lit[y:y + tile.shape[0], x:x + tile.shape[1]]; sl[..., :3] = col; sl[..., 3] = tile[..., 3] * 0.92
            so = out_[y:y + tile.shape[0], x:x + tile.shape[1]]; so[..., :3] = ocol; so[..., 3] = ring * 0.5
    n = rows * cols
    if p["fill"] == "random": order = np.random.default_rng(sd + 2).permutation(n)
    else: order = np.array([(rows - 1 - i // cols) * cols + i % cols for i in range(n)])      # bottom row first, left to right, rising
    rank = np.empty(n, np.int32); rank[order] = np.arange(n)
    return dict(top=ay0 * H + mx + 0.03 * S, cols=cols, rows=rows, cell=cell, gx=gx, gy=gy, gw=gw, gh=gh, lit=lit, outline=out_, rank=rank.reshape(rows, cols))


@register("post_wall", defaults=dict(cols=28, rows=12, area=(0.0, 0.0, 1.0, 0.55), margin=0.035, fill="rows", fill_to=1.0, seed=3,
                                     count_from=0, count_to=1500, count_label="POSTS", day_label="DAY", day_to=365, legend="NO DATA",
                                     tile_a="paper", tile_b="accent", color="paper", dim=0.35, outro=0.12))
def post_wall(ctx, p):
    """A wall of small tiles fills up behind the subject while a counter runs: "this many posts".
    cols x rows tiles sit in the top part of the frame (area = x0, y0, x1, y1 as fractions). Empty cells show as a faint
    outline. Tiles switch on in order `fill` ("rows" = bottom row first, left to right, rising; "random" = seeded) and the
    filled share rises quickly (about half by 40% of the effect, all by 85%) up to fill_to (1 = every tile; 0.5 = half of them). Each tile takes one of five tones between tile_a, tile_b and grey,
    so the wall reads like a heat map. Top right of the area: a big number counting from count_from to count_to with thousands
    separators, then count_label. Top left: a small label that counts too (day_label, up to day_to). Bottom left of the
    grid: a tiny swatch and `legend` for empty cells. The counters run on the same curve as the fill, but they always end on count_to and day_to, whatever fill_to is.
    Everything sits behind the subject and the room is dimmed by `dim` so the wall reads.
    color = text colour (default "paper"); tile_a, tile_b = tile tone colours (defaults "paper" and "accent"; role, #rrggbb or RGB).
    margin = gap between the grid and the edges of the area, as a fraction of the shorter frame side (default 0.035).
    seed = seed for the tile tones and the random fill order (default 3; any number). outro = fraction of the effect that
    fades the wall out (default 0.12). A grid wider than the area draws fewer cells (never smaller than 1 px).
    Defaults: cols 28, rows 12, area (0, 0, 1, 0.55), fill "rows", fill_to 1, count_from 0, count_to 1500,
    count_label "POSTS", day_label "DAY", day_to 365, legend "NO DATA", dim 0.35."""
    F, M = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; st = ctx.state; S = min(W, H)
    key = ("_wall", W, H, p["cols"], p["rows"], tuple(p["area"]), p["fill"], seed_int(p["seed"]), p["margin"], str(p["tile_a"]), str(p["tile_b"]), ctx.palette.get("name"))
    if key not in st: st[key] = _wall(ctx, p, S, W, H)
    g = st[key]; O = float(p["outro"])
    u = progress(ctx)
    x_ = clamp(u / 0.85); run = 1 - (1 - x_) ** 1.15                                      # about half way by u = 0.4, done by u = 0.85
    prog = run * float(p["fill_to"])                                                      # filled share of the wall; the counters use `run` and always end on count_to / day_to
    vis = 1.0 if O <= 0 else 1 - clamp((u - (1 - O)) / O); vis *= clamp(u / 0.06 if u < 0.06 else 1.0)
    bg = F * (1 - p["dim"] * vis)
    n = g["rows"] * g["cols"]; x = prog * n; on = np.clip(x - g["rank"], 0, 1).astype(np.float32)   # newest tile fades in
    gx, gy, gw, gh, cell = g["gx"], g["gy"], g["gw"], g["gh"], g["cell"]
    x0, y0, x1, y1 = max(0, gx), max(0, gy), min(W, gx + gw), min(H, gy + gh)         # the part of the grid that is inside the frame
    out = np.array(bg, np.float32)
    if x1 > x0 and y1 > y0:
        sx, sy = x0 - gx, y0 - gy; ex, ey = sx + (x1 - x0), sy + (y1 - y0)
        mp = np.repeat(np.repeat(on, cell, 0), cell, 1)[sy:ey, sx:ex, None]
        reg = out[y0:y1, x0:x1]; ol = g["outline"][sy:ey, sx:ex]; lt = g["lit"][sy:ey, sx:ex]
        a = ol[..., 3:4] * (1 - mp) * vis; reg = reg * (1 - a) + ol[..., :3] * a
        a = lt[..., 3:4] * mp * vis; out[y0:y1, x0:x1] = reg * (1 - a) + lt[..., :3] * a
    ax1 = p["area"][2]; col = rgbf(ctx, p["color"]); right = ax1 * W - p["margin"] * S; top = g["top"]
    num = int(round(p["count_from"] + (p["count_to"] - p["count_from"]) * run)); day = int(round(p["day_to"] * run))
    big = max(10, int(S * 0.062)); small = max(8, int(S * 0.022))
    ns = text_sprite(f"{num:,}", "sans-bold", big, col, cache=False); ls = text_sprite(p["count_label"], "mono-bold", small, col) if p["count_label"] else None
    lw = ls.shape[1] if ls is not None else 0; xr = int(right - lw)
    over(out, ns * np.array([1, 1, 1, vis], np.float32), xr - ns.shape[1], int(top - ns.shape[0] / 2 + 0.5 * big * 0.2))
    if ls is not None: over(out, ls * np.array([1, 1, 1, 0.85 * vis], np.float32), xr, int(top + 0.5 * big * 0.5 - ls.shape[0] / 2))
    if p["day_label"]:
        ds = text_sprite(f"{p['day_label']} {day}", "mono-bold", small, col, cache=False)
        over(out, ds * np.array([1, 1, 1, 0.85 * vis], np.float32), gx, int(top - ds.shape[0] / 2 + 0.5 * big * 0.15))
    if p["legend"]:
        sw = max(6, int(small * 0.7)); lg = text_sprite(p["legend"], "mono", max(8, int(small * 0.85)), col); ly = gy + gh + int(S * 0.012)
        ox = rgbf(ctx, p["tile_a"]); lay = out.copy(); cv2.rectangle(lay, (gx, ly), (gx + sw, ly + sw), tuple(float(v) * 0.6 for v in ox), 1, cv2.LINE_AA)
        out = out * (1 - vis) + lay * vis
        over(out, lg * np.array([1, 1, 1, 0.7 * vis], np.float32), gx + sw + 6, ly + sw // 2 - lg.shape[0] // 2)
    return np.clip(out * (1 - M[..., None]) + F * M[..., None], 0, 1).astype(np.float32)
