import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from . import _ui as U

_TRACKS = [
    {"label": "V1", "kind": "clips", "clips": [[0.0, 0.22, "hook", "track1"], [0.22, 0.30, "talking", "track2"], [0.52, 0.25, "b-roll", "track3"], [0.77, 0.23, "end card", "track4"]]},
    {"label": "TEXT", "kind": "chips", "chips": ["ONE", "TAKE", "SEVEN", "LOOKS", "CODE", "CUT", "DONE"]},
    {"label": "COLOR", "kind": "clips", "clips": [[0.0, 0.5, "warm base", "hot"], [0.5, 0.5, "soft contrast", "accent"]]},
    {"label": "AUDIO", "kind": "wave", "color": "ok"},
    {"label": "EXPORT", "kind": "progress"},
]

@register("editor_timeline", defaults=dict(tracks=None, title="EDIT", timecode_total=None, fps_label=None, y=0.56, height=None,
                                           margin=0.02, panel="panel", panel_alpha=0.94, accent="accent", text_color="text",
                                           font="nunito", mono="mono", headline=None, headline_accent=None, headline_y=0.04,
                                           slide=0.5, sweep_start=0.2, sweep_end=0.2, reframe=None))
def editor_timeline(ctx, p):
    """A mini video-editor panel slides up with labelled tracks (clips, word chips, an audio waveform, an export bar)
    and a glowing playhead sweeps left to right across the effect window. The timecode and export bar follow the
    playhead. tracks: list of {"label", "kind": clips|chips|wave|progress, "clips": [[start, length, text, colour]] in
    0..1 of the track, "chips": [words]}. Optional headline at the top, with headline_accent (a substring) in the accent
    colour. y = panel top (fraction of H); height = fraction of H, or None to fit the tracks. Generic chrome only (no real
    editor's UI)."""
    H, W = ctx.H, ctx.W; pal = ctx.palette; u = U.unit(ctx); st = ctx.state
    out = ctx.frame
    if p["reframe"]:
        rf = p["reframe"]; out, _ = U.reframe(out, rf.get("scale", 1.0), rf.get("x", 0.0), rf.get("y", 0.0))
    out = out.copy()
    acf = U.rgb(pal, p["accent"]); tc = U.c255(pal, p["text_color"])
    tracks = p["tracks"] or _TRACKS
    top = 70 * u
    px0 = p["margin"] * W; pw = W - 2 * px0
    ph = p["height"] * H if p["height"] else top + 72 * u * len(tracks) + 24 * u
    k = ease("out_back", ctx.t / max(0.05, p["slide"]))
    py = p["y"] * H + (1 - k) * ph * 0.7
    L = 130 * u; R = pw - 30 * u; TW = R - L
    rowh = min(72 * u, (ph - top - 20 * u) / max(1, len(tracks))); bh = rowh * 0.7
    key = ("_tl", W, H)
    if key not in st: st[key] = _static(p, tracks, int(pw), int(ph), u, L, TW, top, rowh, bh, tc, pal)
    base, prog_rows = st[key]
    ph_u = clamp((ctx.t - p["sweep_start"]) / max(0.1, ctx.dur - p["sweep_start"] - p["sweep_end"]))
    canvas = base.copy()
    for ry in prog_rows:
        fw = TW * ph_u
        if fw > 2:
            bar = U.panel(fw, bh, 10 * u, acf)
            g = np.linspace(0, 1, bar.shape[1], dtype=np.float32)[None, :, None]
            bar[..., :3] = acf * (1 - g * 0.45) + U.rgb(pal, "paper") * g * 0.45
            U.put(canvas, bar, L, ry)
    tot = p["timecode_total"] if p["timecode_total"] is not None else ctx.dur
    secs = int(ph_u * tot)
    tcs = f"00:{secs // 60:02d}:{secs % 60:02d}" if tot >= 60 else f"00:{secs:02d}"
    lab = tcs + (f" · {p['fps_label']}" if p["fps_label"] else f" · {int(round(ctx.fps))} FPS")
    U.put(canvas, U.text(lab, p["mono"], 22 * u, tc), pw - 24 * u, 18 * u, 0.6, anchor="rt")
    # glowing playhead
    hx = L + ph_u * TW
    glow = np.zeros(canvas.shape[:2], np.float32)
    cv2.rectangle(glow, (int(hx - 2 * u), int(top - 10 * u)), (int(hx + 2 * u), int(ph - 10 * u)), 1.0, -1)
    cv2.rectangle(glow, (int(hx - 16 * u), int(top - 22 * u)), (int(hx + 16 * u), int(top)), 1.0, -1)
    halo = np.clip(cv2.GaussianBlur(glow, (0, 0), 10 * u) * 1.4 + cv2.GaussianBlur(glow, (0, 0), 28 * u) * 1.0, 0, 1)
    hl = np.zeros_like(canvas); hl[..., :3] = acf; hl[..., 3] = np.maximum(halo * 0.85, glow)
    U.put(canvas, hl, 0, 0)
    U.put(out, canvas, px0, py)
    if p["headline"]:
        _headline(out, p, u, tc, U.c255(pal, p["accent"]), ctx, U.c255(pal, "ink"))
    return out

