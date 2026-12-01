import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import over
from ._scene import head, rgbf, rrect, seeded, line, text_w, progress, seed_int

def _tile(label, w, ink, paper, edge):
    """Light rounded tile with mono text. Two words: first bold, second smaller and lighter."""
    h = int(round(w * 0.36)); fs = h * 0.46
    words = str(label).split(None, 1)
    def width(fs):
        if len(words) == 2: return text_w(words[0], "mono-bold", fs) + fs * 0.4 + text_w(words[1], "mono", fs * 0.78)
        return text_w(str(label), "mono-bold", fs)
    while width(fs) > w * 0.86 and fs > 6: fs *= 0.93
    spr = rrect(w, h, int(h * 0.22), paper, 1.0, border=max(1, int(w / 150)), border_rgb=edge)
    rgb = spr[..., :3].copy(); base = h / 2 + 0.34 * fs
    x = (w - width(fs)) / 2
    if len(words) == 2:
        s0, p0, b0, _ = line(words[0], "mono-bold", int(round(fs)), tuple(round(c, 3) for c in ink)); over(rgb, s0, int(round(x - p0)), int(round(base - b0)))
        lite = tuple(c * 0.55 + p * 0.45 for c, p in zip(ink, paper)); x2 = x + text_w(words[0], "mono-bold", fs) + fs * 0.4
        s2, p2, b2, _ = line(words[1], "mono", int(round(fs * 0.78)), tuple(round(c, 3) for c in lite)); over(rgb, s2, int(round(x2 - p2)), int(round(base - b2)))
    else:
        s1, p1, b1, _ = line(str(label), "mono-bold", int(round(fs)), tuple(round(c, 3) for c in ink)); over(rgb, s1, int(round(x - p1)), int(round(base - b1)))
    spr[..., :3] = rgb
    return spr

