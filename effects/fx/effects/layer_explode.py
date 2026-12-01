import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from .. import text as _T
from . import _scene as S


def _plates_default():
    return [{"label": "TYPE", "text": "layer\nexplode", "pos": [0.08, 0.07], "size": 0.15}]


def _wave(W, H, t, rgb_a, rgb_b, seed, n=46):
    """Waveform plate (premultiplied RGBA): seeded bars near the bottom; first part in rgb_a, last part in rgb_b."""
    r = np.random.default_rng(seed); amp = 0.3 + 0.7 * r.random(n); ph = r.random(n)
    shape = 0.35 + 0.65 * np.abs(np.sin(np.linspace(0.3, 3.1 * math.pi, n) + 1.2 * r.random()))
    tex = np.zeros((H, W, 4), np.float32); x0, x1 = 0.10 * W, 0.90 * W; pitch = (x1 - x0) / n
    bw = max(2, int(0.55 * pitch)); cy = 0.845 * H; hmax = 0.085 * H
    for i in range(n):
        h = hmax * amp[i] * shape[i] * (0.82 + 0.18 * math.sin(2 * math.pi * (0.9 * t + ph[i])))
        h = max(h, 0.006 * H); x = int(x0 + (i + 0.5) * pitch - bw / 2); col = rgb_a if i < 0.56 * n else rgb_b
        cv2.rectangle(tex, (x, int(cy - h)), (x + bw, int(cy + h)), (*col, 1.0), -1)
    tex[..., :3] *= tex[..., 3:4]
    return tex


def _quad(W, H, s, yaw, pitch, Z, f, cx, cy):
    """Project the four corners of a W x H sheet at depth Z (positive = away from the camera) to screen pixels."""
    ca, sa, cb, sb = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch); out = []
    for X, Y in ((-W / 2, -H / 2), (W / 2, -H / 2), (W / 2, H / 2), (-W / 2, H / 2)):
        X, Y, Zz = X * s, Y * s, Z * s
        X1 = X * ca + Zz * sa; Z1 = -X * sa + Zz * ca
        Y2 = Y * cb - Z1 * sb; Z2 = Y * sb + Z1 * cb
        k = f / (f + Z2); out.append((cx + X1 * k, cy + Y2 * k))
    return np.float32(out)


