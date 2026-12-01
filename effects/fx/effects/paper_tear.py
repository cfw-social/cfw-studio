import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import value_noise
from . import _scene as S


def _noise1d(n, seed, amp, octaves=4, base=5):
    """Smooth multi-octave 1-D noise in [-amp, amp] (n samples), plus a little fine jitter."""
    r = np.random.default_rng(seed); x = np.arange(n, dtype=np.float32) / max(1, n - 1); out = np.zeros(n, np.float32); a, tot = 1.0, 0.0
    for o in range(octaves + 2):
        k = base * 2 ** o; g = r.random(k + 2).astype(np.float32) * 2 - 1
        out += a * np.interp(x * k, np.arange(k + 2), g).astype(np.float32); tot += a; a *= 0.55
    return amp * out / tot


def _print(F, S_):
    """A faint half-tone print of the frame on paper: dark parts of the frame become soft grey dots."""
    H, W = F.shape[:2]; lum = cv2.GaussianBlur(F @ np.array([0.299, 0.587, 0.114], np.float32), (0, 0), 1.5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); k = 2 * math.pi / max(4.0, 0.011 * min(W, H)); r2 = math.sqrt(0.5)
    pat = 0.5 + 0.25 * (np.cos(k * (xx + yy) * r2) + np.cos(k * (xx - yy) * r2))
    ink = np.clip(((1 - lum) - pat - 0.04) * 5 + 0.5, 0, 1)
    return (S_ * (1 - 0.22 * ink[..., None])).astype(np.float32)


def _build(ctx, p):
    H, W = ctx.H, ctx.W; Sz = min(W, H)
    rough = (0.035 if p["roughness"] is None else p["roughness"]) * (W if p["roughness"] is None else 1.0)
    ew = (0.012 * W if p["edge_w"] is None else p["edge_w"] * W)
    y = np.arange(H, dtype=np.float32); seed = S.seed_int(p["seed"])
    line = p["x"] * W + math.tan(math.radians(p["lean"])) * (y - H / 2) + _noise1d(H, seed, rough) + _noise1d(H, seed + 1, 0.0035 * W, 3, 40)
    X = np.arange(W, dtype=np.float32)[None, :]; d = line[:, None] - X                       # > 0 on the left of the tear
    ml = np.clip(d + 1.5, 0, 1); mr = np.clip(-d + 0.5, 0, 1)
    grain = value_noise(H, W, 2.5, seed + 2, 2) - 0.5
    wl = ew * (0.55 + 0.9 * (_noise1d(H, seed + 3, 0.5, 3, 12) + 0.5)); wr = ew * (0.55 + 0.9 * (_noise1d(H, seed + 4, 0.5, 3, 12) + 0.5))
    rl = np.clip(1 - np.clip(d, 0, None) / np.maximum(wl[:, None], 1) + grain * 1.5, 0, 1) * (d >= 0)
    rr = np.clip(1 - np.clip(-d, 0, None) / np.maximum(wr[:, None], 1) - grain * 1.5, 0, 1) * (d < 0)
    ml = ml.astype(np.float32); mr = mr.astype(np.float32)
    g = dict(line=line, ml=ml, mr=mr, rl=rl.astype(np.float32), rr=rr.astype(np.float32), mode=None, img=None,
             gx=np.tile(np.arange(W, dtype=np.float32), (H, 1)), gy=np.tile(np.arange(H, dtype=np.float32)[:, None], (1, W)))
    sheet = p["sheet"]
    if sheet in ("auto", "frame", "paper"): g["mode"] = None                          # chosen per frame (see _mode)
    else: g["img"] = S.load_cover(sheet, W, H); g["mode"] = "image"
    return g


def _mode(ctx, p, g, u):
    """What gets torn. "auto" is re-decided on every frame until the tear starts to open (progress < 0.05), then locked,
    so an earlier effect that equals the source on its own first frame does not fool it."""
    if g["mode"] is not None: return g["mode"]
    if p["sheet"] != "auto": return p["sheet"]
    st = ctx.state
    if "_pt_mode" not in st or u < 0.05:
        st["_pt_mode"] = "frame" if float(np.abs(ctx.frame - ctx.src).mean()) > 0.01 else "paper"
    return st["_pt_mode"]


