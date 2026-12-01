"""predict_keys: a phone keyboard slides up and types a phrase, with word suggestions that change as it types."""
import functools, math
import numpy as np, cv2
from ..anim import ease
from ..core import register
from . import _scene as S

_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
_WORDS = ["about", "after", "again", "always", "better", "build", "change", "clear", "simple", "every", "first", "going",
          "great", "happy", "idea", "keep", "know", "later", "learn", "light", "little", "make", "more", "never", "next",
          "other", "people", "please", "predict", "quick", "really", "right", "share", "small", "start", "story", "thanks",
          "think", "today", "together", "update", "watch", "welcome", "write"]

@functools.lru_cache(maxsize=64)
def _icon(kind, size, rgb, fill=False):
    """Shift or back-space key icon (square float32 RGBA, read-only, cached)."""
    ss = 4; n = size * ss; m = np.zeros((n, n), np.uint8); th = max(2, int(n * 0.11))
    P = lambda pts: (np.array(pts, np.float64) * n).astype(np.int32)
    if kind == "shift":
        pts = P([(0.5, 0.1), (0.92, 0.52), (0.68, 0.52), (0.68, 0.88), (0.32, 0.88), (0.32, 0.52), (0.08, 0.52)])
        if fill: cv2.fillPoly(m, [pts], 255)
        cv2.polylines(m, [pts], True, 255, th, cv2.LINE_AA)
    elif kind == "back":
        pts = P([(0.06, 0.5), (0.3, 0.2), (0.92, 0.2), (0.92, 0.8), (0.3, 0.8)])
        if fill: cv2.fillPoly(m, [pts], 255)
        cv2.polylines(m, [pts], True, 255, th, cv2.LINE_AA)
        for a, b in (((0.5, 0.38), (0.74, 0.62)), ((0.74, 0.38), (0.5, 0.62))):
            cv2.line(m, tuple(P([a])[0]), tuple(P([b])[0]), 0 if fill else 255, th, cv2.LINE_AA)
    a = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    s = np.empty((size, size, 4), np.float32); s[..., :3] = rgb; s[..., 3] = a; s.setflags(write=False)
    return s

def _geometry(W, Hk):
    """Key rectangles (x, y, w, h) and row boxes in panel space."""
    mx = 0.012 * W; Wk = W - 2 * mx; kw = Wk / 10.9; g = 0.1 * kw
    kh, hi, hc, gv, pt = 0.15 * Hk, 0.14 * Hk, 0.10 * Hk, 0.02 * Hk, 0.03 * Hk
    y_in = pt; y_ch = y_in + hi + gv; y1 = y_ch + hc + gv; ys = [y1 + i * (kh + gv) for i in range(4)]
    keys = {}
    for i, ch in enumerate(_ROWS[0]): keys[ch] = (mx + i * (kw + g), ys[0], kw, kh, False)
    off = mx + (Wk - (9 * kw + 8 * g)) / 2
    for i, ch in enumerate(_ROWS[1]): keys[ch] = (off + i * (kw + g), ys[1], kw, kh, False)
    sw = (Wk - 7 * kw - 8 * g) / 2
    keys["shift"] = (mx, ys[2], sw, kh, True); keys["back"] = (mx + Wk - sw, ys[2], sw, kh, True)
    for i, ch in enumerate(_ROWS[2]): keys[ch] = (mx + sw + g + i * (kw + g), ys[2], kw, kh, False)
    w123, wret = 1.4 * kw, 2.2 * kw; wsp = Wk - w123 - wret - 2 * kw - 4 * g
    keys["123"] = (mx, ys[3], w123, kh, True); keys[","] = (mx + w123 + g, ys[3], kw, kh, False)
    keys["space"] = (mx + w123 + kw + 2 * g, ys[3], wsp, kh, False); keys["."] = (mx + w123 + kw + wsp + 3 * g, ys[3], kw, kh, False)
    keys["return"] = (mx + Wk - wret, ys[3], wret, kh, True)
    cw = (Wk - 2 * g) / 3; chips = [(mx + i * (cw + g), y_ch, cw, hc) for i in range(3)]
    d = hi; field = (mx, y_in, Wk - d - g, hi); send = (mx + Wk - d, y_in, d, d)
    return dict(keys=keys, chips=chips, field=field, send=send, kw=kw, kh=kh, g=g)

def _cols(ctx, p):
    bg, tx = S.rgbf(ctx, "bg"), S.rgbf(ctx, "text")
    return dict(body=S.mix(bg, tx, 0.05), field=S.mix(bg, tx, 0.13), cap=S.mix(tx, bg, 0.05), ink=S.mix(bg, (0, 0, 0), 0.25),
                spec=S.mix(bg, tx, 0.30), text=tx, accent=S.rgbf(ctx, p["accent"]), bg=bg)

