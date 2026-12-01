import math
import numpy as np, cv2
from ..core import register
from ..compose import value_noise, grow, feather
from . import _scene as S


def _smooth(x, a, b):
    t = np.clip((x - a) / max(1e-6, b - a), 0, 1); return t * t * (3 - 2 * t)


def _build(ctx, p):
    H, W = ctx.H, ctx.W; Sz = min(W, H); seed = S.seed_int(p["seed"]); r = np.random.default_rng(seed)
    m = ctx.mask > 0.5; ys, xs = np.nonzero(m[::2, ::2]); ys, xs = ys * 2, xs * 2
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    th = math.radians(p["direction"]); wx, wy = math.cos(th), -math.sin(th)              # wind (screen coords: y is down)
    cs = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32); pr = cs[:, 0] * wx + cs[:, 1] * wy
    X = np.arange(W, dtype=np.float32)[None, :]; Y = np.arange(H, dtype=np.float32)[:, None]
    proj = ((X * wx + Y * wy) - pr.min()) / max(1e-3, pr.max() - pr.min())
    lo = value_noise(H, W, max(8, 0.05 * Sz), seed, 3) - 0.5
    grn = cv2.GaussianBlur(r.random((H, W)).astype(np.float32), (0, 0), 0.8); grn = (grn - grn.mean()) / max(1e-3, grn.std())
    rel01 = np.clip(proj + 0.34 * lo + 0.07 * grn, 0, 1)
    u0, u1 = p["start"], p["end"]; urel = (u0 + (u1 - u0) * rel01).astype(np.float32)
    n = int(p["particles"]); sel = r.integers(0, len(xs), n)
    hx = np.clip(xs[sel] + r.uniform(-1, 1, n), 0, W - 1).astype(np.float32); hy = np.clip(ys[sel] + r.uniform(-1, 1, n), 0, H - 1).astype(np.float32)
    ix, iy = hx.astype(np.int32), hy.astype(np.int32)
    cls = np.where(r.random(n) < 0.08, 2, np.where(r.random(n) < 0.3, 1, 0)).astype(np.int8)
    g = dict(urel=urel, hx=hx, hy=hy, urel_p=urel[iy, ix], wind=(wx, wy), sp=r.uniform(0.55, 1.45, n).astype(np.float32),
             ph1=r.uniform(0, 6.283, n).astype(np.float32), ph2=r.uniform(0, 6.283, n).astype(np.float32),
             f1=r.uniform(1.2, 2.6, n).astype(np.float32), f2=r.uniform(1.0, 2.2, n).astype(np.float32), cls=cls,
             life=r.uniform(0.7, 1.15, n).astype(np.float32), col=None, plate_file=None)
    if p["plate"]: g["plate_file"] = S.load_cover(p["plate"], W, H)
    return g


@register("blow_away", defaults=dict(plate=None, direction=20.0, particles=9000, life=None, speed=0.55, start=0.05, end=0.75,
                                     boost=1.25, seed=3))
