import numpy as np, cv2
from ..core import register
from ..anim import ease, lerp
from . import _scene as S


def _lines(ctx, p, cx, cy, seed):
    """Speed-line field, 1 = white ground, 0 = black wedge. Wedges point at (cx, cy); the middle stays empty."""
    W, H = ctx.W, ctx.H; Sz = min(W, H); sc = 2 if min(W, H) >= 400 else 1
    w, h = max(8, W // sc), max(8, H // sc)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xx * sc - cx, yy * sc - cy
    ang = np.arctan2(dy, dx) / (2 * np.pi) + 0.5
    r = np.sqrt(dx * dx + dy * dy)
    n = int(p["lines"])
    if n < 1: return np.ones((H, W), np.float32)
    rng = np.random.default_rng(seed)
    pos = ang * n; idx = np.floor(pos).astype(np.int32) % n; fr = pos - np.floor(pos)
    width = rng.uniform(0.08, 0.95, n).astype(np.float32) ** 3.0        # random angular width per wedge (mostly thin)
    start = (p["burst"] + rng.uniform(0.0, 0.14, n).astype(np.float32)) * Sz    # inner tip: empty burst around the subject
    centre = rng.uniform(0.35, 0.65, n).astype(np.float32)
    hit = (np.abs(fr - centre[idx]) < width[idx] * 0.5) & (r > start[idx])
    # a few extra short stubs fill the gaps so the burst is not too regular
    hit |= (np.abs(fr - 0.5) < 0.05) & (r > start[idx] * 1.5) & (rng.random(n)[idx] > 0.55)
    v = (~hit).astype(np.float32)
    if sc > 1: v = cv2.resize(v, (W, H), interpolation=cv2.INTER_LINEAR)
    return v


def _ink(F, Sz, m=None, hatch=True):
    """Hard two-tone ink from luminance: 1 = paper white, 0 = black. Midtones (a second, lighter threshold) are a coarse line hatch."""
    g = F @ np.array([0.299, 0.587, 0.114], np.float32)
    if m is not None and (m > 0.5).sum() > 200:         # stretch the subject's own tones so a darker face still has light and dark
        lo, hi = np.percentile(g[m > 0.5], [5, 95]); g = np.clip((g - lo) / max(hi - lo, 1e-3), 0, 1) * 0.85 + 0.05
    gb = cv2.GaussianBlur(g, (0, 0), max(0.8, Sz * 0.003))
    loc = cv2.GaussianBlur(g, (0, 0), max(2.0, Sz * 0.03))
    black = ((gb < loc * 0.95 - 0.012) | (gb < 0.17)) & (gb < 0.8)
    k = int(max(3, Sz * 0.006)) | 1
    v = cv2.medianBlur((~black).astype(np.uint8) * 255, k).astype(np.float32) / 255
    if hatch:
        mid = ((gb < loc * 1.0 - 0.004) & (gb < 0.5)).astype(np.uint8)
        mid = cv2.medianBlur(mid * 255, k).astype(np.float32) / 255
        H, W = g.shape; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        per = max(4.0, Sz * 0.013); lines = (((xx + yy) / per) % 1.0 < 0.42).astype(np.float32)
        v = np.minimum(v, 1 - mid * lines)
    return cv2.GaussianBlur(v, (0, 0), max(0.6, Sz * 0.0015))


MAX_HZ = 3.0


def _rates(p, fps):
    """(flash_hz, line_hz) from the params: seconds-based, legacy frame counts converted, capped at 3 per second unless allowed."""
    fh = float(p.get("flash_hz", 0.0)); lh = float(p.get("line_hz", 0.0))
    if "flash_every" in p: fh = fps / int(p["flash_every"]) if int(p["flash_every"]) > 0 else 0.0
    if "line_every" in p: lh = fps / int(p["line_every"]) if int(p["line_every"]) > 0 else 0.0
    if p.get("allow_fast_flash") is not True: fh, lh = min(fh, MAX_HZ), min(lh, MAX_HZ)       # only the boolean True lifts the cap, not "false" or 1
    return max(0.0, fh), max(0.0, lh)


@register("impact_frame", defaults=dict(text="IMPACT", text_y=0.8, text_w=0.92, lines=170, burst=0.36, zoom=1.5, flash_hz=2.0,
                                        line_hz=3.0, punch=1.08, punch_span=0.2, shake=0.006,
                                        white="paper", black="ink", edge=1.0, seed=0))
def impact_frame(ctx, p):
    """A comic-book impact frame in two palette colours: a light one (the paper role) and a dark one (the ink role).
    The subject becomes hard two-tone ink with a dark edge line. The background becomes a burst of dark speed lines that
    all point at the head and chest, with an empty ring around the subject. One big word sits across the lower third,
    overlapping the subject. The picture is punched in on the face (zoom) so the head fills the upper half; midtones
    in the face are drawn as a coarse line hatch. The whole frame flips light and dark a couple of times a second, like a slow strobe (see flash safety). At the start the
    frame punches in and shakes a little.
    zoom: scale of the picture about the head for the whole effect (1 = none). text: the big word (capitals work best). text_y: centre of the word, fraction of height. text_w: word width, fraction
    of frame width. lines: number of speed-line slots (thin wedges). burst: radius of the empty ring, fraction of the short side.
    flash_hz: light/dark flips per second (0 = no strobe), default 2.0. line_hz: new speed-line patterns per second, default 3.0.
    Flash safety: a strobe can trigger seizures in people with photosensitive epilepsy, and the accepted limit is
    three flashes per second. Both rates are therefore timed in seconds (not frames, so 30 and 60 fps behave the same)
    and capped at 3.0 per second, unless the caller passes allow_fast_flash: true (the boolean; "true", "false" or 1 do not lift it). The old flash_every / line_every
    (frames) are still read if present, converted to a rate and capped the same way.
    punch: start scale of the punch-in (1 = none). punch_span: fraction of the effect length it takes. shake: shake size,
    fraction of the short side. white / black: the light and the dark colour, the only two colours drawn (default: the paper and ink palette roles; a hex, another role or RGB also works). edge: edge line weight.
    seed: changes the speed lines. allow_fast_flash: lift the 3 per second cap (default false)."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; Sz = min(W, H); st = ctx.state
    frame_no = int(round(ctx.t * ctx.fps))
    hx, hy, hw, hh = S.head(ctx)
    z = max(1.0, float(p["zoom"]))
    if z > 1.0005:                                     # punched in on the face for the whole effect: head large, in the upper half
        tx = W / 2 + (hx - W / 2) * 0.3; ty = H * 0.34
        M = np.float32([[z, 0, tx - z * hx], [0, z, ty - z * hy]])
        F = cv2.warpAffine(F, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        m = cv2.warpAffine(m, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        hx, hy, hh = tx, ty, hh * z
    cx, cy = hx, hy + hh * 0.9
    flash_hz, line_hz = _rates(p, ctx.fps)
    seed = int(np.floor(ctx.t * line_hz + 1e-6)) * 7 + S.seed_int(p["seed"]) * 1009
    lines = _lines(ctx, p, cx, cy, seed)
    ink = _ink(F, Sz, m)
    b = (m > 0.5).astype(np.uint8)
    r = max(1, int(round(Sz * 0.006 * p["edge"])))
    ring = cv2.dilate(b, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32)
    ring = cv2.GaussianBlur(ring, (0, 0), max(0.5, Sz * 0.0012))
    mm = np.clip((m - 0.35) * 3.0, 0, 1)
    v = lines * (1 - mm) + ink * mm
    v = np.where(ring > 0.5, np.minimum(v, np.where(mm > 0.5, v, 0.0)), v)       # dark outline just outside the matte
    # the word
    key = ("_if_text", W, H, p["text"], p["text_w"])
    if key not in st:
        size = int(Sz * 0.5); stroke = max(2, int(Sz * 0.012))
        spr = S.text_sprite(p["text"], "sans-black", size, rgb=(1, 1, 1), stroke=stroke, stroke_rgb=(0, 0, 0), cache=False)   # only the resized copy is kept
        k = min(W * p["text_w"] / spr.shape[1], 1.0 * H * 0.3 / spr.shape[0] * 1.6)
        spr = cv2.resize(spr, (max(8, int(spr.shape[1] * k)), max(8, int(spr.shape[0] * k))), interpolation=cv2.INTER_AREA)
        st[key] = spr
    spr = st[key]; sh, sw = spr.shape[:2]
    x0, y0 = int(round(W / 2 - sw / 2)), int(round(p["text_y"] * H - sh / 2))
    a = spr[..., 3]; val = spr[..., 0]               # white fill = 1, black stroke = 0
    ys0, xs0 = max(0, y0), max(0, x0); ys1, xs1 = min(H, y0 + sh), min(W, x0 + sw)
    if ys1 > ys0 and xs1 > xs0:
        aa = a[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]; vv = val[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
        v[ys0:ys1, xs0:xs1] = v[ys0:ys1, xs0:xs1] * (1 - aa) + vv * aa
    # punch-in and shake on the whole picture
    pu = ease("out_cubic", S.progress(ctx) / max(1e-6, p["punch_span"])) if p["punch"] != 1 and p["punch_span"] > 0 else 1.0
    k = lerp(p["punch"], 1.0, pu)
    if k > 1.0005 or (pu < 1 and p["shake"] > 0):
        rng = np.random.default_rng(frame_no + 17); amp = p["shake"] * Sz * (1 - pu)
        sx, sy = (rng.uniform(-amp, amp), rng.uniform(-amp, amp)) if amp > 0 else (0.0, 0.0)
        M = np.float32([[k, 0, W / 2 - k * W / 2 + sx], [0, k, H / 2 - k * H / 2 + sy]])
        v = cv2.warpAffine(v, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        v = np.clip((v - 0.5) * 2.6 + 0.5, 0, 1)                     # keep the two tones crisp after the warp
    v = np.clip((v - 0.5) * 1.6 + 0.5, 0, 1)
    if flash_hz > 0 and int(np.floor(ctx.t * flash_hz + 1e-6)) % 2 == 1: v = 1 - v
    white = np.array(S.rgbf(ctx, p["white"]), np.float32); black = np.array(S.rgbf(ctx, p["black"]), np.float32)
    return (black + (white - black) * v[..., None]).astype(np.float32)
