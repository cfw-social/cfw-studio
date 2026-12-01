import functools, math
import numpy as np, cv2
from PIL import Image, ImageDraw
from ..core import register
from ..anim import ease, clamp
from .. import text as _text
from ._scene import head, rgbf, pick_font, progress

_CODE = """const scene = {
  "zoom": 1.2, "ease": "out", "hold": 0.4,
  "layers": [ "back", "mid", "front" ],
  "blur": { "radius": 6, "steps": 3 },
  "tint": [ 0.82, 0.74, 0.55 ],
};
function frame(t, speed = 2.5) {
  const k = Math.min(1, t / speed);
  if (k > 0.5) { scene.zoom += k * 0.02; }
  for (let i = 0; i < scene.layers.length; i++) {
    draw(scene.layers[i], { x: i * 12, y: k * 40 });
  }
  return scene.hold ? k : 1 - k;
}
let queue = items.filter(a => a.ready).map(a => a.id);
export default { frame, queue, version: "0.3.1" };"""

_CHARS = [chr(c) for c in range(32, 127)]
_ADV = 0.6

@functools.lru_cache(maxsize=8)
def _atlas(ch, cw):
    """Coverage tiles (n_chars, ch, cw) in 0..1 for every printable ASCII char in a mono font, cell ch x cw."""
    name = pick_font("mono-bold"); fs = max(4, int(round(ch * 1.02)))
    f = _text.font(name, fs)
    at = np.zeros((len(_CHARS), ch, cw), np.float32)
    for k, c in enumerate(_CHARS):
        if c == " ": continue
        im = Image.new("L", (cw, ch), 0); d = ImageDraw.Draw(im)
        adv = d.textlength(c, font=f); d.text(((cw - adv) / 2, ch / 2), c, font=f, fill=255, anchor="lm")
        at[k] = np.asarray(im, np.float32) / 255.0
    at.setflags(write=False); return at

def _index(c):
    """Atlas index of a character: tabs act as spaces, anything outside printable ASCII becomes "?"."""
    if c == "\t": return 0
    o = ord(c); return o - 32 if 32 <= o <= 126 else ord("?") - 32

@functools.lru_cache(maxsize=16)
def _tape(code, cols, extra):
    """Index grid (rows, cols) of char numbers: each row is one code line, then the next lines, until it is full."""
    lines = [l.rstrip() for l in code.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l.strip()] or ["x"]; nl = len(lines); rows = []
    for r in range(nl + extra):
        s = ""; j = r
        while len(s) < cols: s += lines[j % nl] + "   "; j += 1
        rows.append(s[:cols])
    a = np.array([[_index(c) for c in s] for s in rows], np.int16); a.setflags(write=False); return a

def _grid(W, H, ch):
    cw = max(3, int(round(ch * _ADV))); return cw, int(math.ceil(W / cw)), int(math.ceil(H / ch))

