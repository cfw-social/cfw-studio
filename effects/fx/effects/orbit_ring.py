import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ._scene import head, put, put_behind, text_sprite, rgbf, stagger, shadowed, progress, normalize_newlines

_GLYPH_CACHE = 64                                                  # most glyph sprites kept per effect instance
_STEP = 1.06                                                       # glyph sizes are quantised to steps of about 6%

_TAU = 2 * math.pi


def _glyph(ch, kind, size, rgb, shade):
    """Letter sprite (straight RGBA float32) with a soft dark shadow baked in."""
    g = text_sprite(ch, kind, size, rgb); pad = max(4, int(size * 0.12))
    return shadowed(g, shade, pad, int(round(size * 0.025)), max(1.0, size * 0.035), 0.75)


def _quant(size):
    """Letter size snapped to a ~6% grid, so a slowly changing head size reuses the cached glyphs."""
    return max(12, int(round(_STEP ** round(math.log(max(size, 1)) / math.log(_STEP)))))


@register("orbit_ring", defaults=dict(text="ORBIT RING", color="text", shade="outline", font="serif", radius_x=1.25, radius_y=0.2,
                                      tilt=-8.0, y_offset=0.62, size=0.34, speed=0.45, min_scale=0.62, intro=0.25, outro=0.2))
def orbit_ring(ctx, p):
    """The letters of a phrase circle the subject's head on a tilted ellipse: letters on the near side pass in FRONT of
    the subject and are bigger and brighter, letters on the far side pass BEHIND the subject and are smaller and dimmer.
    Each letter turns edge-on as it rounds the side. Letters carry a soft dark shadow so they read on a busy room.
    text = the phrase (a space leaves a gap in the ring). color = letter colour, shade = shadow colour (role, #rrggbb or RGB).
    radius_x = half width of the ring in head widths; radius_y = half height of the ellipse in head heights.
    tilt = tilt of the ring in degrees. y_offset = how far below the head centre the ring sits, in head heights (0.6 = neck).
    size = letter height in head heights. speed = turns per second. min_scale = size of the farthest letters.
    font = a generic kind (sans, sans-bold, sans-black, serif, serif-bold, serif-italic, mono, mono-bold, hand,
    condensed), a font name from fx.text.FONTS, or the path of a font file.
    intro and outro = fractions of the effect for the stagger fade in and the fade out.
    Defaults: text "ORBIT RING", color "text", shade "outline", font "serif", radius_x 1.25, radius_y 0.2, tilt -8,
    y_offset 0.62, size 0.34, speed 0.45, min_scale 0.62, intro 0.25, outro 0.2."""
    F, M = ctx.frame, ctx.mask; st = ctx.state
    chars = list(normalize_newlines(p["text"])); n = len(chars)
    out = np.array(F, np.float32)
    if n == 0: return out
    hx, hy, hw, hh = head(ctx); cx, cy = hx, hy + p["y_offset"] * hh
    rx, ry = p["radius_x"] * hw, p["radius_y"] * hh; ta = math.radians(p["tilt"]); ct, stt = math.cos(ta), math.sin(ta)
    want = max(12, int(p["size"] * hh)); base = _quant(want); fix = want / base; col = rgbf(ctx, p["color"]); shade = rgbf(ctx, p["shade"])
    I, O = float(p["intro"]), float(p["outro"])
    u = progress(ctx)
    pin = 1.0 if I <= 0 else clamp(u / I); pout = 0.0 if O <= 0 else clamp((u - (1 - O)) / O)
    items = []
    for k, ch in enumerate(chars):
        if ch.isspace(): continue
        th = _TAU * (p["speed"] * ctx.t + k / n); z = math.sin(th)          # +1 = nearest
        ex, ey = -math.cos(th) * rx, z * ry                                 # left to right across the near side: the phrase reads forwards
        x = cx + ex * ct - ey * stt; y = cy + ex * stt + ey * ct
        a_in = ease("out_cubic", stagger(pin, k, n, 0.6)); a_out = stagger(pout, n - 1 - k, n, 0.6)
        vis = a_in * (1 - a_out)
        if vis <= 0.001: continue
        items.append((z, k, ch, x, y, vis))
    for z, k, ch, x, y, vis in sorted(items):
        key = ("_g", ch, p["font"], base, tuple(round(v, 3) for v in col), tuple(round(v, 3) for v in shade))
        cache = st.setdefault("_gc", {})
        if key not in cache:
            if len(cache) >= _GLYPH_CACHE: cache.pop(next(iter(cache)))      # drop the oldest entry
            cache[key] = _glyph(ch, p["font"], base, col, shade)
        g = cache[key]; d = (z + 1) / 2                                      # 0 far .. 1 near
        sc = (p["min_scale"] + (1 - p["min_scale"]) * d) * (0.6 + 0.4 * vis) * fix
        wf = max(0.45, abs(z))                                               # edge-on at the sides, face-on at front and back
        tw, th_ = max(2, int(g.shape[1] * sc * wf)), max(2, int(g.shape[0] * sc))
        spr = cv2.resize(g, (tw, th_), interpolation=cv2.INTER_AREA)
        spr = spr.copy(); spr[..., :3] *= 0.62 + 0.38 * d                      # far letters dimmer
        op = vis * (0.82 + 0.18 * d)
        out = put(out, spr, x, y, 1.0, 0.0, op) if z >= 0 else put_behind(out, spr, x, y, M, 1.0, 0.0, op)
    return out