def _base(W, Hk, c):
    """Static keyboard panel (no typed text, no pressed key): returns (rgba, geometry)."""
    G = _geometry(W, Hk); P = S.rrect(W, int(Hk) + 1, int(0.05 * Hk), c["body"])
    P[int(0.05 * Hk):, :, 3] = 1.0
    r = max(2, int(G["kh"] * 0.16)); fs = int(G["kh"] * 0.7)
    for name, (x, y, w, h, spec) in G["keys"].items():
        S.blit(P, S.rrect(int(w), int(h), r, c["spec"] if spec else c["cap"]), x, y)
        if name == "shift": S.blit(P, _icon("shift", int(h * 0.5), S.key(c["text"])), x + w / 2 - h * 0.25, y + h * 0.25)
        elif name == "back": S.blit(P, _icon("back", int(h * 0.58), S.key(c["text"])), x + w / 2 - h * 0.29, y + h * 0.21)
        elif name in ("123", "return", "space"): S.text(P, name, x + w / 2, y + h / 2, fs * 0.58, c["text" if spec else "ink"], align="c")
        elif name in _ROWS[0] + _ROWS[1] + _ROWS[2] + ",.": S.text(P, name, x + w / 2, y + h / 2 - (fs * 0.18 if name in ",." else 0), fs, c["ink"], align="c")
    for (x, y, w, h) in G["chips"]: S.blit(P, S.rrect(int(w), int(h), r, S.mix(c["cap"], c["bg"], 0.04)), x, y)
    x, y, w, h = G["field"]; S.blit(P, S.rrect(int(w), int(h), int(h * 0.3), c["field"]), x, y)
    x, y, d, _ = G["send"]; S.blit(P, S.disc(int(d), S.key(c["accent"])), x, y)
    S.blit(P, S.icon_up(int(d * 0.62), S.key(c["ink"])), x + d * 0.19, y + d * 0.19)
    return P, G

def _suggest(prefix, p, text):
    """Three chip words for the partial word `prefix`."""
    sug = {str(k).lower(): v for k, v in (p.get("suggestions") or {}).items()}
    if prefix in sug:
        v = list(sug[prefix])[:3]; return v + [""] * (3 - len(v))
    if not prefix: return ["", "", ""]
    cands = [w.lower() for w in reversed(text.split())] + [w.lower() for w in (p.get("words") or _WORDS)]
    seen = []; [seen.append(w) for w in cands if w not in seen]
    m = [w for w in seen if w.startswith(prefix) and w != prefix] or [w for w in seen if w == prefix]
    return [prefix if m else "", m[0] if m else "", m[1] if len(m) > 1 else ""]

def _schedule(text, p):
    n = len(text); last = text.split(" ")[-1]
    c = n
    if p["complete_last"] and len(last) >= 3: c = n - len(last) + max(1, int(round(len(last) * 0.5)))
    return n, c

@register("predict_keys", defaults=dict(text="Predict keys", words=None, suggestions=None, complete_last=True, accent="accent",
                                        type_from=0.18, type_to=0.75, slide_in=0.15, slide_out=0.12, height=0.38, width=1.0, align="center"))
