import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp, lerp
from ..compose import feather, grow
from ..palette import colorf
from ..sprites import ClipBank, card
from . import _ui as U

@register("clone_wall", defaults=dict(clips=None, cols=6, rows=6, gap=12, radius=14, tilt=4.0, seed=3, intro=0.5,
                                      self_delay=5, wall_dim=0.35, vignette=0.6, bg="bg", rim="glow", rim_size=24,
                                      rim_strength=0.6, word=None, word_font="fraunces", word_color="highlight",
                                      word_glow="glow", word_y=0.62, word_h=0.12, word_at=0.3))
def clone_wall(ctx, p):
    """The room behind the subject is replaced by a wall of small playing tiles (other clips, or delayed copies of this
    clip) that cascade in, sit slightly dimmed with a dark vignette, while the subject stays cut out in front with a soft
    rim glow. Optional word: one short glowing word (or number) drawn in front of the subject at word_y.
    Needs a subject matte (segmentation, or --matte)."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; st = ctx.state; pal = ctx.palette; u = U.unit(ctx)
    c, r, g = int(p["cols"]), int(p["rows"]), p["gap"] * u
    tw = (W - g * (c + 1)) / c; th = tw * 16 / 9
    if th * r + g * (r + 1) < H:  # fill the height
        th = (H - g * (r + 1)) / r; tw = min(tw, th * 9 / 16)
    tw, th = int(tw), int(th)
    if "_bank" not in st:
        st["_bank"] = ClipBank(p["clips"], (tw, th), int(round(ctx.fps)))
        rng = np.random.default_rng(p["seed"])
        st["_jit"] = rng.uniform(-1, 1, (c * r, 3))
    bank, jit = st["_bank"], st["_jit"]
    wall = np.empty_like(F); wall[:] = colorf(pal, p["bg"])
    x0 = (W - (tw * c + g * (c - 1))) / 2; y0 = (H - (th * r + g * (r - 1))) / 2
    for k in range(c * r):
        rr, cc = divmod(k, c)
        d = (abs(cc - (c - 1) / 2) + abs(rr - (r - 1) / 2)) * 0.04
        s = ease("out_back", (ctx.t - d) / max(1e-3, p["intro"])) if p["intro"] > 0 else 1.0
        if s <= 0.02: continue
        img = bank.frame(k, ctx.i + k * 3, ctx, delay=int(p["self_delay"]) * (k % 6 + 1))
        spr = card(img, tw, th, int(p["radius"] * u), 0, colorf(pal, "paper"))
        ang = jit[k, 0] * p["tilt"]; sc = clamp(s, 0, 1.2)
        bw = int((tw + th) * sc * 0.75) + 4; bh = bw
        M = cv2.getRotationMatrix2D((tw / 2, th / 2), ang, sc); M[0, 2] += bw / 2 - tw / 2; M[1, 2] += bh / 2 - th / 2
        L = cv2.warpAffine(np.ascontiguousarray(spr), M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        cx = x0 + cc * (tw + g) + tw / 2 + jit[k, 1] * 6 * u; cy = y0 + rr * (th + g) + th / 2 + jit[k, 2] * 6 * u
        U.put(wall, L, cx, cy, anchor="cm")
    k_in = ease("out_cubic", ctx.t / max(1e-3, p["intro"]))
    if "_vig" not in st:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dd = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.55) / (H * 0.62)) ** 2)
        st["_vig"] = np.clip(dd, 0, 1)[..., None] ** 1.6
    wall = wall * (1 - p["wall_dim"]) * (1 - p["vignette"] * st["_vig"]) + 0.0
    bg = F * (1 - k_in) + wall * k_in
    if p["rim_strength"] > 0:
        rg = feather(grow(m, int(p["rim_size"] * u) // 2), int(p["rim_size"] * u) + 1) * p["rim_strength"] * k_in
        bg = 1 - (1 - bg) * (1 - rg[..., None] * colorf(pal, p["rim"]))
    mm = m[..., None]; out = bg * (1 - mm) + F * mm
    if p["word"]:
        wa = ease("out_back", (ctx.t - p["word_at"]) / 0.35)
        if wa > 0:
            key = ("_word", p["word"], W, H)
            if key not in st:
                from .. import text as T
                from ..palette import color
                size = T.fit_size(p["word"], p["word_font"], W * 0.5, H * p["word_h"], start=500)
                spr = np.array(T.render(p["word"], p["word_font"], size, color(pal, p["word_color"])), np.float32)
                glow = spr.copy(); glow[..., :3] = colorf(pal, p["word_glow"])
                pad = int(40 * u); big = np.zeros((spr.shape[0] + 2 * pad, spr.shape[1] + 2 * pad, 4), np.float32)
                big[pad:pad + spr.shape[0], pad:pad + spr.shape[1]] = glow
                big[..., 3] = np.clip(cv2.GaussianBlur(big[..., 3], (0, 0), 18 * u) * 1.6, 0, 1)
                U.put(big, spr, pad, pad)
                st[key] = big
            spr = U.scaled(st[key], lerp(0.6, 1.0, clamp(wa, 0, 1.1)))
            U.put(out, spr, W / 2, p["word_y"] * H, clamp(wa, 0, 1), anchor="cm")
    return out
