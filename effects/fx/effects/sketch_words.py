import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import value_noise
from . import _scene as S

_REGION_PAD = 0.07      # padding around the word box, fraction of the frame height


def _ramp(u, a, b):
    """0..1 progress of u between a and b."""
    return clamp((u - a) / max(1e-6, b - a))


def _wipe(w, prog, soft):
    """Left-to-right reveal of width w (1 = drawn). prog 0..1; soft = feather width in px."""
    x = np.arange(w, dtype=np.float32)
    edge = -soft + prog * (w + soft)
    return np.clip((edge - x) / max(soft, 1.0), 0, 1)[None, :]


def _build_static(ctx, p):
    """Word mask and layout, cached once per frame size and text settings."""
    W, H = ctx.W, ctx.H; Sz = min(W, H)
    spr = S.text_sprite(p["text"], "serif-bold", int(Sz * 0.5), rgb=(1, 1, 1), cache=False)   # only the resized copy is kept
    sh, sw = spr.shape[:2]
    st_ = max(0.5, float(p["stretch"]))
    k = min(W * p["width"] / sw, H * p["max_h"] / (sh * st_))
    w, h = max(8, int(sw * k)), max(8, int(sh * k * st_))
    a = cv2.resize(spr[..., 3], (w, h), interpolation=cv2.INTER_AREA)
    cols, rows = np.nonzero(a.max(0) > 0.1)[0], np.nonzero(a.max(1) > 0.1)[0]
    if len(cols) and len(rows): a = a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    h, w = a.shape
    cx, cy = min(max(p["x"] * W, w / 2 + W * 0.02), W - w / 2 - W * 0.02) if w < W else W / 2, p["y"] * H
    cy = max(cy, h / 2 + H * (0.09 if p["kicker"] else 0.03))     # keep the word and its kicker inside the frame
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    pad = int(H * _REGION_PAD)
    rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
    rx1, ry1 = max(rx0 + 8, min(W, x0 + w + pad)), max(ry0 + 8, min(H, y0 + h + int(pad * 1.4)))
    mask = np.zeros((ry1 - ry0, rx1 - rx0), np.float32)
    oy, ox = y0 - ry0, x0 - rx0
    sy0, sx0 = max(0, -oy), max(0, -ox)
    ey, ex = min(h, mask.shape[0] - oy), min(w, mask.shape[1] - ox)
    if ey > sy0 and ex > sx0: mask[oy + sy0:oy + ey, ox + sx0:ox + ex] = a[sy0:ey, sx0:ex]
    return dict(mask=mask, box=(rx0, ry0, rx1, ry1), word=(x0, y0, x0 + w, y0 + h))


def _ruled(W, H, rgb):
    """A few faint ruled pencil lines across the sheet (RGBA, built once)."""
    Sz = min(W, H); L = np.zeros((H, W, 4), np.float32); L[..., :3] = rgb
    rng = np.random.default_rng(7); step = Sz * 0.075
    a = np.zeros((H, W), np.float32)
    for y in np.arange(step * 0.6, H, step):
        yy = y + rng.uniform(-1, 1) * Sz * 0.002
        tilt = rng.uniform(-1, 1) * Sz * 0.004
        cv2.line(a, (0, int(yy)), (W, int(yy + tilt)), 1.0, 1, cv2.LINE_AA)
    a = cv2.GaussianBlur(a, (0, 0), 0.6) * (0.5 + 0.5 * value_noise(H, W, Sz * 0.2, 3, 2))
    L[..., 3] = a * 0.16
    return L