def predict_keys(ctx, p):
    """A generic phone keyboard slides up from the bottom, types `text` one key at a time and slides away.
    It has an input row (typed text with a caret and a round send button), a strip of three word chips, three letter
    rows and a bottom row. Each key shows a pressed state and a magnified balloon. A capital first presses shift.
    The chips show completions of the word being typed. suggestions maps a prefix to three words; otherwise they come
    from words (a default list) plus the words of text. With complete_last (default), about half way through the last
    word the middle chip is tapped and the rest of the word appears at once in the accent colour.
    text: the phrase. type_from / type_to: when typing starts and ends (fractions of the effect). slide_in / slide_out:
    slide lengths (fractions). height: keyboard height as a fraction of the frame height (never more than 48%, never less than 24 px).
    accent: colour of the send button, the tapped chip and the completed word.
    width: keyboard width as a fraction of the frame width (default 1.0; use 0.7 to sit beside a side panel).
    align: "left", "center" or "right" place of a keyboard narrower than the frame."""
    F = ctx.frame; H, W = ctx.H, ctx.W; st = ctx.state; u = S.progress(ctx); text = S.normalize_newlines(p["text"])
    Hk = max(24, int(min(p["height"], 0.48) * H)); c = _cols(ctx, p)
    Wp = int(round(min(max(float(p["width"]), 0.2), 1.0) * W)); al = str(p["align"]).lower()
    px = 0 if al == "left" else (W - Wp if al == "right" else (W - Wp) // 2)
    if "_base" not in st: st["_base"] = _base(Wp, Hk, c)
    base, G = st["_base"]; P = base.copy(); keys, kh = G["keys"], G["kh"]
    n, cut = _schedule(text, p); span = max(p["type_to"] - p["type_from"], 1e-3)
    pos = (u - p["type_from"]) / (span / max(n, 1)); s = int(math.floor(pos)); frac = pos - s
    typed, tapped, done = 0, False, False
    if pos >= 0:
        if cut < n and s >= cut: typed, done, tapped = n, True, (s == cut and frac < 0.7)
        else: typed = min(s + 1, n)
    shown = text[:typed]; press = None; shift = False
    if pos >= 0 and s < min(cut, n) and frac < 0.7 and u < p["type_to"] + 1e-6:
        ch = text[s]; shift = ch.isupper(); press = "space" if ch == " " else ch.lower()
        if press not in keys: press = None
    # pressed key and balloon
    if shift: _pressed(P, "shift", keys, kh, c)
    if press: _pressed(P, press, keys, kh, c)
    # chips
    prefix = "" if done else shown.rsplit(" ", 1)[-1].lower()
    chips = [",", "", "."] if done else _suggest(prefix, p, text)
    for i, ((x, y, w, h), word) in enumerate(zip(G["chips"], chips)):
        if i == 1 and tapped: S.blit(P, S.rrect(int(w), int(h), max(2, int(kh * 0.16)), S.mix(c["accent"], (1, 1, 1), 0.25)), x, y)
        S.text(P, word, x + w / 2, y + h / 2, kh * 0.5, c["ink"], align="c")
    # input row text
    fx_, fy, fw, fh = G["field"]; fs = fh * 0.58
    cut_x = typed if not done else cut
    head_s, tail_s = shown[:cut_x], shown[cut_x:] if done else ""
    wh = S.text_w(head_s, "sans", fs); wt = S.text_w(tail_s, "sans", fs); pad = fh * 0.45; avail = fw - 2 * pad
    shift_x = min(0.0, avail - (wh + wt) - fs * 0.15)
    cv = np.zeros((int(fh), int(fw), 4), np.float32)
    S.text(cv, head_s, pad + shift_x, fh / 2, fs, c["text"]); S.text(cv, tail_s, pad + shift_x + wh, fh / 2, fs, c["accent"])
    typing = pos >= 0 and u < p["type_to"]
    if typing or int(ctx.t * 2.6) % 2 == 0:
        cx = pad + shift_x + wh + wt + fs * 0.06
        cv2.line(cv, (int(cx), int(fh * 0.24)), (int(cx), int(fh * 0.76)), (*c["text"], 1.0), max(1, int(fs * 0.07)))
    S.blit(P, cv, fx_, fy)
    # slide
    sl = ease("out_cubic", u / max(p["slide_in"], 1e-3)) * (1 - ease("in_cubic", (u - (1 - p["slide_out"])) / max(p["slide_out"], 1e-3)))
    y0 = int(round(H - Hk * sl)); out = F.copy(); h_vis = min(P.shape[0], H - y0)
    if h_vis > 0 and y0 < H:
        a = P[:h_vis, :, 3:4]; reg = out[y0:y0 + h_vis, px:px + Wp]; out[y0:y0 + h_vis, px:px + Wp] = reg * (1 - a) + P[:h_vis, :, :3] * a
    return out.astype(np.float32)

def _pressed(P, name, keys, kh, c):
    x, y, w, h, spec = keys[name]; r = max(2, int(kh * 0.16))
    col = S.mix(c["spec"], c["text"], 0.3) if spec else S.mix(c["cap"], c["bg"], 0.35)
    S.blit(P, S.rrect(int(w), int(h), r, col), x, y)
    if name == "shift": S.blit(P, _icon("shift", int(h * 0.5), S.key(c["text"]), True), x + w / 2 - h * 0.25, y + h * 0.25)
    elif len(name) == 1:
        ink = c["ink"]; S.text(P, name, x + w / 2, y + h / 2 - (kh * 0.09 if name in ",." else 0), kh * 0.7, ink, align="c")
        bw, bh = w * 1.5, h * 1.55; bx = min(max(x + w / 2 - bw / 2, 1), P.shape[1] - bw - 1); by = y - bh * 0.78
        by = max(by, 1)
        S.blit(P, S.rrect(int(bw), int(bh), int(kh * 0.2), c["cap"], border=1, border_rgb=S.mix(c["cap"], c["bg"], 0.4)), bx, by)
        S.text(P, name, bx + bw / 2, by + bh * 0.42, kh * 1.05, ink, align="c")