def blow_away(ctx, p):
    """The person turns to dust and blows away on the wind, leaving the empty room. Use it as the last beat of a clip.
    A grainy front crosses the body in the wind direction. Pixels behind the front show the empty room; the dust is
    made of small soft dots that take the colour of the person and drift, curl and fade. At the end the frame is
    exactly the empty room.
    plate = path of an image of the empty background (default: the room with the person painted out, taken from the
    current frame on the first frame, so a grade applied by an earlier effect is kept; an image is cover-cropped to the frame); direction = wind angle in degrees (0 = to the right, 90 = up; the front starts on the side the wind comes
    from); particles = number of dust dots; life = seconds a dot lives (default 0.6 of the effect length);
    speed = wind speed in widths per second; start / end = share of the time when the front starts and finishes;
    boost = dust brightness; seed = changes the dust and the grain of the front. With an empty matte the frame is
    returned unchanged. The picture is exactly the empty room on the last rendered frame."""
    F, M = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; st = ctx.state; u = S.progress(ctx); Sz = min(W, H)
    if "_ba" not in st:
        if int((M > 0.5).sum()) < 50: return F.copy()                  # nobody in the picture: nothing to blow away
        st["_ba"] = _build(ctx, p)
    g = st["_ba"]
    plate = g["plate_file"] if g["plate_file"] is not None else S.clean_plate(ctx)
    if u >= 0.95: return np.array(plate, np.float32)
    # body: before its release time a pixel shows the live person, after it the empty room
    mg = feather(grow(M, 3), 1.2)
    gone = mg * np.clip((u - g["urel"]) / 0.012, 0, 1)
    res = F * (1 - gone[..., None]) + plate * gone[..., None]
    # dust (closed form in t)
    life = (0.6 * ctx.dur if p["life"] is None else p["life"]) * g["life"]
    t_rel = g["urel_p"] * ctx.dur; age = ctx.t - t_rel
    live = F[g["hy"].astype(np.int32), g["hx"].astype(np.int32)]
    if g["col"] is None: g["col"] = live.copy()
    g["col"] = np.where((age < 0)[:, None], live, g["col"])                              # colour of the live frame up to the release
    act = (age > 0) & (age < life)
    if act.any():
        a = (age[act] / life[act]).astype(np.float32); ag = age[act]; wx, wy = g["wind"]; sp = g["sp"][act] * p["speed"] * W
        d = sp * ag * (1 + 0.7 * a); amp = 0.045 * Sz * np.sqrt(a)
        x = g["hx"][act] + wx * d + amp * np.sin(2 * math.pi * g["f1"][act] * ag + g["ph1"][act])
        y = g["hy"][act] + wy * d + amp * np.cos(2 * math.pi * g["f2"][act] * ag + g["ph2"][act]) - 0.07 * Sz * ag
        col = np.clip(g["col"][act] * 1.08, 0, 1); al = np.clip(((1 - a) ** 1.3) * 0.95 * p["boost"], 0, 1)
        al = al * (1 - float(_smooth(u, 0.86, 0.95))); cl = g["cls"][act]; shrink = 1 - 0.55 * a
        hh, hw = H // 2, W // 2
        ix = np.rint(x / 2).astype(np.int64); iy = np.rint(y / 2).astype(np.int64)
        ok = (ix >= 0) & (ix < hw) & (iy >= 0) & (iy < hh); acc = np.zeros((3, hh, hw, 4), np.float32)
        for c, sg in enumerate((1.0, 2.2, 4.2)):
            k = ok & (cl == c)
            if not k.any(): continue
            sg = max(0.5, sg * Sz / 1080); norm = 2 * math.pi * sg * sg
            wgt = (al[k] * shrink[k] ** 2 * norm * (1.0, 0.9, 0.6)[c]).astype(np.float32); idx = iy[k] * hw + ix[k]
            buf = np.empty((hh, hw, 4), np.float32)
            for ch in range(3): buf[..., ch] = np.bincount(idx, weights=wgt * col[k][:, ch], minlength=hh * hw).reshape(hh, hw)
            buf[..., 3] = np.bincount(idx, weights=wgt, minlength=hh * hw).reshape(hh, hw)
            acc[c] = cv2.GaussianBlur(buf, (0, 0), sg)
        tot = acc.sum(0); Aa = np.clip(tot[..., 3], 0, 1)
        colr = tot[..., :3] / np.maximum(tot[..., 3:4], 1e-6)
        up = cv2.resize(np.dstack([colr, Aa]), (W, H), interpolation=cv2.INTER_LINEAR)
        res = res * (1 - up[..., 3:4]) + np.clip(up[..., :3], 0, 1) * up[..., 3:4]
    b = float(_smooth(u, 0.88, 0.95))
    if b > 0: res = res * (1 - b) + plate * b
    return res.astype(np.float32)