def _blit_rot(out, spr, cx, cy, ang, opacity=1.0):
    """Rotate a small RGBA sprite about its centre and alpha-over it at (cx, cy). In place on out."""
    if opacity <= 0.003: return
    h, w = spr.shape[:2]; r = math.radians(ang); c, s = abs(math.cos(r)), abs(math.sin(r))
    bw, bh = int(w * c + h * s) + 4, int(w * s + h * c) + 4
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0); M[0, 2] += bw / 2 - w / 2; M[1, 2] += bh / 2 - h / 2
    pm = np.dstack([spr[..., :3] * spr[..., 3:], spr[..., 3:]])
    L = cv2.warpAffine(np.ascontiguousarray(pm), M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    a = L[..., 3:4]; rgba = np.dstack([L[..., :3] / np.maximum(a, 1e-6), a[..., 0]])
    over(out, rgba, int(round(cx - bw / 2)), int(round(cy - bh / 2)), opacity)

@register("head_stack", defaults=dict(labels=["One", "Two", "Three", "Four", "Five"], every=None, fall=0.12, max_tilt=7.0,
                                      second_pile=2, second_at=None, second_labels=None, exit=0.22, seed=3,
                                      tile="paper", ink="outline", ghosts=3, follow=26.0))
def head_stack(ctx, p):
    """Little name tiles drop onto the subject's head and pile up, swaying as the head moves; then they tumble off.
    labels: text of each tile (two words: the first is bold, the second smaller and lighter). A tile is about 0.9 of
    the head width, fixed on the first frame (it changes only if the head width changes by more than 25%). Tiles fall from above the frame with gravity and a short motion-blur streak (ghosts = copies),
    land on the pile with a small bounce and a random tilt of at most max_tilt degrees (seeded by seed).
    every: gap between drops as a fraction of the effect (default: all land by 60% of it). fall: fall time as a
    fraction of the effect. follow: how quickly the pile follows the head (higher = stiffer; each tile higher up lags
    more). second_pile: how many extra tiles land in a small pile beside the subject at shoulder height (0 = none);
    second_at: [x, y] fractions for that pile's base; second_labels: their texts (default: the labels reversed).
    exit: the last share of the effect in which the tiles fly off sideways and down, spinning and fading.
    tile / ink: colours (palette role, '#rrggbb' or RGB)."""
    F = ctx.frame; H, W = ctx.H, ctx.W; st = ctx.state; u = progress(ctx)
    labels = [str(x) for x in p["labels"]]; n1 = len(labels); n2 = int(p["second_pile"]) if labels else 0
    if n1 == 0: return F.copy()
    sec = p["second_labels"] or labels[::-1]; N = n1 + n2
    cx, cy, hw, hh = head(ctx); top = cy - hh / 2; chin = cy + hh / 2
    tw0 = max(8, int(round(0.9 * hw)))
    if "_tw" not in st or abs(tw0 - st["_tw"]) > 0.25 * st["_tw"]: st["_tw"] = tw0      # tile size is fixed unless the head changes by more than 25%
    tw = st["_tw"]; th = int(round(tw * 0.36))
    key = ("_hs", tw, str(p["tile"]), str(p["ink"]), tuple(labels), tuple(sec[:n2]))
    if st.get("_key") != key:
        paper, ink = rgbf(ctx, p["tile"]), rgbf(ctx, p["ink"]); edge = tuple(c * 0.75 for c in paper)
        st["_key"] = key; st["_spr"] = [_tile(labels[k] if k < n1 else sec[(k - n1) % len(sec)], tw, ink, paper, edge) for k in range(N)]
        if len(st.get("_x", ())) != N: st["_x"] = [cx] * N                               # the follow spring is never reset by a rebuild
    # spring-like follow: tile k trails the head more the higher it sits (state, one step per frame)
    dt = 1.0 / max(1.0, ctx.fps)
    for k in range(N):
        pk = k if k < n1 else k - n1; rate = p["follow"] / (1.0 + 0.7 * pk)
        st["_x"][k] += (cx - st["_x"][k]) * (1 - math.exp(-dt * rate))
    fall = p["fall"]; t_first = 0.05
    every = p["every"] if p["every"] is not None else (max(0.02, (0.6 - t_first - fall) / max(1, N - 1)) if N > 1 else 0.0)
    out = F.copy(); eo = clamp((u - (1 - p["exit"])) / max(1e-3, p["exit"]))
    # the pile sits on the head top; when the head is close to the frame top the tiles overlap more so the pile stays in view
    stack_h = float(np.clip((top + 0.4 * th - 0.03 * H) / max(1, n1), 0.22 * th, 0.92 * th))
    for k in range(N):
        ts = t_first + k * every; tl = ts + fall
        if u < ts: continue
        spr = st["_spr"][k]; second = k >= n1; pk = k - n1 if second else k
        tilt = (seeded(seed_int(p["seed"]) + 17 * k) * 2 - 1) * p["max_tilt"]
        if second:
            if p["second_at"]: bx, by = p["second_at"][0] * W, p["second_at"][1] * H
            else:
                bx = cx - hw * 1.25 if cx - hw * 1.25 - tw / 2 > 0.02 * W else cx + hw * 1.25       # left, or right if no room
                bx = float(np.clip(bx, tw / 2 + 0.02 * W, W - tw / 2 - 0.02 * W)); by = chin + 0.25 * hh
            tx0 = bx + (st["_x"][k] - cx) * 0.4; ty0 = by - (pk + 0.5) * stack_h
        else:
            tx0 = st["_x"][k]; ty0 = top + 0.4 * th - (pk + 0.5) * stack_h
        sway = (st["_x"][k] - cx) * 0.06
        def pos_at(uu):
            if uu < tl:
                q = clamp((uu - ts) / fall); return tx0, -th + (ty0 + th) * q * q, tilt * q
            b = clamp((uu - tl) / 0.12)
            bounce = -0.28 * th * math.sin(math.pi * b) * (1 - b) ** 1.2 * 2.0
            return tx0, ty0 + bounce, tilt + sway
        x, y, a = pos_at(u)
        op = 1.0
        if eo > 0:
            dirn = 1 if seeded(seed_int(p["seed"]) + 5 * k) > 0.5 else -1
            e = ease("in_cubic", eo)
            x += dirn * W * 0.45 * e; y += H * 0.3 * e * e + e * th; a += dirn * 160 * e; op = 1 - e
        if u < tl:                                     # still falling: motion-blur ghosts above it
            for g in range(int(p["ghosts"]), 0, -1):
                gx, gy, ga = pos_at(max(ts, u - g * 0.012)); _blit_rot(out, spr, gx, gy, ga, 0.34 / g * op)
        _blit_rot(out, spr, x, y, a, op)
    return np.clip(out, 0, 1).astype(np.float32)