def _variant(ctx, p, st, seed):
    """Everything that changes when the hand 'boils': wobbly outlines and hatching (region-sized arrays)."""
    mask = st["mask"]; h, w = mask.shape; Sz = min(ctx.W, ctx.H)
    amp = Sz * 0.0035 * p["wobble"]
    n1 = value_noise(h, w, Sz * 0.06, seed * 5 + 1, 2); n2 = value_noise(h, w, Sz * 0.06, seed * 5 + 2, 2)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    m1 = cv2.remap(mask, gx + (n1 - .5) * 2 * amp, gy + (n2 - .5) * 2 * amp, cv2.INTER_LINEAR, borderValue=0)
    n3 = value_noise(h, w, Sz * 0.05, seed * 5 + 3, 2); n4 = value_noise(h, w, Sz * 0.05, seed * 5 + 4, 2)
    m2 = cv2.remap(mask, gx + (n3 - .5) * 2 * amp * 1.4 + amp * .5, gy + (n4 - .5) * 2 * amp * 1.4 - amp * .5, cv2.INTER_LINEAR, borderValue=0)
    r = max(1, int(round(Sz * 0.0026 * p["line"])))
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    def outline(m):
        g = cv2.morphologyEx((m > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, kern).astype(np.float32)
        return cv2.GaussianBlur(g, (0, 0), max(0.5, Sz * 0.0007))
    grain = value_noise(h, w, 2.5, seed * 5 + 5, 2)
    pencil = np.clip(outline(m1) * (0.6 + 0.6 * grain) + 0.55 * outline(m2) * (0.4 + 0.6 * grain), 0, 1)
    # hatching: a dense, rough pencil scribble: two passes at slightly different angles, close uneven lines with gaps
    inner = cv2.erode(m1, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    def hatch_pass(deg, gap, k, weight):
        ang = np.deg2rad(deg); sp = max(2.2, Sz * 0.0085 * p["hatch_gap"] * gap)
        d = gx * np.cos(ang) + gy * np.sin(ang)
        d = d + (value_noise(h, w, Sz * 0.09, seed * 11 + k, 2) - .5) * sp * 1.2 + float(np.random.default_rng(seed * 3 + k).uniform(0, sp))
        v = (d / sp) % 1.0
        th = 0.30 + 0.55 * value_noise(h, w, Sz * 0.07, seed * 11 + k + 1, 2)                 # uneven line weight
        ln = np.clip((th * .5 - np.abs(v - .5)) / (1.1 / sp) + .5, 0, 1)
        brk = np.clip((value_noise(h, w, Sz * 0.05, seed * 11 + k + 2, 2) - 0.34) * 9, 0, 1)  # small gaps, rough stroke ends
        return ln * brk * weight
    hatch = np.maximum(hatch_pass(p["hatch_angle"], 1.0, 1, 1.0), hatch_pass(p["hatch_angle"] - 17.0, 1.35, 4, 0.85))
    hatch = hatch * np.clip(inner * 1.6, 0, 1) * (0.55 + 0.5 * value_noise(h, w, 2.0, seed * 11 + 9, 2))
    return dict(pencil=pencil.astype(np.float32), hatch=np.clip(hatch, 0, 1).astype(np.float32))


def _underline(ctx, st, line_w):
    """Swoosh under the word as a region-sized alpha, drawn once (the reveal is a wipe)."""
    rx0, ry0, rx1, ry1 = st["box"]; x0, y0, x1, y1 = st["word"]; Sz = min(ctx.W, ctx.H)
    ss = 3; h, w = ry1 - ry0, rx1 - rx0
    canvas = np.zeros((h * ss, w * ss), np.uint8)
    s = np.linspace(0, 1, 60)
    yb = (y1 - ry0) + Sz * 0.018
    xs = (x0 - rx0) + (x1 - x0) * (-0.01 + 1.02 * s)
    ys = yb + np.sin(s * np.pi) * Sz * 0.012 - s * Sz * 0.012 + np.sin(s * 9) * Sz * 0.0015
    tw = Sz * 0.0085 * line_w * (0.45 + 0.8 * np.sin(np.pi * np.clip(s * 1.05, 0, 1)) ** 0.6)
    top = np.stack([xs, ys - tw / 2], 1); bot = np.stack([xs, ys + tw / 2], 1)[::-1]
    cv2.fillPoly(canvas, [(np.concatenate([top, bot]) * ss).astype(np.int32)], 255, cv2.LINE_AA)
    a = cv2.resize(canvas, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    return a * (0.7 + 0.3 * value_noise(h, w, 2.0, 11, 2))


def _guides(ctx, st):
    """Faint pencil construction lines at the top, x-height and baseline of the word (region alpha)."""
    rx0, ry0, rx1, ry1 = st["box"]; x0, y0, x1, y1 = st["word"]; Sz = min(ctx.W, ctx.H)
    h, w = ry1 - ry0, rx1 - rx0; a = np.zeros((h, w), np.float32)
    ys = [y0 - ry0, y0 - ry0 + (y1 - y0) * 0.30, y1 - ry0]
    for k, y in enumerate(ys):
        cv2.line(a, (int(max(0, x0 - rx0 - Sz * 0.05)), int(y)), (int(min(w - 1, x1 - rx0 + Sz * 0.05)), int(y + (k - 1) * Sz * 0.002)), 1.0, 1, cv2.LINE_AA)
    return cv2.GaussianBlur(a, (0, 0), 0.5) * 0.55


@register("sketch_words", defaults=dict(text="words", kicker="sketch", x=0.5, y=0.16, width=0.85, max_h=0.3, stretch=1.25, boil=3,
                                        ink="hot", pencil="outline", accent="accent", paper="paper",
                                        hatch_angle=55.0, hatch_gap=1.0, wobble=1.0, line=1.0,
                                        outline_span=(0.0, 0.35), hatch_span=(0.25, 0.7), underline_span=(0.6, 0.8),
                                        fade_in=0.08, fade_out=0.08, shadow=0.35, seed=0))
def sketch_words(ctx, p):
    """The room turns into a sheet of paper and one big word is drawn by hand behind the subject.
    First the letter outlines appear as thin pencil lines, then diagonal pencil hatching fills the letters, then a quick
    underline swoosh is drawn. Everything is revealed left to right. The lines re-wobble every few frames, like a hand
    drawing on film.
    text: the word. x: word centre, fraction of width (0.5 = middle; the word stays inside the frame). kicker: small handwritten note above-left (empty string = none). y: word centre, fraction of height (use a smaller number when the head sits high in the frame).
    stretch: makes the letters taller (1 = normal).
    width: word width, fraction of frame width. max_h: tallest the word may get, fraction of height.
    boil: frames between wobble changes (3 = shimmer; large = steady). wobble: how shaky the lines are.
    ink: hatching colour (drawn a little darker, like soft pencil pressed hard). pencil: outline and guide line colour. accent: underline colour. paper: sheet colour.
    hatch_angle: degrees of the first hatch pass (a second, looser pass runs 17 degrees off it). hatch_gap: spacing multiplier. line: line weight multiplier.
    outline_span / hatch_span / underline_span: (start, end) as fractions of the effect length.
    fade_in / fade_out: fraction of the effect length for the cut to paper and back (0 = no fade); the fade-out ends exactly on the last rendered frame. An empty text returns the frame unchanged.
    shadow: strength of the soft shadow the subject casts on the paper. seed: changes the paper and the hand."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; Sz = min(W, H); st = ctx.state; u = S.progress(ctx)
    if not str(p["text"]).strip(): return F.copy()                  # no word to draw
    key = (W, H, p["text"], p["x"], p["y"], p["width"], p["max_h"], p["stretch"], p["line"])
    if st.get("_sw_key") != key:
        st.clear(); st["_sw"] = _build_static(ctx, p); st["_sw_key"] = key
        st["_sw_under"] = _underline(ctx, st["_sw"], p["line"]); st["_sw_guides"] = _guides(ctx, st["_sw"]); st["_sw_vars"] = {}
    s = st["_sw"]; rx0, ry0, rx1, ry1 = s["box"]; rw = rx1 - rx0
    paper_rgb = tuple(round(v, 3) for v in S.rgbf(ctx, p["paper"]))
    ink, pen, acc = (np.array(S.rgbf(ctx, p[k]), np.float32) for k in ("ink", "pencil", "accent"))
    bg = np.array(S.paper(H, W, paper_rgb, S.seed_int(p["seed"])))
    ck = ("_sw_ruled", tuple(np.round(pen, 3)))
    if ck not in st: st[ck] = _ruled(W, H, pen)
    R = st[ck]; bg = bg * (1 - R[..., 3:4]) + R[..., :3] * R[..., 3:4]
    # hand boil: re-seed every `boil` frames (frame number comes from t, so a still matches a full run)
    bi = int(round(ctx.t * ctx.fps)) // max(1, int(p["boil"])) + S.seed_int(p["seed"]) * 101
    vs = st["_sw_vars"]
    if bi not in vs:
        if len(vs) > 3: vs.clear()
        vs[bi] = _variant(ctx, p, s, bi)
    v = vs[bi]; soft = Sz * 0.12
    po = ease("in_out_sine", _ramp(u, *p["outline_span"]))
    ph = ease("in_out_sine", _ramp(u, *p["hatch_span"]))
    pu = ease("out_cubic", _ramp(u, *p["underline_span"]))
    reg = bg[ry0:ry1, rx0:rx1].copy()
    def ink_on(region, a, rgb, amt):
        a = np.clip(a * amt, 0, 1)[..., None]
        return region * (1 - a) + rgb * a
    reg = ink_on(reg, st["_sw_guides"] * _wipe(rw, po, soft), pen, 0.7)
    reg = ink_on(reg, v["hatch"] * _wipe(rw, ph, soft), ink * 0.72, 0.95)
    reg = ink_on(reg, v["pencil"] * _wipe(rw, po, soft), pen * 0.8 + ink * 0.2, 0.9)
    reg = ink_on(reg, st["_sw_under"] * _wipe(rw, pu, soft * 0.6), acc, 0.95)
    bg[ry0:ry1, rx0:rx1] = reg
    if p["kicker"]:
        ka = ease("out_cubic", _ramp(u, p["outline_span"][0], p["outline_span"][0] + 0.15))
        if ka > 0:
            spr = S.text_sprite(p["kicker"], "hand", int(Sz * 0.11), rgb=tuple(pen))
            bg = S.put(bg, spr, max(spr.shape[1] / 2 + W * 0.015, s["word"][0] + spr.shape[1] * 0.3), max(spr.shape[0] / 2, s["word"][1] - spr.shape[0] * 0.2), 1.0, 4.0, 0.62 * ka)
    # paper fades in over the room; the subject stays on top with a soft shadow
    fi = ease("out_cubic", u / p["fade_in"]) if p["fade_in"] > 0 else 1.0
    fo = ease("out_cubic", (1 - u) / p["fade_out"]) if p["fade_out"] > 0 else 1.0
    a = min(fi, fo)
    small = cv2.resize(m, (max(8, W // 4), max(8, H // 4)), interpolation=cv2.INTER_AREA)
    dy, dx = max(1, int(H * 0.006)), max(1, int(W * 0.004))
    small = np.roll(np.roll(small, dy, 0), -dx, 1); small[:dy] = 0; small[:, -dx:] = 0       # shift down-left, nothing wraps round
    sh = cv2.resize(cv2.GaussianBlur(small, (0, 0), max(1.0, Sz * 0.012 / 4)), (W, H), interpolation=cv2.INTER_LINEAR)
    sheet = bg * (1 - np.clip(sh * p["shadow"], 0, 1)[..., None] * (1 - m[..., None]))
    sheet = sheet * (1 - m[..., None]) + F * m[..., None]
    return (F * (1 - a) + sheet * a).astype(np.float32)
