import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import shadow as mk_shadow
from ._scene import head, paper, text_sprite, rgbf, progress

_TAU = 2 * math.pi


def _stamp(A, spr_a, cx, cy, deg):
    """Max-blend a rotated alpha sprite into the alpha map A, centred at (cx, cy); deg turns it clockwise."""
    h, w = spr_a.shape[:2]; d = int(math.hypot(w, h)) + 4
    M = cv2.getRotationMatrix2D((w / 2, h / 2), -deg, 1.0); M[0, 2] += d / 2 - w / 2; M[1, 2] += d / 2 - h / 2
    r = cv2.warpAffine(spr_a, M, (d, d), flags=cv2.INTER_LINEAR)
    x0, y0 = int(round(cx - d / 2)), int(round(cy - d / 2)); H, W = A.shape
    a0, b0, a1, b1 = max(0, x0), max(0, y0), min(W, x0 + d), min(H, y0 + d)
    if a1 > a0 and b1 > b0:
        sl = A[b0:b1, a0:a1]; np.maximum(sl, r[b0 - y0:b1 - y0, a0 - x0:a1 - x0], out=sl)


def _dial(R, word):
    """Alpha map (float32, 2R+pad square) of the dial: rings, minute ticks, spokes, numerals, words. Hub at the centre."""
    pad = int(R * 0.06); D = int(2 * R + 2 * pad) | 1; c = D // 2; ss = 2
    big = np.zeros((D * ss, D * ss), np.uint8); C = (c * ss, c * ss); lw = max(ss, int(round(R * 0.0028 * ss)))
    cv2.circle(big, C, int(R * ss), 255, lw * 2, cv2.LINE_AA)
    cv2.circle(big, C, int(R * 0.925 * ss), 255, lw, cv2.LINE_AA)
    for m in range(60):
        a = m / 60 * _TAU; long = m % 5 == 0; r0 = R * (0.925 if long else 0.945); r1 = R * (0.995 if long else 0.975)
        p0 = (int(C[0] + math.sin(a) * r0 * ss), int(C[1] - math.cos(a) * r0 * ss)); p1 = (int(C[0] + math.sin(a) * r1 * ss), int(C[1] - math.cos(a) * r1 * ss))
        cv2.line(big, p0, p1, 255, lw * (2 if long else 1), cv2.LINE_AA)
    for h in range(12):                                            # spokes end just inside the numerals
        a = h / 12 * _TAU
        p0 = (int(C[0] + math.sin(a) * R * 0.1 * ss), int(C[1] - math.cos(a) * R * 0.1 * ss))
        p1 = (int(C[0] + math.sin(a) * R * 0.76 * ss), int(C[1] - math.cos(a) * R * 0.76 * ss))
        cv2.line(big, p0, p1, 255, lw, cv2.LINE_AA)
    cv2.circle(big, C, int(R * 0.025 * ss), 255, -1, cv2.LINE_AA)
    A = cv2.resize(big, (D, D), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    fs = max(9, int(R * 0.105))
    for h in range(1, 13):                                         # numerals stay upright in the dial, 12 at the top
        a = h / 12 * _TAU; g = text_sprite(str(h), "serif", fs, (1, 1, 1))[..., 3]
        _stamp(A, g, c + math.sin(a) * R * 0.845, c - math.cos(a) * R * 0.845, 0)
    if word:
        g = text_sprite(word, "serif-italic", max(9, int(R * 0.095)), (1, 1, 1))[..., 3]
        for h in range(12):                                        # one word per sector, laid along the middle of the sector
            a = (h + 0.5) / 12 * _TAU; deg = math.degrees(a) - 90   # text runs outward along the spoke direction
            if math.sin(a) < 0: deg += 180                          # keep it readable on the left half
            _stamp(A, g, c + math.sin(a) * R * 0.56, c - math.cos(a) * R * 0.56, deg)
    return A


def _fit_radius(R, hx, hy, W, H, keep=0.75):
    """Shrink R (in steps) until at least `keep` of the outer ring lies inside the frame, never below 25% of the first R."""
    a = np.linspace(0, _TAU, 120, endpoint=False); r = float(R); floor = R * 0.25
    while r > floor:
        x, y = hx + np.sin(a) * r, hy - np.cos(a) * r
        if np.mean((x >= 0) & (x < W) & (y >= 0) & (y < H)) >= keep: break
        r *= 0.95
    if r >= R: return int(R)                                       # untouched: keep the exact size
    return int(r // 16 * 16) if r >= 64 else int(max(40, r))      # shrunk: stepped (down) so the cached dial is not rebuilt every frame


def _angles(H, W, cx, cy):
    """Clockwise angle from 12 o'clock for every pixel, 0..2pi.

    The direction (sin, cos) is interpolated from a half-size grid and the angle is taken after upsampling. Upsampling
    the angle itself would blend 2pi with 0 across the line straight up from the hub and leave a one-pixel seam there."""
    h2, w2 = (H + 1) // 2, (W + 1) // 2
    yy = (np.arange(h2, dtype=np.float32) * 2 + 0.5 - cy)[:, None]; xx = (np.arange(w2, dtype=np.float32) * 2 + 0.5 - cx)[None, :]      # centre of each 2 x 2 block
    r = np.maximum(np.hypot(xx, yy), 1e-6)
    s = cv2.resize(xx / r + 0 * yy, (W, H), interpolation=cv2.INTER_LINEAR); c = cv2.resize(-yy / r + 0 * xx, (W, H), interpolation=cv2.INTER_LINEAR)
    a = np.arctan2(s, c)
    return np.where(a < 0, a + _TAU, a).astype(np.float32)


@register("day_dial", defaults=dict(word="day", paper="paper", ink="outline", hand="accent", radius=0.44, speed=14.0,
                                    hand_width=0.006, shadow=0.35, intro=0.35, outro=0.2, wedge=4.0))
def day_dial(ctx, p):
    """The room turns into a printed clock face on cream paper with the subject's head as the hub.
    A clock wipe sweeps clockwise from 12 o'clock around the head and turns the room into paper plus a dial: two rings
    with minute ticks, numerals 1-12, a spoke to each numeral and `word` in italic in every sector. The leading edge of
    the wipe is a thin dark wedge, a long tapering clock hand (`wedge` = its angle in degrees). The whole dial turns slowly (`speed` degrees per second) behind the
    subject, who stays in full colour with a soft shadow on the paper. A thin hand points to 12.
    paper = paper colour (default "paper"), ink = line and text colour (default "outline"), hand = hand colour (default
    "accent"); each is a role name, #rrggbb or RGB. speed = turn speed in degrees per second (default 14). hand_width =
    thickness of the thin hand as a fraction of the shorter frame side (default 0.006). shadow = strength of the subject's
    shadow on the paper, 0 to 1 (default 0.35). wedge defaults to 4 degrees; 0 turns the dark wedge off.
    radius = dial radius as a fraction of the shorter frame side (default 0.44, which shows the whole ring around a head-and-shoulders shot; if the hub sits so near an edge that less than three quarters of the ring would be in frame, the dial shrinks to fit). word = text in each sector (default "day"; "" for none).
    intro and outro = fractions of the effect for the wipe in and the wipe out (a second lap, which restores the room);
    defaults 0.35 and 0.2. The last rendered frame is the plain room again."""
    F, M = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; st = ctx.state; S = min(W, H)
    hx, hy, _, _ = head(ctx); R = _fit_radius(int(max(40, p["radius"] * S)), hx, hy, W, H)
    I, O = float(p["intro"]), float(p["outro"])
    u = progress(ctx)
    wipe_in = 1.0 if I <= 0 else ease("in_out_cubic", clamp(u / I))
    wipe_out = 0.0 if O <= 0 else ease("in_out_cubic", clamp((u - (1 - O)) / O))
    if wipe_in <= 0 or wipe_out >= 1: return np.array(F, np.float32)             # before the wipe, or the wipe-out has restored the room
    ink = np.array(rgbf(ctx, p["ink"]), np.float32); hand = np.array(rgbf(ctx, p["hand"]), np.float32)
    pc = rgbf(ctx, p["paper"]); key = ("_dial", R, p["word"], ctx.palette.get("name"))
    if key not in st: st[key] = _dial(R, p["word"])
    A = st[key]; D = A.shape[0]
    base = np.array(paper(H, W, tuple(float(x) for x in pc)), np.float32)
    ang = -float(p["speed"]) * ctx.t                                 # clockwise turn
    Mx = cv2.getRotationMatrix2D((D / 2, D / 2), ang, 1.0); Mx[0, 2] += hx - D / 2; Mx[1, 2] += hy - D / 2
    a = cv2.warpAffine(A, Mx, (W, H), flags=cv2.INTER_LINEAR)[..., None] * 0.92
    scene = base * (1 - a) + ink * a
    hand_w = max(1, int(round(S * p["hand_width"])))             # thin hand from the hub up to 12 o'clock
    hand_a = np.zeros((H, W), np.float32)
    cv2.line(hand_a, (int(round(hx)), int(round(hy))), (int(round(hx)), int(round(hy - R * 0.985))), 1.0, hand_w, cv2.LINE_AA)
    scene = scene * (1 - hand_a[..., None]) + hand * hand_a[..., None]
    sh = mk_shadow(M, int(S * 0.012), int(S * 0.02), max(2, int(S * 0.02)), p["shadow"])[..., None]
    scene = scene * (1 - sh)
    m = M[..., None]
    if wipe_in >= 1 and wipe_out <= 0: return np.clip(scene * (1 - m) + F * m, 0, 1).astype(np.float32)   # subject stays in front, full colour
    th = _angles(H, W, hx, hy); wd = max(math.radians(float(p["wedge"])), 1e-4); soft = math.radians(1.2)
    if wipe_out > 0: edge = wipe_out * _TAU; w = np.clip((th - edge) / soft + 0.5, 0, 1)   # paper where angle is past the edge
    else: edge = wipe_in * _TAU; w = np.clip((edge - th) / soft + 0.5, 0, 1)                # paper where the hand has passed
    out = F * (1 - w[..., None]) + scene * w[..., None]
    prog = wipe_out if wipe_out > 0 else wipe_in
    if 0 < prog < 1 and float(p["wedge"]) > 0:                                                 # dark wedge at the leading edge, behind the subject
        dist = (edge - th) if wipe_out <= 0 else (th - edge)          # angle behind the edge in the sweep direction
        wedge = np.clip(1 - dist / wd, 0, 1) ** 0.6 * (dist > -1e-6)        # sharp leading edge, thin tail: a long tapering hand
        out = out * (1 - wedge[..., None] * 0.92) + ink * wedge[..., None] * 0.92
    return np.clip(out * (1 - m) + F * m, 0, 1).astype(np.float32)
