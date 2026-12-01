"""voice_note: a voice-message bubble slides in and "plays": the waveform fills as the playhead moves."""
import functools, math
import numpy as np, cv2
from ..anim import ease, clamp
from ..core import register
from . import _scene as S

@functools.lru_cache(maxsize=32)
def _icon(kind, d, rgb):
    """Play or pause icon (square float32 RGBA, cached; read-only by use)."""
    ss = 4; n = d * ss; m = np.zeros((n, n), np.uint8); P = lambda pts: (np.array(pts, np.float64) * n).astype(np.int32)
    if kind == "play": cv2.fillPoly(m, [P([(0.34, 0.24), (0.34, 0.76), (0.78, 0.5)])], 255)
    else:  # pause
        cv2.rectangle(m, tuple(P([(0.3, 0.26)])[0]), tuple(P([(0.43, 0.74)])[0]), 255, -1); cv2.rectangle(m, tuple(P([(0.57, 0.26)])[0]), tuple(P([(0.7, 0.74)])[0]), 255, -1)
    s = np.empty((d, d, 4), np.float32); s[..., :3] = rgb; s[..., 3] = cv2.resize(m, (d, d), interpolation=cv2.INTER_AREA) / 255.0
    s.setflags(write=False)
    return s

def _envelope(n, seed):
    """Speech-like bar heights in 0.12..1: smooth noise with a few pauses (deterministic)."""
    r = np.random.default_rng(seed); x = r.random(n + 6)
    x = np.convolve(x, np.ones(3) / 3, "same")[3:-3]; x = (x - x.min()) / max(1e-6, np.ptp(x))
    gate = np.ones(n)
    for _ in range(max(1, n // 12)):
        a = int(r.integers(0, n)); gate[a:a + int(r.integers(1, 3))] = 0.15
    return np.clip(0.18 + 0.82 * x * gate, 0.1, 1.0)

def _face(ctx, d):
    """Circular crop of the face from the current frame, with a light ring: RGBA (d, d, 4)."""
    cx, cy, w, h = S.head(ctx); side = max(8, int(max(w, h) * 1.5))
    crop = cv2.getRectSubPix(np.ascontiguousarray(ctx.frame), (side, side), (float(cx), float(cy + h * 0.1)))
    crop = cv2.resize(crop, (d, d), interpolation=cv2.INTER_AREA)
    return np.dstack([crop, np.ones((d, d), np.float32)])

@register("voice_note", defaults=dict(pos=(0.04, 0.05), bars=34, levels=None, time_from=0.0, avatar=True, label="Voice note",
                                      seed=3, slide_in=0.15, slide_out=0.12, accent="accent"))
def voice_note(ctx, p):
    """A light voice-message bubble slides in from the left (small overshoot) and plays.
    It has a dark round play button (it shows a pause icon while playing), a waveform of thin bars, a timer and a round
    accent send button. A playhead sweeps left to right: bars before it are dark, the rest grey, the bars at the
    playhead bounce taller and a thin accent line marks it. The bubble slides out at the end.
    pos: top-left of the bubble as fractions of the frame. bars: number of bars. levels: list of 0..1 bar heights
    (default: a seeded speech-like shape; seed changes it). time_from: the timer starts at this many seconds and counts
    real seconds once playing starts. avatar: a small round live crop of the subject's face beside the bubble.
    label: text of the small pill under the bubble (empty text hides it). slide_in / slide_out: slide lengths as
    fractions of the effect. accent: colour of the send button and the playhead."""
    F = ctx.frame; H, W = ctx.H, ctx.W; S_ = min(W, H); u = S.progress(ctx)
    pw = int(min(0.56 * W, 0.75 * S_)); ph = int(pw * 0.2); x0, y0 = p["pos"][0] * W, p["pos"][1] * H
    paper, dark, ink = S.rgbf(ctx, "paper"), S.rgbf(ctx, "bg"), S.rgbf(ctx, "outline"); acc = S.rgbf(ctx, p["accent"])
    grey = S.mix(ink, paper, 0.72)
    sin_, sout = max(p["slide_in"], 1e-3), max(p["slide_out"], 1e-3)
    e = ease("out_back", u / sin_) * (1 - ease("in_cubic", (u - (1 - sout)) / sout))
    avd = int(ph * 0.82) if p["avatar"] else 0; total = pw + (avd + ph * 0.2 if avd else 0)
    off = -(x0 + total + 0.04 * S_) * (1 - e)
    t_play0 = sin_ * ctx.dur; t_play1 = (1 - sout) * ctx.dur
    prog = clamp((ctx.t - t_play0) / max(t_play1 - t_play0, 1e-3), 0, 1); playing = 0 < prog < 1
    L = np.zeros((H, W, 4), np.float32); n = max(2, int(p["bars"]))
    # bubble
    pad = ph * 0.13; d = int(ph * 0.74)
    C = S.rrect(pw, ph, ph // 2, paper)
    S.blit(C, S.disc(d, S.key(dark)), pad + ph * 0.02, (ph - d) / 2)
    S.blit(C, _icon("pause" if playing else "play", d, S.key(paper)), pad + ph * 0.02, (ph - d) / 2)
    S.blit(C, S.disc(d, S.key(acc)), pw - pad - d - ph * 0.02, (ph - d) / 2)
    S.blit(C, S.icon_up(d, S.key(ink)), pw - pad - d - ph * 0.02, (ph - d) / 2)
    ts = ph * 0.3; tmax = S.text_w("0:00", "sans-bold", ts); tx1 = pw - pad - d - ph * 0.02 - ph * 0.16
    secs = int(p["time_from"] + max(0.0, ctx.t - t_play0)); S.text(C, "%d:%02d" % (secs // 60, secs % 60), tx1 - tmax, ph / 2, ts, ink, "sans-bold")
    bx0 = pad + d + ph * 0.2; bx1 = tx1 - tmax - ph * 0.18; pitch = (bx1 - bx0) / n; bwid = max(2.0, pitch * 0.5)
    lv = np.array(p["levels"], np.float64) if p["levels"] else _envelope(n, S.seed_int(p["seed"]))
    lv = np.interp(np.linspace(0, len(lv) - 1, n), np.arange(len(lv)), lv) if len(lv) != n else lv
    px = bx0 + prog * (bx1 - bx0); m = np.zeros((ph * 3, pw * 3), np.uint8)
    for i in range(n):
        cxb = bx0 + (i + 0.5) * pitch; dist = abs(cxb - px) / pitch
        k = 1.0 + (0.45 * (0.6 + 0.4 * math.sin(ctx.t * 14 + i)) * clamp(1 - dist / 2.2, 0, 1) if playing else 0.0)
        hh = clamp(float(lv[i]) * k, 0.08, 1.0) * ph * 0.56
        on = (cxb < px) if prog > 0 else False
        cv2.rectangle(m, (int((cxb - bwid / 2) * 3), int((ph / 2 - hh / 2) * 3)), (int((cxb + bwid / 2) * 3), int((ph / 2 + hh / 2) * 3)), 255 if on else 128, -1, cv2.LINE_AA)
    mm = cv2.resize(m, (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    bars = np.zeros((ph, pw, 4), np.float32)
    # played bars are drawn at value 1 (dark), unplayed at 0.5 (grey): split by value
    dk = np.clip((mm - 0.5) * 2, 0, 1); gr = np.clip(mm * 2, 0, 1) - dk
    bars[..., :3] = np.array(ink, np.float32) * dk[..., None] + np.array(grey, np.float32) * gr[..., None]
    bars[..., 3] = np.clip(dk + gr, 0, 1); bars[..., :3] /= np.maximum(bars[..., 3:4], 1e-6)
    S.blit(C, bars, 0, 0)
    if prog > 0:
        lw = max(1, int(round(ph * 0.03))); cv2.rectangle(C, (int(px - lw / 2), int(ph * 0.16)), (int(px + lw / 2), int(ph * 0.84)), (*acc, 1.0), -1)
    sh_s = np.zeros((ph + 40, pw + 40, 4), np.float32); a_ = cv2.GaussianBlur(np.pad(C[..., 3], 20), (0, 0), ph * 0.08) * 0.3; sh_s[..., 3] = a_
    X = x0 + off
    S.blit(L, sh_s, X - 20, y0 - 20 + ph * 0.08); S.blit(L, C, X, y0)
    if avd:
        ring = max(2, int(avd * 0.07)); face = _face(ctx, avd); a = S.rrect(avd, avd, avd // 2, (1, 1, 1))[..., 3]
        spr = np.dstack([face[..., :3], a]); inner = S.disc(avd - 2 * ring, (1, 1, 1))[..., 3]
        spr[ring:avd - ring, ring:avd - ring, 3] = 1.0
        rim = np.zeros((avd, avd), np.float32); rim[ring:avd - ring, ring:avd - ring] = inner
        spr[..., :3] = face[..., :3] * rim[..., None] + np.array(paper, np.float32) * (1 - rim[..., None]); spr[..., 3] = a
        S.blit(L, spr, X + pw + ph * 0.2, y0 + (ph - avd) / 2)
    lab = str(p["label"])
    if lab:
        ls = ph * 0.27; lw_ = S.text_w(lab, "sans-bold", ls) + ls * 1.6; lh = ls * 1.9
        pill = S.rrect(int(lw_), int(lh), int(lh / 2), paper); S.blit(L, pill, X + pw - lw_ - ph * 0.5, y0 + ph + ph * 0.18)
        S.text(L, lab, X + pw - lw_ / 2 - ph * 0.5, y0 + ph + ph * 0.18 + lh / 2, ls, ink, "sans-bold", "c")
    a = L[..., 3:4]
    return (F * (1 - a) + L[..., :3] * a).astype(np.float32)
