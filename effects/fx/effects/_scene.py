"""Shared scene helpers for effects: head box, clean plate, paper, fonts, sprites, placement, colours, timing."""
import functools, glob, math, os
import cv2
import numpy as np
from PIL import Image, ImageDraw
from .. import text as _text
from ..compose import inpaint_bg, over, rounded_rect_mask, value_noise
from ..palette import colorf
from ..sprites import paste
from ._util import place

def head(ctx, smooth=0.75):
    """Head box (cx, cy, w, h) in frame px from the matte's top rows, smoothed in ctx.state["_head"]."""
    prev = ctx.state.get("_head"); B = ctx.mask[::4, ::4] > 0.5
    rows = np.nonzero(B.any(1))[0]
    if B.sum() < 12 or len(rows) == 0: return prev or (ctx.W / 2, ctx.H * 0.3, ctx.W * 0.22, ctx.H * 0.2)
    y0, y1 = int(rows[0]), int(rows[-1]); bh = y1 - y0 + 1; ws = []
    for y in range(y0, y1 + 1):
        r = B[y]; w = int(r.sum()); ws.append(w)
        if y - y0 >= max(1, 0.08 * bh) and w > 1.55 * np.median([v for v in ws[:-1] if v > 0] or [w]): break
    hh = int(np.clip(len(ws) - 1 if len(ws) > 1 else len(ws), 0.18 * bh, 0.45 * bh)); hh = max(hh, 1)
    band = B[y0:y0 + hh]; xs = np.nonzero(band)[1]; bw = [int(r.sum()) for r in band if r.any()]
    cur = (float(xs.mean()) * 4, (y0 + hh / 2) * 4, float(np.median(bw)) * 4, hh * 4.0)
    if prev: cur = tuple(p * smooth + c * (1 - smooth) for p, c in zip(prev, cur))
    ctx.state["_head"] = cur
    return cur

def progress(ctx):
    """Timing 0..1 that reaches exactly 1.0 on the LAST RENDERED frame of the window.

    The runner renders the frames whose time falls inside the window. When the window starts on a frame the last one is
    at t = (n - 1) / fps with n = round(dur * fps), which is below `dur`; `ctx.u` therefore stops short of 1 and a
    fade-out is cut off. When the window starts between two frames (for example 0.35 s at 30 fps) the last frame can be
    up to one frame earlier than that, at t >= dur - 1 / fps, so the last time is capped at dur - 1 / fps. The runner
    gives frame index i = (frame number) - round(start * fps) and t = (frame number) / fps - start, so t - i / fps is 0
    for a window that starts on a frame (those keep the formula above unchanged) and not 0 for one that does not.
    This divides by that last time instead. One case is not covered: when the segment itself is not a whole number of
    frames the runner can drop the window's last frame, and the value then stops just short of 1 (0.97 or more).
    Use it for every intro/outro/fade; it is 1.0 for a
    window of one frame."""
    fps = max(1e-6, float(ctx.fps)); n = max(1, int(round(float(ctx.dur) * fps)))
    last_t = (n - 1) / fps
    if abs(float(ctx.t) - float(ctx.i) / fps) > 1e-6: last_t = min(last_t, float(ctx.dur) - 1.0 / fps)   # window starts between frames
    if last_t <= 0: return 1.0
    v = float(ctx.t) / last_t
    return 1.0 if v > 1 - 1e-9 else float(max(0.0, v))

def clean_plate(ctx, key="_plate", every=0, source="frame"):
    """Background without the subject (inpaint_bg), cached in ctx.state[key]; every=N>0 rebuilds each N frames.

    source="frame" (default) inpaints ctx.frame, so a grade from an earlier effect is kept; source="src" inpaints
    the untouched source frame."""
    if source not in ("frame", "src"): raise ValueError("clean_plate source must be 'frame' or 'src', got %r" % (source,))
    if key not in ctx.state or (every > 0 and ctx.i % every == 0):
        ctx.state[key] = inpaint_bg(ctx.frame if source == "frame" else ctx.src, ctx.mask)
    return ctx.state[key]

