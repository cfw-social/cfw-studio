"""Tests for the g4 effects: shot_index, head_stack, code_body, rack_focus, blade_slice (synthetic frames, no models)."""
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx
from fx.palette import load_palette
from fx.effects import shot_index, head_stack, code_body, rack_focus, blade_slice  # noqa: F401  (registers them)

NAMES = ["shot_index", "head_stack", "code_body", "rack_focus", "blade_slice"]
SIZES = [(270, 480), (320, 320), (480, 270)]
DUR = 2.0

def person(W, H, dx=0):
    """Head-and-shoulders matte scaled to the frame."""
    m = np.zeros((H, W), np.float32); s = min(W, H)
    cv2.ellipse(m, (int(W / 2 + dx), int(H * 0.36)), (int(s * 0.11), int(s * 0.14)), 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (int(W / 2 + dx), int(H * 0.8)), (int(s * 0.36), int(s * 0.3)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.2)

def textured(W, H, seed=1):
    """Gradient plus fine noise, so blur and text changes are measurable."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    f = np.dstack([xx / W, yy / H, np.full((H, W), 0.45, np.float32)]) * 0.6 + 0.2
    n = cv2.GaussianBlur(r.random((H, W)).astype(np.float32), (0, 0), 0.8); n = (n - n.mean()) / n.std() * 0.08
    return np.clip(f + n[..., None], 0, 1).astype(np.float32)

PAL = load_palette()

def flat(W, H, v=(0.1, 0.1, 0.12)):
    f = np.zeros((H, W, 3), np.float32); f[...] = v; return f

def smooth(W, H):
    """A soft gradient: no detail of its own, so any detail in the output comes from the effect."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    return (np.dstack([xx / W, yy / H, np.full((H, W), 0.5, np.float32)]) * 0.5 + 0.25).astype(np.float32)

def run(name, W, H, u, params=None, mask=None, F=None, state=None, steps=1):
    """Render frame(s) up to time u*DUR with a persistent state, return the last (out, F, mask)."""
    F = textured(W, H) if F is None else F; m = person(W, H) if mask is None else mask
    st = {} if state is None else state; out = None; t_end = u * DUR
    ts = [t_end] if steps == 1 else list(np.linspace(max(0, t_end - 0.3), t_end, steps))
    for i, t in enumerate(ts):
        out = fx.apply_frame(name, F, F, m, t, DUR, i, 30, PAL, params or {}, st)
    return out, F, m

def hf(img):
    """High-frequency energy of an image (mean abs Laplacian)."""
    g = img.mean(2) if img.ndim == 3 else img
    return float(np.abs(cv2.Laplacian(g, cv2.CV_32F)).mean())

# ---------------------------------------------------------------- generic
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", SIZES)
def test_runs_with_defaults(name, W, H):
    for u in (0.0, 0.5, 1.0):
        F = textured(W, H); m = person(W, H); F0, m0 = F.copy(), m.copy()
        out, _, _ = run(name, W, H, u, F=F, mask=m)
        assert out.shape == F.shape and np.isfinite(out).all()
        assert out.min() >= -1e-3 and out.max() <= 1 + 1e-3
        assert np.array_equal(F, F0) and np.array_equal(m, m0)

@pytest.mark.parametrize("name", NAMES)
def test_deterministic(name):
    a = run(name, 320, 320, 0.55)[0]; b = run(name, 320, 320, 0.55)[0]
    assert np.array_equal(a, b)

@pytest.mark.parametrize("name", NAMES)
def test_empty_matte(name):
    m = np.zeros((480, 270), np.float32)
    for u in (0.1, 0.5, 0.9):
        out, F, _ = run(name, 270, 480, u, mask=m)
        assert out.shape == F.shape and np.isfinite(out).all()

# ---------------------------------------------------------------- shot_index
ITEMS = [f"Row {i}" for i in range(24)]

def panel_box(W, H):
    pw = int(round(min(0.29 * W, 0.42 * H))); x1 = W - int(round(0.015 * W)); return x1 - pw, x1

def test_shot_index_only_draws_the_panel():
    out, F, _ = run("shot_index", 320, 320, 0.5, None, F=flat(320, 320))
    x0, x1 = panel_box(320, 320)
    assert np.abs(out - F)[:, :x0 - 2].max() < 1e-6                     # nothing left of the panel
    assert np.abs(out - F)[:, x0:x1].max() > 0.1                        # the panel itself is drawn

def test_shot_index_side_left():
    out, F, _ = run("shot_index", 320, 320, 0.5, {"side": "left"}, F=flat(320, 320))
    d = np.abs(out - F).max(2); assert d[:, :150].max() > 0.1 and d[:, 200:].max() < 1e-6

def test_shot_index_active_row_moves_the_bar():
    a = run("shot_index", 320, 320, 0.5, {"items": ITEMS[:10], "active": 1}, F=flat(320, 320))[0]
    b = run("shot_index", 320, 320, 0.5, {"items": ITEMS[:10], "active": 7}, F=flat(320, 320))[0]
    x0, x1 = panel_box(320, 320)
    bright = lambda im: np.nonzero(im[:, x1 - 14].mean(1) > 0.7)[0].mean()   # rows covered by the light bar
    assert bright(b) > bright(a) + 40

def test_shot_index_slides_between_rows():
    p = {"items": ITEMS[:10], "schedule": [[0.0, 1], [1.0, 6]]}
    ys = []
    for t in (0.95, 1.02, 1.07, 1.3):
        out, F, _ = run("shot_index", 320, 320, t / DUR, p, F=flat(320, 320))
        x0, x1 = panel_box(320, 320); col = out[:, x1 - 14].mean(1); ys.append(np.nonzero(col > 0.7)[0].mean())
    assert ys[0] < ys[1] < ys[2] <= ys[3] and ys[3] - ys[0] > 40

def test_shot_index_counter_and_dot_rows_do_not_crash_and_fit_24_rows():
    items = ITEMS[:5] + [{"text": "Break", "number": False}] + ITEMS[5:24]
    out, F, _ = run("shot_index", 270, 480, 0.9, {"items": items}, F=flat(270, 480))
    x0, x1 = panel_box(270, 480); ph = np.nonzero(np.abs(out - F).max(2)[:, x0:x1].max(1) > 0.05)[0]
    assert ph.max() < 0.93 * 480                                         # all rows inside the panel

def test_shot_index_footer_chip_appears():
    p = {"footer": "More", "footer_chip_at": 1.0}
    before = run("shot_index", 320, 320, 0.3, p, F=flat(320, 320))[0]; after = run("shot_index", 320, 320, 0.8, p, F=flat(320, 320))[0]
    acc = np.array(fx.palette.colorf(PAL, "accent"))                    # accent colour of the palette
    near = lambda im: (np.abs(im - acc).max(2) < 0.08).sum()
    assert near(after) > 200 and near(before) < 20

def test_shot_index_intro_slides_in():
    a = run("shot_index", 320, 320, 0.02, {"intro": 0.5}, F=flat(320, 320))[0]; b = run("shot_index", 320, 320, 0.5, {"intro": 0.5}, F=flat(320, 320))[0]
    F = flat(320, 320); x0, _ = panel_box(320, 320)
    assert (np.abs(a - F).max(2)[:, x0:] > 0.1).sum() < (np.abs(b - F).max(2)[:, x0:] > 0.1).sum() * 0.5

# ---------------------------------------------------------------- head_stack
def test_head_stack_more_tiles_over_time():
    ch = lambda u: (np.abs(run("head_stack", 320, 320, u, steps=12)[0] - textured(320, 320)).max(2) > 0.05).sum()
    assert ch(0.8) > ch(0.07) + 800 and ch(0.07) < ch(0.55)

def test_head_stack_pile_sits_on_head_and_follows():
    W = H = 320; m = person(W, H); top = int(H * 0.36 - min(W, H) * 0.14)
    st = {}; out, F, _ = run("head_stack", W, H, 0.7, mask=m, state=st, steps=14)
    d = np.abs(out - F).max(2) > 0.05
    assert d[:top + 20, W // 2 - 40:W // 2 + 40].sum() > 400                      # tiles above the head
    m2 = person(W, H, dx=40); st2 = {}; out2, _, _ = run("head_stack", W, H, 0.7, mask=m2, state=st2, steps=14)
    xs = lambda o: np.nonzero((np.abs(o - F).max(2) > 0.05)[:top + 20].any(0))[0].mean()
    assert xs(out2) > xs(out) + 10                                                # pile moves with the head

def test_head_stack_moving_matte_keeps_tile_size_and_higher_tiles_lag():
    W = H = 320; st = {}; F = textured(W, H); widths = []; DURM = 3.0
    for i in range(60):
        t = i / 30; dx = 0.0 if t < 1.2 else min(60.0, (t - 1.2) * 150) + 0.9 * np.sin(i)      # still, then a sideways move with 1 px jitter
        m = person(W, H, dx=dx)
        fx.apply_frame("head_stack", F, F, m, t, DURM, i, 30, PAL, {}, st); widths.append(st["_spr"][0].shape[1])
        if t > 1.2 and t < 1.6: xs = list(st["_x"])
    assert len(set(widths)) == 1
    assert xs[4] < xs[0] - 1.0                                                  # a higher tile trails behind the lower one while the head moves

def test_head_stack_second_pile_and_labels_param():
    a = run("head_stack", 320, 320, 0.75, {"second_pile": 0}, steps=12)[0]; b = run("head_stack", 320, 320, 0.75, {"second_pile": 3}, steps=12)[0]
    F = textured(320, 320); assert (np.abs(b - F).max(2) > 0.05).sum() > (np.abs(a - F).max(2) > 0.05).sum() + 500
    c = run("head_stack", 320, 320, 0.75, {"labels": ["A"], "second_pile": 0}, steps=12)[0]
    assert (np.abs(c - F).max(2) > 0.05).sum() < (np.abs(a - F).max(2) > 0.05).sum()

def test_head_stack_tumbles_off_at_the_end():
    F = textured(320, 320)
    mid = (np.abs(run("head_stack", 320, 320, 0.7, steps=12)[0] - F).max(2) > 0.05).sum()
    end = (np.abs(run("head_stack", 320, 320, 1.0, steps=12)[0] - F).max(2) > 0.05).sum()
    assert end < 0.05 * mid and np.abs(run("head_stack", 320, 320, 1.0, steps=12)[0] - F).max() < 0.02

# ---------------------------------------------------------------- code_body
def test_code_body_replaces_the_subject_with_text_and_dims_the_room():
    out, F, m = run("code_body", 320, 320, 0.55, F=smooth(320, 320)); inside = m > 0.95; outside = m < 0.01
    assert out[outside].mean() < 0.4 * F[outside].mean()                          # the room is dimmed
    assert hf(out * inside[..., None]) > 2.5 * hf(F * inside[..., None])          # text on the subject = lots of detail

def test_code_body_whole_figure_is_there_from_the_first_frame():
    m = person(320, 320) > 0.95; first = run("code_body", 320, 320, 0.0, F=smooth(320, 320))[0]
    low = np.zeros((320, 320), bool); low[230:300] = True; low &= m
    assert hf(first * low[..., None]) > 1.0 * hf(smooth(320, 320) * low[..., None]) + 0.01       # the lower body already carries text at t = 0

def test_code_body_scan_line_passes_over_the_figure():
    sc = {"scan": "#0000ff", "tint": ["#808080", "#808080"], "scan_lines": 0.0, "scroll": 0.0}
    a = run("code_body", 320, 320, 0.075, sc, F=smooth(320, 320))[0]; b = run("code_body", 320, 320, 0.2, sc, F=smooth(320, 320))[0]
    def row(im): d = im[..., 2] - im[..., 0]; return int(np.argmax((d * (person(320, 320) > 0.5)).sum(1)))
    assert row(b) > row(a) + 20                                                     # the bright line moves down

def test_code_body_bright_figure_on_a_dark_room():
    out, F, m = run("code_body", 320, 320, 0.6, {"tint": ["#ffffff", "#ffffff"]}, F=smooth(320, 320)); inside = m > 0.95
    assert out[inside].max() > 0.95 and np.percentile(out[inside].max(1), 90) > 0.6      # the glyph peaks are bright, whatever the font
    assert out[m < 0.01].mean() < 0.2                                                    # the room outside the figure is dark

def test_code_body_odd_characters_do_not_crash():
    out = run("code_body", 160, 160, 0.4, {"code": 'const s = "caf\u00e9";\n\tx = 1;\u2603'}, F=smooth(160, 160))[0]
    assert np.isfinite(out).all()
    from fx.effects import code_body as cb
    t = cb._tape('caf\u00e9\t\u2603', 12, 0)
    assert t[0][3] == ord("?") - 32 and t[0][4] == 0 and t[0][5] == ord("?") - 32 and not t.flags.writeable

def _row_pitch(img, m):
    """Dominant row pitch in px: autocorrelation peak of the row sums inside the figure."""
    ys, xs = np.where(m); g = img.mean(2)[ys.min():ys.max(), xs.min() + 20:xs.max() - 20]
    r = g.mean(1); r = r - r.mean(); ac = np.correlate(r, r, "full")[len(r) - 1:]; ac[:2] = 0
    lo = 3; k = lo + int(np.argmax(ac[lo:40])); return k

def test_code_body_fine_phase_has_smaller_cells_than_coarse():
    m = person(320, 320) > 0.95; prm = {"scroll": 0.0, "scan_lines": 0.0}
    coarse = run("code_body", 320, 320, 0.2, prm, F=smooth(320, 320))[0]; fine = run("code_body", 320, 320, 0.6, prm, F=smooth(320, 320))[0]
    pc, pf = _row_pitch(coarse, m), _row_pitch(fine, m)
    assert pc > 1.8 * pf, (pc, pf)
    off = run("code_body", 320, 320, 0.6, dict(prm, fine_at=2.0), F=smooth(320, 320))[0]           # fine phase switched off: pitch stays coarse
    assert _row_pitch(off, m) > 1.8 * pf

def test_code_body_resolves_back_to_the_real_picture():
    out, F, _ = run("code_body", 320, 320, 1.0, F=smooth(320, 320)); assert np.abs(out - F).max() < 1e-4
    out9, _, _ = run("code_body", 320, 320, 0.95, F=smooth(320, 320)); assert np.abs(out9 - F).mean() < 0.1

def test_code_body_tint_param_recolours_cells():
    r = run("code_body", 320, 320, 0.55, {"tint": ["#ff0000", "#ff0000"]}, F=smooth(320, 320))[0]; m = person(320, 320) > 0.95
    assert r[m][:, 0].mean() > 3 * r[m][:, 2].mean()

# ---------------------------------------------------------------- rack_focus
def test_rack_focus_blurs_room_keeps_subject():
    out, F, m = run("rack_focus", 320, 320, 1.0, {"breathe": 1.0}); inner = cv2.erode((m > 0.5).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    outer = cv2.dilate((m > 0.01).astype(np.uint8), np.ones((15, 15), np.uint8)) == 0
    assert hf(out * outer[..., None]) < 0.5 * hf(F * outer[..., None])
    assert np.abs(out - F)[inner].max() < 0.02

def test_rack_focus_to_room_blurs_subject():
    out, F, m = run("rack_focus", 320, 320, 1.0, {"mode": "to_room", "breathe": 1.0}); inner = cv2.erode((m > 0.5).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    outer = cv2.dilate((m > 0.01).astype(np.uint8), np.ones((15, 15), np.uint8)) == 0
    assert hf(out * inner[..., None]) < 0.6 * hf(F * inner[..., None]) and np.abs(out - F)[outer].max() < 0.02

def test_rack_focus_pulse_returns_sharp():
    mid, F, m = run("rack_focus", 320, 320, 0.5, {"mode": "pulse"}); end, _, _ = run("rack_focus", 320, 320, 1.0, {"mode": "pulse"})
    assert hf(mid) < 0.6 * hf(F) and np.abs(end - F).max() < 1e-3

def test_rack_focus_amount_and_breathing():
    a = run("rack_focus", 320, 320, 1.0, {"amount": 0.006, "breathe": 1.0})[0]; b = run("rack_focus", 320, 320, 1.0, {"amount": 0.03, "breathe": 1.0})[0]
    assert hf(b) < hf(a)
    z = run("rack_focus", 320, 320, 1.0, {"amount": 0.0001, "breathe": 1.0})[0]; zb = run("rack_focus", 320, 320, 1.0, {"amount": 0.02, "breathe": 1.08})[0]
    assert np.abs(zb - z).mean() > np.abs(run("rack_focus", 320, 320, 1.0, {"amount": 0.02, "breathe": 1.0})[0] - z).mean()

# ---------------------------------------------------------------- blade_slice
def test_blade_slice_line_then_split_then_back():
    F = textured(320, 320)
    line = run("blade_slice", 320, 320, 0.12)[0]; split = run("blade_slice", 320, 320, 0.4)[0]; back = run("blade_slice", 320, 320, 1.0)[0]
    assert 0 < (np.abs(line - F).max(2) > 0.2).sum() < 3000                      # a thin line only
    assert (np.abs(split - F).max(2) > 0.05).mean() > 0.5                         # both halves have moved
    assert np.abs(back - F).max() < 1e-4

def test_blade_slice_halves_slide_opposite_ways_along_the_cut():
    F = textured(320, 320); out = run("blade_slice", 320, 320, 0.4, {"angle": 0.0, "through": [0.5, 0.5], "spread": 0.0, "offset": 0.1})[0]
    top, bot = out[40:120], out[200:280]; k = 32
    ft, fb = F[40:120], F[200:280]
    best = lambda a, f: int(np.argmin([np.abs(a[:, 80:240] - np.roll(f, s, axis=1)[:, 80:240]).mean() for s in range(-k, k + 1)])) - k
    st_, sb = best(top, ft), best(bot, fb)
    assert st_ > 10 and sb < -10                                                  # upper moves right, lower moves left (angle 0 cut)

def test_blade_slice_gap_colour_param():
    kw = {"angle": 0.0, "through": [0.5, 0.5], "offset": 0.2, "gap_dark": 0.0}
    out = run("blade_slice", 320, 320, 0.45, {**kw, "gap": "#00ff00"})[0]
    assert (out[:, :, 1] > 0.9)[:, :4].sum() + (out[:, :, 1] > 0.9)[:, -4:].sum() > 100       # exposed strips show the gap colour

def test_blade_slice_through_param_moves_the_cut():
    a = run("blade_slice", 320, 320, 0.12, {"through": [0.5, 0.25], "angle": 0.0})[0]; b = run("blade_slice", 320, 320, 0.12, {"through": [0.5, 0.75], "angle": 0.0})[0]
    F = textured(320, 320); ra = np.nonzero((np.abs(a - F).max(2) > 0.2).any(1))[0].mean(); rb = np.nonzero((np.abs(b - F).max(2) > 0.2).any(1))[0].mean()
    assert rb > ra + 100


# ---------------------------------------------------------------- shot_index layout, chip and outro; code_body brightness
def test_shot_index_panel_uses_the_bg_role_colour_not_a_darker_one():
    out, F, _ = run("shot_index", 320, 320, 0.5, {"items": ITEMS[:6], "active": 0}, F=flat(320, 320, (0.0, 0.0, 0.0)))
    bg = np.array(fx.palette.colorf(PAL, "bg")); x0, x1 = panel_box(320, 320)
    inner = out[int(0.07 * 320) + 3:int(0.07 * 320) + 8, x0 + 20:x0 + 24].reshape(-1, 3).mean(0)
    assert np.abs(inner - bg * 0.95).max() < 0.03                                          # ~ the role colour at 95 %

def test_shot_index_fills_the_panel_height_with_many_rows():
    items = [f"Effect {i:02d}" for i in range(21)]
    out, F, _ = run("shot_index", 1080, 1080, 0.5, {"items": items, "active": 3}, F=flat(1080, 1080))
    rows = np.nonzero(np.abs(out - F).max(2)[:, 760:1060].max(1) > 0.05)[0]
    assert rows.min() <= 0.075 * 1080 and rows.max() >= 0.9 * 1080                          # panel runs ~y 0.07 .. 0.93

def test_shot_index_row_text_is_large():
    items = [f"Effect {i:02d}" for i in range(21)]
    out, F, _ = run("shot_index", 1080, 1080, 0.5, {"items": items, "active": 3}, F=flat(1080, 1080))
    pitch = 0.86 * 1080 / 21; pan = out[:, 740:1060]
    row = pan[int(0.07 * 1080 + 36 + 8 * pitch):int(0.07 * 1080 + 36 + 9 * pitch)]          # one upcoming row
    ink = np.nonzero((row.max(2) > 0.5).any(1))[0]
    assert (ink.max() - ink.min()) > 0.4 * pitch                                           # glyph height is a good share of the pitch

def test_shot_index_negative_chip_time_means_already_a_chip_without_a_pop():
    p = {"footer": "More", "footer_chip_at": -5.0, "active": 0}
    a = run("shot_index", 320, 320, 0.05, p, F=flat(320, 320))[0]; b = run("shot_index", 320, 320, 0.9, p, F=flat(320, 320))[0]
    acc = np.array(fx.palette.colorf(PAL, "accent"))
    assert (np.abs(a - acc).max(2) < 0.08).sum() > 200 and np.array_equal(a, b)

def test_code_body_is_bright_from_the_first_frame_and_in_both_phases():
    m = person(320, 320) > 0.95; m[int(320 * 0.4):] = False                              # the head rows (typed from the first frame)
    for u in (0.0, 0.1, 0.6):
        out = run("code_body", 320, 320, u, F=smooth(320, 320))[0]
        assert out[m].mean() > 0.2, u                                                      # a bright figure, not a near-black one
    assert run("code_body", 320, 320, 0.0, F=smooth(320, 320))[0][m].max() > 0.5

def test_blade_slice_default_cut_passes_through_the_neck():
    from fx.effects._scene import head
    W = H = 320; m = person(W, H); F = textured(W, H)
    a = run("blade_slice", W, H, 0.12, {"angle": 0.0}, mask=m)[0]
    rows = np.nonzero((np.abs(a - F).max(2) > 0.2).any(1))[0]
    c = type("C", (), dict(mask=m, W=W, H=H, state={}))()
    hx, hy, hw, hh = head(c)
    assert abs(rows.mean() - (hy + 0.85 * hh)) < 0.03 * H                                  # the hairline sits at the neck
    assert rows.mean() > H * 0.36 + 0.5 * hh * 0.5                                         # clearly below the head centre
    b = run("blade_slice", W, H, 0.12, {"angle": 0.0}, mask=np.zeros((H, W), np.float32))[0]
    rb = np.nonzero((np.abs(b - F).max(2) > 0.2).any(1))[0]; assert abs(rb.mean() - H / 2) < 4   # no subject: frame centre


# ---------------------------------------------------------------- window end, odd sizes, extreme params
def _last_rendered(name, W=160, H=160, params=None, dur=2.5, fps=30):
    """Render every frame of a window with the engine's real timing (last frame at t = dur - 1/fps); return (last_out, F)."""
    F = textured(W, H); m = person(W, H); st = {}; out = None
    for i in range(int(round(dur * fps))):
        out = fx.apply_frame(name, F, F, m, i / fps, dur, i, fps, PAL, params or {}, st)
    return out, F

@pytest.mark.parametrize("name", ["code_body", "blade_slice", "head_stack", "rack_focus"])
def test_last_rendered_frame_is_back_to_the_plain_frame(name):
    out, F = _last_rendered(name, params={"mode": "pulse"} if name == "rack_focus" else None)
    assert np.abs(out - F).max() < 1e-3

def test_shot_index_outro_slides_the_panel_out_by_the_last_frame():
    out, F = _last_rendered("shot_index", params={"outro": 0.5})
    assert np.abs(out - F).max() < 1e-3

EXTREME = {
    "shot_index": [dict(items=[]), dict(items=["Only"]), dict(items=["A very long line of text " * 6] * 3), dict(title="", footer="x"), dict(width=0.9), dict(side="left", intro=0.5, outro=0.5)],
    "head_stack": [dict(labels=[]), dict(labels=["One"], second_pile=0), dict(labels=["A very long tile label indeed " * 5]), dict(second_pile=0, ghosts=0), dict(fall=0.0)],
    "code_body": [dict(code=""), dict(code="\t"), dict(code='const s = "café"; ☃'), dict(code="x" * 3000), dict(coarse=1, fine=1), dict(intro=0.0)],
    "rack_focus": [dict(amount=0.0), dict(mode="pulse"), dict(mode="to_room"), dict(feather=0)],
    "blade_slice": [dict(offset=0.0), dict(through=[0.0, 0.0]), dict(through=[1.0, 1.0], angle=90.0), dict(draw=0.0)],
}

@pytest.mark.parametrize("name", NAMES)
def test_odd_size_and_extreme_params_do_not_raise(name):
    W, H = 333, 517
    for prm in [{}] + EXTREME[name]:
        for u in (0.0, 0.5, 1.0):
            out = run(name, W, H, u, prm, F=textured(W, H), mask=person(W, H))[0]
            assert out.shape == (H, W, 3) and np.isfinite(out).all(), (name, prm, u)


def test_code_body_fine_phase_keeps_dark_features_on_bright_skin():
    W = H = 320; m = person(W, H); F = np.full((H, W, 3), 0.1, np.float32)
    F[m > 0.5] = 0.85                                                  # bright skin
    F[104:114, :][m[104:114, :] > 0.5] = 0.1                           # a dark horizontal band (eyes)
    out = run("code_body", W, H, 0.6, {"tint": ["#ffffff", "#ffffff"], "scroll": 0.0, "scan_lines": 0.0}, F=F, mask=m)[0].mean(2)
    band = np.percentile(out[106:112, 125:195], 90); skin = np.percentile(out[122:140, 125:195], 90)     # glyph peaks, so the gaps between glyphs do not blur the comparison
    assert skin - band >= 0.3, (skin, band)
    assert skin > 0.6                                                  # bright figure on near-black


def test_code_body_fine_phase_dark_clothing_is_still_bright():
    W = H = 320; m = person(W, H); r = np.random.default_rng(3)
    F = np.clip(0.08 + 0.01 * r.standard_normal((H, W, 1)), 0, 1).repeat(3, 2).astype(np.float32)
    out = run("code_body", W, H, 0.6, {"tint": ["#ffffff", "#ffffff"], "scroll": 0.0, "scan_lines": 0.0}, F=F, mask=m)[0].mean(2)
    body = (m > 0.95); body[:int(H * 0.6)] = False
    assert out[body].mean() > 0.3


def _fine_body_mean(centre, curve):
    """Mean fine-phase brightness over the lower body, for a body whose luminance is centred at `centre`.

    Every call uses the same pattern (the same cell ranking); only the exposure and its curve differ."""
    W = H = 320; m = person(W, H); r = np.random.default_rng(5)
    g = cv2.GaussianBlur(r.standard_normal((H, W)).astype(np.float32), (0, 0), 3.0)
    q = (np.argsort(np.argsort(g.ravel())).reshape(H, W) / (H * W - 1.0)).astype(np.float32)        # rank pattern 0..1
    lum = centre + 0.3 * (curve(q) - curve(q).mean()) / max(1e-6, np.ptp(curve(q)))                   # same ordering, different exposure
    F = np.full((H, W, 3), 0.05, np.float32); F[m > 0.5] = np.clip(lum, 0, 1)[m > 0.5][:, None]
    out = run("code_body", W, H, 0.6, {"tint": ["#ffffff", "#ffffff"], "scroll": 0.0, "scan_lines": 0.0}, F=F, mask=m)[0].mean(2)
    body = m > 0.95; body[:int(H * 0.6)] = False
    return float(out[body].mean())


def test_code_body_fine_phase_brightness_does_not_depend_on_exposure():
    dark = _fine_body_mean(0.08, lambda q: q ** 4); light = _fine_body_mean(0.6, lambda q: q ** 0.4)
    assert dark > 0.3 and light > 0.3
    assert abs(dark - light) < 0.08, (dark, light)                       # rank per region: a value-based mapping would not give the same brightness