def _static(p, tracks, pw, ph, u, L, TW, top, rowh, bh, tc, pal):
    c = U.panel(pw, ph, 26 * u, U.rgb(pal, p["panel"]), p["panel_alpha"], U.rgb(pal, "paper"), max(1, int(1.5 * u)))
    U.put(c, U.text(p["title"], p["mono"], 22 * u, tc), 24 * u, 18 * u)
    prog_rows = []
    for i, tr in enumerate(tracks):
        ry = top + i * rowh; by = ry + (rowh - bh) / 2
        U.put(c, U.text(tr.get("label", ""), p["mono"], 20 * u, tc), 22 * u, by + bh / 2, 0.6, anchor="lm")
        U.put(c, U.panel(TW, bh, 10 * u, U.rgb(pal, "paper"), 0.05), L, by)
        kind = tr.get("kind", "clips")
        if kind == "clips":
            for (s0, ln, txt, col) in tr.get("clips", []):
                cl = U.panel(max(8 * u, ln * TW - 6 * u), bh, 10 * u, U.rgb(pal, col))
                t = U.text(txt, p["font"], 20 * u, U.c255(pal, "paper"))
                if t.shape[1] < cl.shape[1] - 16 * u: U.put(cl, t, 12 * u, bh / 2, anchor="lm")
                U.put(c, cl, L + s0 * TW, by)
        elif kind == "chips":
            ws = tr.get("chips", []); step = TW / max(1, len(ws))
            for j, w in enumerate(ws):
                t = U.text(w, p["font"], 18 * u, U.c255(pal, "paper"))
                ch = U.panel(t.shape[1] + 16 * u, bh * 0.66, 8 * u, U.rgb(pal, "ink"), 1.0, U.rgb(pal, "muted"), 1)
                U.put(ch, t, 8 * u, ch.shape[0] / 2, anchor="lm")
                U.put(c, ch, L + (0.02 * TW) + j * step, by + bh * 0.17)
        elif kind == "wave":
            col = U.rgb(pal, tr.get("color", "ok")); n = int(TW / (7 * u))
            for j in range(n):
                hh = (6 + abs(np.sin(j * 0.9) * np.cos(j * 0.31)) * 36) * u * (bh / (50 * u))
                bar = U.panel(4 * u, max(2, hh), 2 * u, col, 0.85)
                U.put(c, bar, L + 8 * u + j * 7 * u, by + bh / 2 - hh / 2)
        elif kind == "progress":
            prog_rows.append(by)
    return c, prog_rows

def _headline(out, p, u, tc, ac, ctx, ink):
    from ..anim import clamp as cl
    a = cl(ctx.t / 0.3)
    s = p["headline"]; hi = p["headline_accent"]
    x, y = 40 * u, p["headline_y"] * ctx.H
    parts = [(s, tc)] if not hi or hi not in s else [(s.split(hi, 1)[0], tc), (hi, ac), (s.split(hi, 1)[1], tc)]
    for txt, col in parts:
        if not txt: continue
        spr = U.text(txt.replace(" ", "\u00a0"), p["font"], 60 * u, col, int(3 * u), ink)
        U.put(out, spr, x, y, a); x += spr.shape[1] - 8 * u