def _paste(canvas, tex, quad):
    """Warp a premultiplied RGBA texture onto the quad and composite it over the canvas (premultiplied RGBA, in place)."""
    H, W = canvas.shape[:2]; h, w = tex.shape[:2]
    x0, y0 = int(max(0, math.floor(quad[:, 0].min()) - 1)), int(max(0, math.floor(quad[:, 1].min()) - 1))
    x1, y1 = int(min(W, math.ceil(quad[:, 0].max()) + 2)), int(min(H, math.ceil(quad[:, 1].max()) + 2))
    if x1 <= x0 or y1 <= y0: return
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), quad - np.float32([x0, y0]))
    L = cv2.warpPerspective(tex, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    c = canvas[y0:y1, x0:x1]; c[:] = c * (1 - L[..., 3:4]) + L


@register("layer_explode", defaults=dict(scale=0.62, yaw=-32.0, pitch=8.0, gap=0.3, plates=None, sound=True, labels=True,
                                         outline="text", plate_color="text", wave_colors=("text", "hot"), bg_dark=0.45,
                                         tip_end=0.25, spread=(0.2, 0.5), collapse=0.78, seed=5,
                                         room_label="ROOM", you_label="YOU", sound_label="SOUND"))
def layer_explode(ctx, p):
    """The flat picture tips into 3D and comes apart into its layers, like sheets of glass, then snaps back.
    Layers from back to front: ROOM (the empty background), YOU (the person cut out), your graphic plates, and a SOUND
    plate with a row of waveform bars. Each layer is a frame-sized sheet with a thin light outline; small mono labels
    sit above the stack, one above each sheet.
    scale / yaw / pitch = size and turn of the stack (degrees); gap = depth between neighbouring sheets as a fraction
    of the width; plates = list of {"label", "text", "pos": [x, y] (fractions, top-left of the text), "size" (font size
    as a fraction of the width)}, default one plate "layer / explode" (pass [] for none); sound = add the SOUND plate;
    labels = show the labels; outline / plate_color / wave_colors = colours (role, #hex or RGB); bg_dark = how bright
    the backdrop is; tip_end = share of the time where the tipping ends; spread = (start, end) of the spreading;
    collapse = share of the time when the sheets start to come back together; seed = changes the waveform bars;
    room_label / you_label / sound_label = the label words (default ROOM, YOU, SOUND; an empty one draws no label).
    The room sheet is the background with the person painted out, taken from the current frame (so an earlier grade is
    kept). Labels keep a minimum gap: when two sheets are close the later label moves right. At the end (the last
    rendered frame) it is the plain frame again."""
    F, M = ctx.frame, ctx.mask; W, H = ctx.W, ctx.H; u = S.progress(ctx); st = ctx.state; Sz = min(W, H)
    tip = ease("in_out_sine", u / max(1e-3, p["tip_end"])) * (1 - ease("in_out_cubic", (u - (p["collapse"] + 0.04)) / max(1e-3, 1 - p["collapse"] - 0.04)))
    s0, s1 = p["spread"]; coll = p["collapse"]
    spread = ease("out_back", (u - s0) / max(1e-3, s1 - s0)) * (1 - ease("in_cubic", (u - coll) / max(1e-3, 0.12)))
    if tip <= 1e-4: return F.copy()
    if "_cfg" not in st:
        pl = _plates_default() if p["plates"] is None else list(p["plates"])
        st["_cfg"] = dict(plates=pl, tex=[])
        tc = S.rgbf(ctx, p["plate_color"]); sprites = []
        for q in pl:
            f255 = tuple(int(round(v * 255)) for v in tc)
            spr = _T.render(S.normalize_newlines(q.get("text", "")), S.pick_font("serif"), max(8, int(q.get("size", 0.15) * W)), f255, 0, (0, 0, 0), align="left")
            tex = np.zeros((H, W, 4), np.float32); h, w = spr.shape[:2]
            x, y = int(q.get("pos", [0.08, 0.07])[0] * W), int(q.get("pos", [0.08, 0.07])[1] * H)
            x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
            if x1 > x0 and y1 > y0:
                sp = spr[y0 - y:y1 - y, x0 - x:x1 - x]; tex[y0:y1, x0:x1] = np.dstack([sp[..., :3] * sp[..., 3:4], sp[..., 3:4]])
            sprites.append(tex)
        st["_cfg"]["tex"] = sprites
    cfg = st["_cfg"]; plates = cfg["plates"]
    names = [str(p["room_label"]), str(p["you_label"])] + [str(q.get("label", "")) for q in plates] + ([str(p["sound_label"])] if p["sound"] else [])
    n = len(names)
    gap = p["gap"] * W * spread
    yaw, pitch, sc = math.radians(p["yaw"]) * tip, math.radians(p["pitch"]) * tip, 1.0 + (p["scale"] - 1.0) * tip
    f = 1.6 * W; Zs = [((n - 1) / 2 - k) * gap for k in range(n)]
    quads = [_quad(W, H, sc, yaw, pitch, Z, f, W / 2, H / 2) for Z in Zs]
    allp = np.vstack(quads); bw, bh = np.ptp(allp[:, 0]), np.ptp(allp[:, 1])
    fit = min(1.0, 0.78 * H / max(bh, 1), 0.94 * W / max(bw, 1))                  # keep the whole stack in frame
    if fit < 1:
        sc *= fit; quads = [_quad(W, H, sc, yaw, pitch, Z, f, W / 2, H / 2) for Z in Zs]; allp = np.vstack(quads)
    shift = np.float32([W / 2 - (allp[:, 0].min() + allp[:, 0].max()) / 2, 0.56 * H - (allp[:, 1].min() + allp[:, 1].max()) / 2])
    shift = shift * tip
    quads = [q + shift for q in quads]
    # textures, back to front (premultiplied RGBA, frame sized)
    rim = max(3, int(round(0.005 * Sz))); oc = S.rgbf(ctx, p["outline"]); fa = clamp(tip * 1.4)
    plate = S.clean_plate(ctx)
    texs = [np.dstack([plate, np.ones((H, W), np.float32)]), np.dstack([F * M[..., None], M])]
    texs += [t.copy() for t in cfg["tex"]]
    if p["sound"]:
        ca, cb = S.rgbf(ctx, p["wave_colors"][0]), S.rgbf(ctx, p["wave_colors"][1])
        texs.append(_wave(W, H, ctx.t, ca, cb, S.seed_int(p["seed"])))
    out = np.zeros((H, W, 4), np.float32)
    for k, tex in enumerate(texs):
        if k >= 2: tex *= clamp((tip - 0.08) / 0.5)                               # graphics fade in as the picture tips
        if k >= 1:
            fill = 0.05 * fa; tex[..., :3] += np.array(oc, np.float32) * fill * (1 - tex[..., 3:4]); tex[..., 3:4] += fill * (1 - tex[..., 3:4])
        ol = np.zeros((H, W, 4), np.float32); cv2.rectangle(ol, (rim // 2, rim // 2), (W - 1 - rim // 2, H - 1 - rim // 2), (*oc, 1.0), rim, cv2.LINE_AA)
        ol[..., :3] *= ol[..., 3:4] * 0.85 * fa; ol[..., 3] *= 0.85 * fa
        tex[:] = tex * (1 - ol[..., 3:4]) + ol
        _paste(out, tex, quads[k])
    bgc = np.array(S.rgbf(ctx, "bg"), np.float32) * p["bg_dark"]; bm = clamp(tip * 3)
    base = F * (1 - bm) + bgc * bm
    res = base * (1 - out[..., 3:4]) + out[..., :3]
    if p["labels"]:
        top = min(float(q[:, 1].min()) for q in quads); fs = max(10, int(round(0.024 * Sz)))
        right = -1e9; gap_x = 0.012 * W                                           # later labels (to the right) are pushed along so none touch
        for name, q in sorted(((n_, q_) for n_, q_ in zip(names, quads) if n_), key=lambda a: float(a[1][0, 0])):
            spr = S.text_sprite(name.upper(), "mono-bold", fs, rgb=S.rgbf(ctx, p["plate_color"]))
            x_left = max(float(q[0, 0]) - 0.004 * W, right + gap_x); right = x_left + spr.shape[1]
            res = S.put(res, spr, x_left + spr.shape[1] / 2, top - 0.03 * Sz - spr.shape[0] / 2, opacity=clamp(spread * 3.0))
    wf = ease("in_out_cubic", (0.18 - tip) / 0.18)                                 # tip ~ 0 -> exactly the plain frame
    if wf > 0: res = res * (1 - wf) + F * wf
    return res.astype(np.float32)