def _half(tex, X, Y, pivot, ang, tx, ty, d, sgn):
    """Move one half: rotate by ang (deg, CCW) about pivot, translate by (tx, ty); rows were pushed sideways by d(y) first."""
    M = cv2.getRotationMatrix2D(pivot, ang, 1.0); M[0, 2] += tx; M[1, 2] += ty
    Mi = cv2.invertAffineTransform(M)
    xs = Mi[0, 0] * X + Mi[0, 1] * Y + Mi[0, 2]; ys = Mi[1, 0] * X + Mi[1, 1] * Y + Mi[1, 2]
    yi = np.clip(np.rint(ys).astype(np.int32), 0, len(d) - 1)
    xs = xs - sgn * d[yi]                                                              # undo the sideways push of that row
    return cv2.remap(tex, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


@register("paper_tear", defaults=dict(sheet="auto", reveal="src", x=0.5, lean=6.0, roughness=None, edge_w=None, open_end=0.3,
                                      fall_from=0.28, spin=16.0, shadow=0.5, seed=7, mix_in=0.12))
def paper_tear(ctx, p):
    """The picture is a sheet of paper that tears down the middle. The tear opens from the top, the two halves swing
    apart, fall away, and the live clip is underneath. At the end you see the plain clip.
    sheet = what gets torn: "auto" (the frame if it differs from the source, else paper; re-decided on every frame until the
    tear starts to open, then locked; until then the plain frame is shown), "frame" (the current frame, for example a page made by another effect: set this
    when chaining, and make the page effect cover the tear's whole window), "paper" (a paper sheet with a faint printed copy of the frame) or the
    path of an image; reveal = "src" (the untouched clip) or a colour; x = where the tear runs (fraction of the width);
    lean = tilt of the tear in degrees; roughness = how ragged the edge is (pixels; default 0.035 of the width);
    edge_w = width of the pale torn fibre rim (fraction of the width; default 0.012); open_end = share of the time
    in which the tear opens; fall_from = share of the time when the halves start to fall; spin = degrees each half
    turns away; shadow = strength of the shadow the halves cast; seed = changes the torn edge; mix_in = short fade in
    (seconds) so a paper sheet does not pop in. The last rendered frame is the plain clip. An image path is cover-cropped
    to the frame; an unreadable file raises ValueError."""
    F, SRC = ctx.frame, ctx.src; H, W = ctx.H, ctx.W; st = ctx.state; u = S.progress(ctx)
    if "_pt" not in st: st["_pt"] = _build(ctx, p)
    g = st["_pt"]; mode = _mode(ctx, p, g, u)
    if mode == "frame": sheet = F
    elif mode == "image": sheet = g["img"]
    else:
        if p["sheet"] == "auto" and u < 0.05: return np.array(F, np.float32)     # choice still open: show the plain frame, not a guessed sheet
        sheet = _print(F, S.paper(H, W, tuple(round(float(v), 3) for v in S.rgbf(ctx, "paper"))))
    if isinstance(p["reveal"], str) and p["reveal"] == "src": under = SRC
    else: under = np.broadcast_to(np.array(S.rgbf(ctx, p["reveal"]), np.float32), (H, W, 3))
    # row-wise opening: every row opens a little after the tear front passes it
    yy = np.arange(H, dtype=np.float32) / max(1, H - 1); oe = max(1e-3, p["open_end"])
    a = np.clip((u - oe * 0.6 * yy) / (oe * 0.4), 0, 1); dmax = 0.06 * W
    d = (dmax * (1 - (1 - a) ** 3)).astype(np.float32)
    v = clamp((u - p["fall_from"]) / max(1e-3, 1 - p["fall_from"]))
    tau = np.clip(d / max(1.0, 0.004 * W), 0, 1)[:, None]
    light = np.minimum(1.0, 0.35 * np.array(S.rgbf(ctx, "paper"), np.float32) + 0.65)
    texs = []
    for m, r in ((g["ml"], g["rl"]), (g["mr"], g["rr"])):
        ra = (r * tau * 0.92)[..., None]; rgb = sheet * (1 - ra) + light * ra
        texs.append(np.dstack([rgb * m[..., None], m]))
    if v >= 1 - 1e-6 and u >= 1.0: return np.array(under, np.float32)
    e1, e2 = v * v, ease("out_quad", v)
    dyy = H + 0.3 * W
    halves = []
    for k, (sgn, pivot, tex) in enumerate(((-1, (0.0, float(H)), texs[0]), (1, (float(W), float(H)), texs[1]))):
        halves.append(_half(tex, g["gx"], g["gy"], pivot, -sgn * p["spin"] * e2, sgn * 0.62 * W * v ** 1.3, dyy * e1, d, sgn))
    # soft shadows of the halves on what is underneath (computed small, then scaled up)
    sh = p["shadow"] * ease("out_cubic", u / max(1e-3, p["open_end"])) * (1 - clamp((u - 0.85) / 0.15))
    res = np.array(under, np.float32)
    if sh > 1e-3:
        sw, shh = max(8, W // 4), max(8, H // 4); al = np.maximum(halves[0][..., 3], halves[1][..., 3])
        small = cv2.resize(al, (sw, shh), interpolation=cv2.INTER_AREA)
        M = np.float32([[1, 0, 0.007 * W / 4], [0, 1, 0.014 * W / 4]]); small = cv2.warpAffine(small, M, (sw, shh))
        small = cv2.GaussianBlur(small, (0, 0), max(1.0, 0.012 * min(W, H) / 4))
        s_ = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
        res = res * (1 - np.clip(s_ * sh, 0, 1) * 0.8)
    for h_ in halves: res = res * (1 - h_[..., 3:4]) + h_[..., :3]
    return res.astype(np.float32)