def load_cover(path, W, H):
    """Read an image file as float32 RGB 0..1, cover-resized and centre-cropped to W x H.

    Reads through np.fromfile + cv2.imdecode so non-ASCII paths work on Windows. Raises ValueError when the file
    cannot be read or decoded (the message names the path)."""
    try: raw = np.fromfile(os.fspath(path), np.uint8)
    except (OSError, TypeError) as e: raise ValueError("cannot read image %r: %s" % (path, e))
    im = cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
    if im is None: raise ValueError("cannot read image %r: not a readable image file" % (path,))
    W, H = max(1, int(W)), max(1, int(H)); h, w = im.shape[:2]
    k = max(W / w, H / h); nw, nh = max(W, int(math.ceil(w * k))), max(H, int(math.ceil(h * k)))
    im = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    x0, y0 = (nw - W) // 2, (nh - H) // 2
    return np.ascontiguousarray(cv2.cvtColor(im[y0:y0 + H, x0:x0 + W], cv2.COLOR_BGR2RGB)).astype(np.float32) / 255.0

def seed_int(seed):
    """Any int / float / negative / None / numeric string -> a non-negative int that np.random.default_rng accepts."""
    try: v = int(float(seed))
    except (TypeError, ValueError, OverflowError): v = 0
    return abs(v) % (2 ** 63)

@functools.lru_cache(maxsize=16)
def paper(H, W, rgb=(0.953, 0.925, 0.867), seed=0, grain=0.035, fibres=0.02):
    """Procedural paper sheet (float32 HxWx3, read-only): mottling + fine grain + faint fibres."""
    rng = np.random.default_rng(seed)
    mott = (value_noise(H, W, 90, seed, 3) - 0.5) * 0.06
    g = rng.normal(0, grain, (H, W)).astype(np.float32)
    fib = (rng.random((H, W)) > 0.996).astype(np.float32)
    fib = np.clip(np.convolve(fib.ravel(), np.ones(7, np.float32) / 3, "same").reshape(H, W), 0, 1) * fibres * -1
    out = np.clip(np.array(rgb, np.float32)[None, None] + (mott + g + fib)[..., None], 0, 1).astype(np.float32)
    out.setflags(write=False)
    return out

