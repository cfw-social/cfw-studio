"""comment_drop: a big word drops into a comment box, gets posted, and replies arrive with hearts."""
import functools, math
import numpy as np, cv2
from ..anim import ease, clamp, lerp
from ..core import register
from . import _scene as S

def _rich(L, s, nbold, x, cy, size, rgb, op=1.0):
    """Draw s with its first nbold characters in bold."""
    nb = min(nbold, len(s)); a, b = s[:nb], s[nb:]
    S.text(L, a, x, cy, size, rgb, "sans-bold", op=op)
    S.text(L, b, x + (S.text_w(a, "sans-bold", size) if a else 0), cy, size, rgb, "sans", op=op)

def _soft_shadow(g, rgb):
    """Glyph sprite with a soft dark shadow baked in, so a light word reads on a bright room without a stroke."""
    pad = max(4, int(g.shape[0] * 0.15))
    return S.shadowed(g, rgb, pad, max(1, pad // 3), max(1.0, pad * 0.35), 0.7)

def _fit_text(s, size, room, kind="sans-bold", floor=0.55):
    """Fit `s` into `room` px: shrink the size down to `floor` x size, then cut with "..." to fit. Returns (text, scale)."""
    sc = min(1.0, room / max(1.0, S.text_w(s, kind, size)))
    if sc >= floor or not s: return s, max(sc, floor) if s else 1.0
    sc = floor; fs = size * sc
    if S.text_w(s, kind, fs) <= room: return s, sc
    lo, hi = 0, len(s)                                         # longest prefix whose "..." form fits
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if S.text_w(s[:mid].rstrip() + "...", kind, fs) <= room: lo = mid
        else: hi = mid - 1
    return s[:lo].rstrip() + "...", sc

@functools.lru_cache(maxsize=64)
def _avatar(d, bg, fg):
    ss = 3; n = d * ss; m = np.zeros((n, n), np.uint8); sil = np.zeros((n, n), np.uint8)
    cv2.circle(m, (n // 2, n // 2), n // 2 - 1, 255, -1, cv2.LINE_AA)
    cv2.circle(sil, (n // 2, int(n * 0.40)), int(n * 0.17), 255, -1, cv2.LINE_AA)
    cv2.ellipse(sil, (n // 2, int(n * 0.98)), (int(n * 0.34), int(n * 0.36)), 0, 0, 360, 255, -1, cv2.LINE_AA)
    a = cv2.resize(m, (d, d), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    f = cv2.resize(cv2.bitwise_and(sil, m), (d, d), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    s = np.empty((d, d, 4), np.float32); s[..., :3] = np.array(bg, np.float32) * (1 - f[..., None]) + np.array(fg, np.float32) * f[..., None]
    s[..., 3] = a; s.setflags(write=False)
    return s

@functools.lru_cache(maxsize=64)
def _heart(size, rgb, filled):
    ss = 4; n = size * ss; t = np.linspace(0, 2 * np.pi, 120)
    x = 16 * np.sin(t) ** 3; y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    pts = np.stack([x / 34 + 0.5, y / 34 + 0.47], 1) * n; pts = pts.astype(np.int32)
    m = np.zeros((n, n), np.uint8)
    if filled: cv2.fillPoly(m, [pts], 255)
    else: cv2.polylines(m, [pts], True, 255, max(2, int(n * 0.07)), cv2.LINE_AA)
    s = np.empty((size, size, 4), np.float32); s[..., :3] = rgb
    s[..., 3] = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    s.setflags(write=False)
    return s

@functools.lru_cache(maxsize=64)
def _shadow(w, h, r, strength):
    pad = max(6, int(h * 0.35)); a = np.zeros((h + 2 * pad, w + 2 * pad), np.float32)
    a[pad:pad + h, pad:pad + w] = S.rrect(w, h, r, (0, 0, 0))[..., 3]
    a = cv2.GaussianBlur(a, (0, 0), pad * 0.4) * strength
    s = np.zeros(a.shape + (4,), np.float32); s[..., 3] = a; s.setflags(write=False)
    return s, pad

def _put_heart(C, cx, cy, size, c, scale=1.0, fill=0.0):
    """Heart centred at (cx, cy) on canvas C: outline in grey, red fill fading in with `fill`."""
    d = max(4, int(size * scale))
    S.blit(C, _heart(d, S.key(c["grey"]), False), cx - d / 2, cy - d / 2)
    if fill > 0: S.blit(C, _heart(d, S.key(c["hot"]), True), cx - d / 2, cy - d / 2, fill)

def _posted(c, w, unit, handle, comment, nbold, count, hscale, fill, tsc=1.0, time_label="now"):
    """Posted-comment content on a card canvas of size (w, 1.1 unit)."""
    h = int(unit * 1.1); C = S.rrect(int(w), h, int(unit * 0.22), c["paper"])
    dsz = max(6, int(unit * 0.5)); S.blit(C, _avatar(dsz, S.key(c["avbg"]), S.key(c["avfg"])), unit * 0.22, unit * 0.1)
    tx = unit * 0.22 + dsz + unit * 0.2
    hw = S.text(C, handle, tx, unit * 0.32, unit * 0.25, c["ink"], "sans-bold")
    S.text(C, time_label, tx + hw + unit * 0.16, unit * 0.32, unit * 0.23, c["grey"], "sans")
    _rich(C, comment, nbold, tx, unit * 0.78, unit * 0.34 * tsc, c["ink"])
    hx = w - unit * 0.5; _put_heart(C, hx, unit * 0.36, unit * 0.34, c, hscale, fill)
    if count is not None: S.text(C, str(count), hx, unit * 0.8, unit * 0.22, c["ink"], "sans-bold", "c")
    return C

@register("comment_drop", defaults=dict(word="HELLO", comment=None, placeholder="Add a comment...", handle="you", likes=4,
                                        replies=None, y=0.15, word_color="text", post_label="Post", width=0.6, x=None, story=None,
                                        time_label="now", reply_handle="someone"))
def comment_drop(ctx, p):
    """A big bold word falls from the top edge into a comment box (it squashes on landing and shrinks into the field),
    the comment is typed and posted, then replies slide in with hearts.
    word: the big word. comment: the text that gets typed (default: word + " to join in"). placeholder: grey hint in the
    empty field. handle: name on the posted comment. likes: the like count the heart ticks up to.
    replies: list of {"handle", "text", optional "likes"} (default: one reply that repeats the word).
    y: top of the comment box as a fraction of the frame height. word_color: colour of the big word. post_label: text on
    the post button. width: width of the cards as a fraction of the frame width. x: left edge of the cards as a fraction
    of the frame width (default: centred). story: seconds the four phases take (default null = min(effect length, 2.4 s));
    after that the cards simply stay until the final fade. Timing as fractions of the story: drop 0 to 0.2, typing 0.2 to
    0.4, posted 0.4 to 0.55, replies 0.55 to 0.8, hold. Everything fades over the last 10 percent of the effect.
    time_label: the small grey time text on a posted comment (default "now"). reply_handle: name for the default reply and
    for any reply without a "handle" (default "someone").
    The big word is plain bold sans, about 7 percent of the shorter frame side tall, fully in frame while it falls;
    the comment text is shrunk (down to about 55 percent of its normal size) so it never runs under the heart or the
    post button, and then cut with "..." when it still does not fit."""
    F = ctx.frame; H, W = ctx.H, ctx.W; S_ = min(W, H)
    T = float(p["story"]) if p["story"] is not None else min(float(ctx.dur), 2.4)
    Te = T - 1.0 / ctx.fps if T >= ctx.dur - 1e-6 else T                       # a story as long as the effect ends on its last rendered frame
    u = 1.0 if Te <= 1e-6 else clamp(ctx.t / Te)                               # story progress: the four phases run on this
    word = str(p["word"]); comment = str(p["comment"] if p["comment"] is not None else word + " to join in")
    replies = p["replies"] if p["replies"] is not None else [{"handle": str(p["reply_handle"]), "text": word}]
    ink, paper = S.rgbf(ctx, "outline"), S.rgbf(ctx, "paper"); acc = S.rgbf(ctx, "accent")
    c = dict(ink=ink, paper=paper, grey=S.mix(ink, paper, 0.55), hot=S.rgbf(ctx, "hot"),
             avbg=S.mix(acc, paper, 0.3), avfg=S.mix(paper, (1, 1, 1), 0.5))
    cw = max(40, int(round(min(max(float(p["width"]), 0.1), 1.0) * W))); ch = int(min(0.11 * S_, 0.2 * cw))
    cx0 = (W - cw) / 2 if p["x"] is None else min(max(float(p["x"]), 0.0), 1.0) * W; cy0 = p["y"] * H
    op = clamp((1 - S.progress(ctx)) / 0.10, 0, 1)
    L = np.zeros((H, W, 4), np.float32)
    n0 = len(word) if comment.startswith(word) else 0
    # ---- card geometry
    pc = ease("in_out_cubic", (u - 0.40) / 0.15)                       # field -> posted
    unit = ch; hcur = lerp(ch, unit * 1.1, pc); ycur = cy0 - pc * 0.15 * ch
    hi = max(8, int(round(hcur)))
    card = S.rrect(cw, hi, int(ch * 0.22), c["paper"])
    # field contents (fade out during phase C)
    fo = 1 - clamp((u - 0.40) / 0.08, 0, 1)
    fcy = hi / 2; dsz = max(6, int(ch * 0.62)); pad = ch * 0.2
    avc = (pad, fcy - dsz / 2)
    field = np.zeros((hi, cw, 4), np.float32)
    S.blit(field, _avatar(dsz, S.key(c["avbg"]), S.key(c["avfg"])), avc[0], avc[1])
    tx = pad + dsz + ch * 0.2
    ps = ch * 0.3; pw = S.text_w(str(p["post_label"]), "sans-bold", ps) + ps * 1.8; ph = ch * 0.56
    room = min(cw - tx - pw - pad * 2.0, cw - tx - unit * 0.28 - unit * 0.75)      # field: up to the post button; posted: up to the heart
    comment, tsc = _fit_text(comment, ch * 0.34, room); fs = ch * 0.34 * tsc
    n0 = min(n0, len(comment))
    # typed text
    if u < 0.2: typed = word if u > 0.15 else ""; wop = ease("in_out_cubic", (u - 0.15) / 0.05)
    elif u < 0.36:
        k = n0 + (len(comment) - n0) * ease("linear", (u - 0.2) / 0.16); typed = comment[:int(k + 1e-6)] if n0 else comment[:int(k)]; wop = 1.0
        if not n0: typed = comment[:int((len(comment)) * (u - 0.2) / 0.16)]
    else: typed, wop = comment, 1.0
    if not typed and u < 0.15: S.text(field, str(p["placeholder"]), tx, fcy, fs, c["grey"])
    _rich(field, typed, n0, tx, fcy, fs, ink, wop if u < 0.2 else 1.0)
    # post pill
    press = clamp(1 - abs((u - 0.38) / 0.025), 0, 1) if 0.355 < u < 0.405 else 0.0
    pcol = S.mix(S.rgbf(ctx, "bg"), (1, 1, 1), 0.25 * press)
    pill = S.rrect(int(pw * (1 - 0.06 * press)), int(ph * (1 - 0.06 * press)), int(ph / 2), pcol)
    S.blit(field, pill, cw - pad - pw / 2 - pill.shape[1] / 2, fcy - pill.shape[0] / 2)
    S.text(field, str(p["post_label"]), cw - pad - pw / 2, fcy, ps * (1 - 0.06 * press), S.rgbf(ctx, "text"), "sans-bold", "c")
    S.blit(card, field, 0, 0, fo)
    # posted contents (fade in during phase C)
    if pc > 0:
        likes_now = int(round(int(p["likes"]) * clamp((u - 0.45) / 0.10, 0, 1)))
        pop = ease("out_back", (u - 0.44) / 0.07); fill = clamp((u - 0.45) / 0.03, 0, 1)
        P_ = _posted(c, cw, unit, str(p["handle"]), comment, n0, likes_now, lerp(0.5, 1.0, pop), fill, tsc, str(p["time_label"]))
        S.blit(card, P_[:hi, :cw], 0, 0, clamp((u - 0.42) / 0.08, 0, 1))
    sh, spad = _shadow(cw, hi, int(ch * 0.22), 0.35)
    S.blit(L, sh, cx0 - spad, ycur - spad + ch * 0.08); S.blit(L, card, cx0, ycur)
    # ---- replies
    if u > 0.55 and replies:
        ru = (u - 0.55) / 0.25; n = len(replies); ru_ = unit * 0.86
        for i, rp in enumerate(replies[:4]):
            v = ease("out_cubic", S.stagger(clamp(ru, 0, 1), i, n, 0.35))
            if v <= 0: continue
            rw = int(cw * 0.9); rh = int(ru_ * 1.1)
            rt = str(rp.get("text", "")); rl = int(rp.get("likes", 1))
            rt, rsc = _fit_text(rt, ru_ * 0.34, rw - ru_ * 0.92 - ru_ * 0.8)
            fillp = clamp((v - 0.7) / 0.3, 0, 1)
            C = _posted(c, rw, ru_, str(rp.get("handle", p["reply_handle"])), rt, len(rt), rl if fillp > 0.4 else None, lerp(0.7, 1.0, ease("out_back", fillp)), fillp, rsc, str(p["time_label"]))
            ry = ycur + unit * 1.1 + ch * 0.14 + i * (rh + ch * 0.12) + (1 - v) * ch * 0.5
            rx = cx0 + cw * 0.1 + (1 - v) * cw * 0.08
            sh2, sp2 = _shadow(rw, rh, int(ru_ * 0.22), 0.3)
            S.blit(L, sh2, rx - sp2, ry - sp2 + ch * 0.06, v); S.blit(L, C, rx, ry, v)
    # ---- the big word
    if u < 0.2:
        bsz = max(8, int(0.097 * S_)); bsz = max(8, int(bsz * min(1.0, 0.9 * W / max(1.0, S.text_w(word, "sans-bold", bsz))))); wspr = _soft_shadow(S.text_sprite(word, "sans-bold", bsz, S.rgbf(ctx, p["word_color"])), ink)      # cap height about 0.07 S
        wh_, ww_ = wspr.shape[0], wspr.shape[1]
        land_y = cy0 - wh_ * 0.35; land_x = cx0 + cw / 2
        top_y = wh_ / 2 + 0.004 * S_; land_y = max(land_y, top_y + 0.04 * S_)        # starts fully inside the frame
        if u < 0.12: y = lerp(top_y, land_y, (u / 0.12) ** 2); sx = sy = 1.0; x = land_x; wo = 1.0
        else:
            q = (u - 0.12) / 0.03
            if q <= 1: a = math.sin(math.pi * min(q, 1.0)); sx, sy = 1 + 0.22 * a, 1 - 0.28 * a; y = land_y + (1 - sy) * wh_ / 2; x = land_x; wo = 1.0
            else:
                e = ease("in_out_cubic", (u - 0.15) / 0.05); tgt = (cx0 + tx + S.text_w(word, "sans-bold", fs) / 2, cy0 + ch / 2)
                k_t = (fs * 1.1) / max(1.0, wh_ * 0.7); sx = sy = lerp(1.0, k_t, e)
                x, y = lerp(land_x, tgt[0], e), lerp(land_y, tgt[1], e); wo = 1 - clamp((e - 0.5) / 0.5, 0, 1)
        if wo > 0:
            ww2, wh2 = max(2, int(ww_ * sx)), max(2, int(wh_ * sy))
            S.blit(L, cv2.resize(np.ascontiguousarray(wspr), (ww2, wh2), interpolation=cv2.INTER_AREA if sx < 1 else cv2.INTER_LINEAR), x - ww2 / 2, y - wh2 / 2, wo)
    a = L[..., 3:4] * op
    return (F * (1 - a) + L[..., :3] * a).astype(np.float32)
