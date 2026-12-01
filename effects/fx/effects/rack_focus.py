import math
import numpy as np, cv2
from ..core import register
from ..anim import ease, clamp
from ..compose import zoom_about
from ._scene import progress

_GAMMA = 2.2

def _soft(frame, weight, sigma, bloom):
    """Blur `frame` using only pixels where `weight` is high (no colour bleed from the other side).
    Blurs in linear-ish light so bright lamps stay bright, then adds a little bloom."""
    H, W = frame.shape[:2]
    f = max(1, int(sigma // 3)); sw, sh = max(8, W // f), max(8, H // f); sg = max(0.3, sigma / f)
    lin = np.power(np.clip(frame, 0, 1), _GAMMA)
    w = np.clip(weight, 0, 1).astype(np.float32)
    ls = cv2.resize(lin * w[..., None], (sw, sh), interpolation=cv2.INTER_AREA)
    ws = cv2.resize(w, (sw, sh), interpolation=cv2.INTER_AREA)
    ls = cv2.GaussianBlur(ls, (0, 0), sg); ws = cv2.GaussianBlur(ws, (0, 0), sg)
    soft = ls / np.maximum(ws[..., None], 1e-3)
    # pixels with (almost) no weight nearby fall back to a plain blur so there is never a hole
    plain = cv2.GaussianBlur(cv2.resize(lin, (sw, sh), interpolation=cv2.INTER_AREA), (0, 0), sg)
    k = np.clip(ws * 8, 0, 1)[..., None]
    soft = soft * k + plain * (1 - k)
    if bloom > 0:
        hi = np.clip(soft - 0.55, 0, None); soft = soft + cv2.GaussianBlur(hi, (0, 0), sg * 1.6) * bloom
    soft = np.power(np.clip(soft, 0, 1), 1 / _GAMMA)
    return cv2.resize(soft, (W, H), interpolation=cv2.INTER_CUBIC)

@register("rack_focus", defaults=dict(mode="to_subject", amount=0.022, breathe=1.02, bloom=0.6, ramp=0.6, feather=1.5))
def rack_focus(ctx, p):
    """A lens focus pull. The room goes soft while the subject stays sharp.
    mode: "to_subject" (room blur grows from 0 to the maximum and stays), "to_room" (the subject goes soft and the
    room stays sharp), "pulse" (soft at the middle of the effect, sharp again at the end).
    amount: biggest blur radius as a fraction of the short side. breathe: tiny zoom (1.0 to this value) tied to the
    blur, like a real lens. bloom: how much bright lamps spread into soft discs (0 = none).
    ramp: share of the effect (0..1) used to reach full blur. feather: pixels of soft edge on the subject.
    The blur is a matte-normalised blur (no colour bleeds across the subject edge). In "pulse" mode the last rendered frame is sharp."""
    F, m = ctx.frame, ctx.mask; H, W = ctx.H, ctx.W; S = min(W, H); u = progress(ctx)
    mode = p["mode"]
    if mode == "pulse": b = math.sin(math.pi * clamp(u)) ** 0.8
    else: b = ease("in_out_cubic", u / max(1e-3, p["ramp"]))
    sigma = float(p["amount"]) * S * b
    if sigma < 0.25: return F.copy()
    ma = cv2.GaussianBlur(m, (0, 0), p["feather"]) if p["feather"] > 0 else m
    a = np.clip(ma, 0, 1)[..., None]
    if mode == "to_room":
        soft = _soft(F, np.clip(m, 0, 1), sigma, p["bloom"] * b)
        out = F * (1 - a) + soft * a
    else:
        soft = _soft(F, 1.0 - np.clip(m, 0, 1), sigma, p["bloom"] * b)
        out = soft * (1 - a) + F * a
    k = 1.0 + (float(p["breathe"]) - 1.0) * b
    if abs(k - 1) > 1e-4: out = zoom_about(out.astype(np.float32), k, W / 2, H / 2)
    return np.clip(out, 0, 1).astype(np.float32)