_SYS = ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "C:/Windows/Fonts", "/usr/share/fonts"]
_SANSB = ["Arial Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
_SERIFI = ["Georgia Italic.ttf", "georgiai.ttf", "DejaVuSerif-Italic.ttf", "LiberationSerif-Italic.ttf"]
_KINDS = {  # kind -> (google names from fx.text.FONTS, system files)
    "sans": ([], ["Arial.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]),
    "sans-bold": (["nunito-bold"], _SANSB),
    "sans-black": (["nunito"], ["Arial Black.ttf", "ariblk.ttf"] + _SANSB),
    "serif": ([], ["Georgia.ttf", "georgia.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf", "Times New Roman.ttf", "times.ttf"]),
    "serif-bold": (["fraunces"], ["Georgia Bold.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"]),
    "serif-italic": ([], _SERIFI),
    "mono": ([], ["Courier New.ttf", "cour.ttf", "consola.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"]),
    "mono-bold": (["mono"], ["Courier New Bold.ttf", "courbd.ttf", "consolab.ttf", "DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf"]),
    "hand": (["caveat"], ["Bradley Hand Bold.ttf", "Segoe Print.ttf", "segoepr.ttf"] + _SERIFI),
    "condensed": (["antonio"], ["Impact.ttf", "impact.ttf", "Arial Narrow Bold.ttf"] + _SANSB),
}

@functools.lru_cache(maxsize=None)
def pick_font(kind="sans-bold"):
    """Font name/path that fx.text accepts.

    `kind` may be a generic kind (sans, sans-bold, sans-black, serif, serif-bold, serif-italic, mono, mono-bold, hand,
    condensed), an existing font FILE path (returned as is), or a name in fx.text.FONTS (returned if that font is
    installed). Generic kinds use the Google font if installed, else an OS font (so the look differs a little per OS).
    An unknown kind falls back to the sans-bold choice. Uses fx.text._font_dirs (private, shared search path)."""
    if isinstance(kind, str) and kind and os.path.isfile(kind): return kind
    if kind in _text.FONTS and kind not in _KINDS:
        if _text.find_font(_text.FONTS[kind][0]): return kind
    names, files = _KINDS.get(kind, _KINDS["sans-bold"])
    for n in names:
        if _text.find_font(_text.FONTS[n][0]): return n
    dirs = list(dict.fromkeys(_text._font_dirs() + [d for d in _SYS if os.path.isdir(d)]))
    for f in files:
        for d in dirs:
            hits = sorted(glob.glob(os.path.join(glob.escape(d), "**", glob.escape(f)), recursive=True))
            if hits: return os.path.abspath(hits[0])
    return "nunito"

def rrect(w, h, r, rgb, alpha=1.0, border=0, border_rgb=None):
    """Anti-aliased rounded-rectangle sprite, float32 RGBA (h, w, 4); optional inner border."""
    a = rounded_rect_mask(w, h, r); col = np.empty((h, w, 3), np.float32); col[:] = rgb
    if border > 0:
        inner = np.zeros((h, w), np.float32); iw, ih = w - 2 * border, h - 2 * border
        if iw > 0 and ih > 0: inner[border:border + ih, border:border + iw] = rounded_rect_mask(iw, ih, max(r - border, 0))
        col = col * inner[..., None] + np.array(border_rgb if border_rgb is not None else rgb, np.float32) * (1 - inner[..., None])
    return np.dstack([col, a * alpha]).astype(np.float32)

def _put(dst, rgba, cx, cy, scale, angle, opacity, mask):
    out = np.array(dst, np.float32); H, W = out.shape[:2]; h, w = rgba.shape[:2]
    if scale == 1 and angle == 0:
        x, y = int(round(cx - w / 2)), int(round(cy - h / 2)); s = rgba
        if mask is not None:
            mp = np.zeros((h, w), np.float32); x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
            if x1 > x0 and y1 > y0: mp[y0 - y:y1 - y, x0 - x:x1 - x] = mask[y0:y1, x0:x1]
            s = rgba.copy(); s[..., 3] *= 1 - mp
        return over(out, s, x, y, opacity)
    pm = np.dstack([rgba[..., :3] * rgba[..., 3:4], rgba[..., 3:4]])
    L = place(pm, W, H, cx, cy, scale, angle); a = L[..., 3:4]
    col = L[..., :3] / np.maximum(a, 1e-6); a = a * opacity
    if mask is not None: a = a * (1 - mask[..., None])
    return out * (1 - a) + col * a

def put(dst, rgba, cx, cy, scale=1.0, angle=0.0, opacity=1.0):
    """Alpha-over an RGBA sprite centred at (cx, cy); returns a new frame."""
    return _put(dst, rgba, cx, cy, scale, angle, opacity, None)

def put_behind(dst, rgba, cx, cy, mask, scale=1.0, angle=0.0, opacity=1.0):
    """Like put, but the sprite sits behind the subject (alpha x (1 - mask))."""
    return _put(dst, rgba, cx, cy, scale, angle, opacity, mask)

def normalize_newlines(text):
    """str(text) with "\\r\\n" and a lone "\\r" turned into "\\n": the raqm layout engine refuses a carriage return."""
    return str(text).replace("\r\n", "\n").replace("\r", "\n")

def text_sprite(text, kind="sans-bold", size=64, rgb=(1, 1, 1), stroke=0, stroke_rgb=(0, 0, 0), cache=True):
    """fx.text.render with pick_font(kind); colours are floats 0..1. Carriage returns in `text` become line breaks.

    cache=False skips the shared fx.text.render lru cache (use it for text that changes every frame, e.g. counters, and
    for a big sprite of which only a resized copy is kept: the cache holds up to 256 sprites)."""
    c = lambda v: tuple(int(round(float(x) * 255)) for x in v[:3])
    fn = _text.render if cache else _text.render.__wrapped__
    return fn(normalize_newlines(text), pick_font(kind), int(size), c(rgb), int(stroke), c(stroke_rgb))

def rgbf(ctx, value):
    """Float RGB 0..1 from a palette name, '#rrggbb', or a 3-sequence (floats 0..1, or ints/floats with any value > 1 = 0..255)."""
    if isinstance(value, str):
        return tuple(float(x) for x in colorf(ctx.palette, value))
    v = [float(x) for x in value[:3]]
    return tuple(x / 255 if max(v) > 1 else x for x in v)

def stagger(u, i, n, overlap=0.5):
    """Progress 0..1 of item i of n inside overall progress u; overlap 0 = one after another, 1 = together."""
    d = 1.0 / (1 + (n - 1) * (1 - overlap))
    x = (u - i * (1 - overlap) * d) / d
    return 1.0 if x > 1 - 1e-9 else float(max(0.0, x))

def seeded(seed, *shape):
    """Deterministic float32 uniform [0,1) array (a float for shape ())."""
    r = np.random.default_rng(seed)
    return float(r.random()) if not shape else r.random(shape).astype(np.float32)

def _one_line(text):
    """Text with every line break or tab (\\r, \\n, \\t) replaced by a space: the single-line helpers cannot lay out breaks.
    A "\\r\\n" pair counts as one break."""
    return normalize_newlines(text).replace("\n", " ").replace("\t", " ")

def _line(text, kind, size, rgb, pad):
    """One line of text as an RGBA sprite whose height and baseline do not depend on the letters.

    The text is single-line: line breaks and tabs become spaces.

    The sprite is as tall as the font (ascent + descent) plus `pad` on every side, so "ace" and "gy|" give the
    same height and the baseline sits on the same row. `rgb` is a tuple of floats 0..1 (round it so the cache hits).
    Returns (sprite, pad, baseline_row, width): paste the sprite at (x - pad, base_y - baseline_row), where width
    is the text advance without the padding. Read-only."""
    text = _one_line(text); f = _text.font(pick_font(kind), int(size)); asc, desc = f.getmetrics()
    w = int(math.ceil(f.getlength(text))) + 2 * pad; h = asc + desc + 2 * pad
    im = Image.new("L", (max(w, 1), h), 0)
    ImageDraw.Draw(im).text((pad, pad + asc), text, font=f, fill=255, anchor="ls")
    s = np.empty((h, max(w, 1), 4), np.float32); s[..., :3] = rgb; s[..., 3] = np.asarray(im, np.float32) / 255
    s.setflags(write=False)
    return s, pad, pad + asc, w - 2 * pad

_line_cached = functools.lru_cache(maxsize=512)(_line)

def line(text, kind, size, rgb, pad=2, cache=True):
    """One line of text as an RGBA sprite with a fixed height and baseline (see below); cached unless cache=False.

    cache=False skips the shared cache, for text that changes every frame. Returns (sprite, pad, baseline_row, width);
    `rgb` is a tuple of floats 0..1 (round it so the cache hits). The sprite is read-only.
    Single line only: line breaks and tabs in `text` are drawn as spaces."""
    text = _one_line(text)
    return (_line_cached if cache else _line)(text, kind, size, rgb, pad)

def fit_text_size(text, kind, max_w, max_h, start, lo=6):
    """Largest font size (px, at most `start`, at least `lo`) at which `text` in font `kind` fits max_w x max_h.

    `kind` goes through pick_font; the box limits are floored at 4 px. Multi-line text is measured as drawn by
    fx.text.render (centred lines)."""
    return max(lo, _text.fit_size(normalize_newlines(text), pick_font(kind), max(4, int(max_w)), max(4, int(max_h)), start=int(start)))

def text_w(text, kind, size):
    """Width in px of `text` as `line` draws it (the font's advance width, no padding; line breaks count as spaces)."""
    return _text.font(pick_font(kind), max(1, int(size))).getlength(_one_line(text))


# ---- small shared drawing helpers for the UI-style effects (RGBA canvases, float32) ----
def key(rgb):
    """Hashable colour for the sprite caches: the first three channels rounded to 3 decimals."""
    return tuple(round(float(c), 3) for c in rgb[:3])

def mix(a, b, t):
    """Linear mix of two colours (tuples): a at t=0, b at t=1."""
    return tuple(float(x) * (1 - t) + float(y) * t for x, y in zip(a, b))

def blit(L, s, x, y, op=1.0):
    """Alpha-over sprite `s` onto the RGBA canvas `L` in place at (x, y) (rounded to px), with opacity `op`.
    Does nothing for op <= 0 or an empty sprite; never modifies `s`."""
    if op <= 0 or s.shape[0] < 1 or s.shape[1] < 1: return
    if op < 1: s = s.copy(); s[..., 3] *= op
    paste(L, s, int(round(x)), int(round(y)))

def text(L, s, x, cy, size, rgb, kind="sans", align="l", op=1.0):
    """Draw one line on the RGBA canvas `L` with its cap height centred on `cy`; align "l" / "c" / "r" is relative to x.
    Returns the text width in px (0 for empty text). Uses `line`, so the baseline does not depend on the letters.
    Single line only: line breaks and tabs in `s` are drawn as spaces."""
    if not s: return 0.0
    sp, pad, base, w = line(s, kind, max(4, int(size)), key(rgb))
    x0 = x - (w / 2 if align == "c" else w if align == "r" else 0)
    blit(L, sp, x0 - pad, cy + 0.36 * size - base, op)
    return w

@functools.lru_cache(maxsize=32)
def disc(d, rgb):
    """Anti-aliased filled circle sprite of diameter d (float32 RGBA, read-only, cached). `rgb` = 3-tuple of floats."""
    d = max(1, int(d)); ss = 3; m = np.zeros((d * ss, d * ss), np.uint8)
    cv2.circle(m, (d * ss // 2, d * ss // 2), max(1, d * ss // 2 - 1), 255, -1, cv2.LINE_AA)
    s = np.empty((d, d, 4), np.float32); s[..., :3] = rgb
    s[..., 3] = cv2.resize(m, (d, d), interpolation=cv2.INTER_AREA) / 255.0
    s.setflags(write=False)
    return s

@functools.lru_cache(maxsize=32)
def icon_up(size, rgb):
    """Up-arrow icon (a shaft and an open head, no fill) as a square float32 RGBA sprite, read-only, cached."""
    size = max(1, int(size)); ss = 4; n = size * ss; m = np.zeros((n, n), np.uint8); th = max(2, int(n * 0.11 * 1.3))
    P = lambda pts: (np.array(pts, np.float64) * n).astype(np.int32)
    cv2.line(m, tuple(P([(0.5, 0.82)])[0]), tuple(P([(0.5, 0.2)])[0]), 255, th, cv2.LINE_AA)
    cv2.polylines(m, [P([(0.22, 0.46), (0.5, 0.18), (0.78, 0.46)])], False, 255, th, cv2.LINE_AA)
    s = np.empty((size, size, 4), np.float32); s[..., :3] = rgb
    s[..., 3] = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    s.setflags(write=False)
    return s

def shadowed(g, shade, pad, dy, sigma, strength=0.7):
    """Copy of the straight-RGBA glyph `g` padded by `pad` px with a soft dark shadow baked in.
    The shadow is the glyph's alpha moved down `dy` px, blurred by `sigma`, scaled by `strength`, in colour `shade`;
    it lets a light letter read on a bright room without a stroke. Returns a new float32 RGBA array."""
    pad = max(0, int(pad)); h, w = g.shape[:2]
    A = np.zeros((h + 2 * pad, w + 2 * pad), np.float32); A[pad:pad + h, pad:pad + w] = g[..., 3]
    C = np.zeros(A.shape + (3,), np.float32); C[pad:pad + h, pad:pad + w] = g[..., :3]
    sh = cv2.GaussianBlur(np.roll(A, int(dy), 0), (0, 0), sigma) * strength
    oa = A + sh * (1 - A)
    col = (C * A[..., None] + np.array(shade, np.float32) * (sh * (1 - A))[..., None]) / np.maximum(oa, 1e-6)[..., None]
    return np.dstack([col, oa]).astype(np.float32)