def _layer(ctx, p, ch, hot, fine=False):
    """Code picture for one cell size: float32 HxWx3 colour image and HxW glyph coverage."""
    H, W = ctx.H, ctx.W; cw, C, R = _grid(W, H, ch)
    tape = _tape(p["code"], C, 0)
    off = int(ctx.t * p["scroll"]) if p["scroll"] else 0
    idx = tape[(np.arange(R) + off) % len(tape)]
    at = _atlas(ch, cw)
    cov = at[idx].transpose(0, 2, 1, 3).reshape(R * ch, C * cw)[:H, :W]
    small = cv2.resize(ctx.frame, (C, R), interpolation=cv2.INTER_AREA)
    ms = cv2.resize(ctx.mask, (C, R), interpolation=cv2.INTER_AREA)
    lum = small @ np.array([0.299, 0.587, 0.114], np.float32)
    sel = ms > 0.5
    ycell = (np.arange(R) + 0.5) * ch; top = (ycell < hot)[:, None] & np.ones((R, C), bool)   # head rows and body rows are
    b = np.zeros_like(lum)                                                                      # stretched on their own
    for zone in (top, ~top):
        z = sel & zone
        if z.sum() > 20: lo, hi = np.percentile(lum[z], [2, 98])
        else: lo, hi = float(lum.min()), float(lum.max()) + 1e-3
        b = np.where(zone, np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1), b)
    if fine:                                                                                   # fine cells: unsharp local contrast, so eyes, brows, mouth and folds separate from skin
        b = cv2.GaussianBlur(b, (0, 0), 0.7)
        b = b + 2.4 * (b - cv2.GaussianBlur(b, (0, 0), 2.2))
    else:
        cl = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(max(2, C // 24), max(2, R // 24)))  # local contrast so the face reads
        b = cl.apply((b * 255).astype(np.uint8)).astype(np.float32) / 255.0
    if fine:
        # rank (histogram equalisation) inside each region, so brightness does not depend on how dark the clothing or skin is
        rk = np.zeros_like(b)
        for zone in (top, ~top):
            z = sel & zone
            if z.sum() > 5:
                srt = np.sort(b[z]); rk = np.where(zone, np.searchsorted(srt, b, side="right") / len(srt), rk)
            else: rk = np.where(zone, 0.7, rk)
        b = np.where(top, 0.22 + 0.78 * rk ** 0.7, 0.42 + 0.58 * rk ** 0.8)[..., None]       # head median ~0.70, body median ~0.75; features stay at the bottom
    else:
        b = np.clip(0.5 + (b ** 0.8 - 0.5) * p["contrast"], 0, 1)
        b = (0.55 + 0.45 * b ** 0.75)[..., None]                                            # coarse cells: 0.55 .. 1.0 of the tint, bright figure
    if p["tint"] == "source":
        g = small.mean(2, keepdims=True); col = np.clip(g + (small - g) * p["saturation"], 0, 1)
        col = col / np.maximum(col.max(2, keepdims=True), 1e-3)
    else:
        hc, bc = (rgbf(ctx, c) for c in p["tint"])
        cy = (np.arange(R) + 0.5) * ch; chin = hot
        col = np.where((cy < chin)[:, None, None], np.array(hc, np.float32), np.array(bc, np.float32)) * np.ones((R, C, 3), np.float32)
    cell = (col * b).astype(np.float32)
    up = cv2.resize(cell, (C * cw, R * ch), interpolation=cv2.INTER_NEAREST)[:H, :W]
    if up.shape[0] < H or up.shape[1] < W: up = np.pad(up, ((0, H - up.shape[0]), (0, W - up.shape[1]), (0, 0)), mode="edge")
    cov = np.pad(cov, ((0, H - cov.shape[0]), (0, W - cov.shape[1])))
    return up, cov

@register("code_body", defaults=dict(code=_CODE, tint=["paper", "hot"], saturation=1.6, contrast=1.0, dim=0.85, coarse=28,
                                     fine=95, scroll=3.0, scan="accent", scan_lines=0.05, intro=0.3, fine_at=0.3,
                                     out_at=0.8))
def code_body(ctx, p):
    """The subject is rebuilt out of lines of code: a figure made of text.
    Inside the matte the picture becomes monospace characters on a grid. The characters come from `code` (any text,
    repeated to fill; it reads as code line by line, not as a brightness ramp). Each cell is lit by the source
    picture under it (brightness runs from 0.55 to full colour, brighter where the source is brighter, with a contrast boost so the face reads, and a slight glow).
    Characters outside printable ASCII draw as "?", tabs as spaces.
    tint: "source" (colours from the picture, saturation boosted by `saturation`) or [head_colour, body_colour]
    (palette role, '#rrggbb' or RGB; cells above the chin use the first). dim: how dark the room goes (0..1).
    Phases: the whole figure is there from the first frame in big cells; during the first `intro` of the effect a bright scan line (scan colour) passes over it from top to bottom, then
    small cells (coarse / fine = cells per short side) after a quick dissolve at `fine_at`, then from `out_at`
    the real picture comes back. scroll: lines per second the code scrolls (0 = still). scan_lines: faint scan lines."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; S = min(W, H); u = progress(ctx)
    if u >= 1.0: return F.copy()
    cx, cy, hw, hh = head(ctx); chin = cy + hh / 2
    ch_c = max(6, int(round(S / p["coarse"]))); ch_f = max(5, int(round(S / p["fine"])))
    bg = np.array(rgbf(ctx, "bg"), np.float32)
    room = F * (1 - p["dim"]) + bg * 0.1 * p["dim"]              # the room goes near black with a slight bg tint
    ramp_in = ease("out_cubic", u / 0.03)                       # the room dims in (almost at once)
    base = F * (1 - ramp_in) + room * ramp_in
    if p["scan_lines"] > 0:
        ys = np.arange(H, dtype=np.float32)[:, None]; sl = (0.5 + 0.5 * np.sin(ys * (2 * math.pi / max(3.0, S / 180)))) * p["scan_lines"] * ramp_in
        base = base * (1 - sl[..., None])
    scan_t = clamp(u / max(1e-3, p["intro"]))
    k_fine = ease("in_out_cubic", (u - p["fine_at"]) / 0.05)
    parts = []
    if k_fine < 1: parts.append(("c", ch_c, 1 - k_fine))
    if k_fine > 0: parts.append(("f", ch_f, k_fine))
    acc = np.zeros((H, W, 3), np.float32); acc_a = np.zeros((H, W), np.float32)
    for tag, ch, wgt in parts:
        up, cov = _layer(ctx, p, ch, chin, fine=(tag == "f"))
        glyph = np.clip(np.clip(cov * 1.3, 0, 1) ** 0.75 * 0.85 + (0.38 if tag == "f" else 0.22), 0, 1)   # bold glyphs on a faint cell fill
        img = up * glyph[..., None]
        acc += img * wgt; acc_a += wgt
    code_img = acc / np.maximum(acc_a[..., None], 1e-3)
    ma = np.clip(m, 0, 1)
    ka = np.clip(acc_a, 0, 1) * ma
    glow = cv2.GaussianBlur(code_img, (0, 0), max(1.0, S * 0.006)) * (0.35 * (1 - k_fine) + 0.12 * k_fine)     # slight glow around the bright glyphs
    out = base * (1 - ka[..., None]) + np.clip(code_img + glow, 0, 1) * ka[..., None]
    if scan_t < 1 and k_fine < 1:                                 # bright scan line at the front of the typing
        ys = H * ease("in_out_sine", scan_t)                      # the typing is only this line passing over the whole figure
        line = np.clip(1 - np.abs(np.arange(H, dtype=np.float32) - ys) / max(2.0, S / 150), 0, 1)[:, None]
        out = out + np.array(rgbf(ctx, p["scan"]), np.float32) * (line * np.clip(m, 0, 1) * 0.9)[..., None]
    k_out = ease("in_out_cubic", (u - p["out_at"]) / max(1e-3, 1 - p["out_at"]))
    out = out * (1 - k_out) + F * k_out
    return np.clip(out, 0, 1).astype(np.float32)
