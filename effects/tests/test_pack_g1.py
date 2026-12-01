"""Tests for the g1 effects: clone_row, day_dial, orbit_ring, post_wall (synthetic frame + head-and-shoulders matte, no models)."""
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx
from fx.palette import load_palette
from fx.effects import clone_row, day_dial, orbit_ring, post_wall   # noqa: F401  (importing registers them)

NAMES = ["clone_row", "day_dial", "orbit_ring", "post_wall"]
SIZES = [(270, 480), (320, 320), (480, 270)]
DUR = 2.0
PERSON = (0.85, 0.2, 0.2)

def person(W, H, dx=0):
    """Head-and-shoulders matte sized from the frame: head near 30% height, body to the bottom."""
    m = np.zeros((H, W), np.float32); S = min(W, H)
    cx = W // 2 + dx; cv2.ellipse(m, (cx, int(H * 0.3)), (int(S * 0.11), int(S * 0.14)), 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (cx, int(H * 0.82)), (int(S * 0.36), int(H * 0.3)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.2)

def scene(W, H, mask=None):
    """Striped background with a red subject painted where the matte is."""
    m = person(W, H) if mask is None else mask
    yy, xx = np.mgrid[0:H, 0:W]; f = np.zeros((H, W, 3), np.float32)
    f[..., 0] = 0.15 + 0.1 * ((xx // 8) % 2); f[..., 1] = 0.35 + 0.1 * (yy / H); f[..., 2] = 0.5
    f = f * (1 - m[..., None]) + np.array(PERSON, np.float32) * m[..., None]
    return f.astype(np.float32), m

def run(name, W, H, t, params=None, mask=None, dur=DUR, pal=None, frames=None):
    """One fresh effect instance rendered at time t (earlier frames at 30 fps are fed first only when `frames` is set)."""
    F, M = scene(W, H, mask); F0, M0 = F.copy(), M.copy(); st = {}
    pal = load_palette(pal) if pal is not None else load_palette()
    ts = [t] if not frames else [max(0.0, t - k / 30) for k in range(frames, 0, -1)] + [t]
    for t_ in ts:
        out = fx.apply_frame(name, F, F, M, t=t_, dur=dur, i=int(round(t_ * 30)), fps=30, palette=pal, params=params or {}, state=st)
    assert np.array_equal(F, F0) and np.array_equal(M, M0), "input arrays were modified"
    return F0, M0, out

def changed(a, b, tol=1e-3): return np.abs(a - b).max(-1) > tol

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", SIZES)
def test_runs_shape_range_inputs_untouched(name, W, H):
    for t in (0.0, DUR / 2, DUR):
        F, M, out = run(name, W, H, t)
        assert out.shape == F.shape and out.dtype == np.float32 and np.isfinite(out).all()
        assert out.min() >= -1e-3 and out.max() <= 1 + 1e-3

@pytest.mark.parametrize("name", NAMES)
def test_deterministic(name):
    for t in (0.3, 1.0):
        a = run(name, 270, 480, t)[2]; b = run(name, 270, 480, t)[2]
        assert np.array_equal(a, b)

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", SIZES)
def test_empty_matte(name, W, H):
    empty = np.zeros((H, W), np.float32)
    for t in (0.0, 1.0, DUR):
        out = run(name, W, H, t, mask=empty)[2]
        assert out.shape == (H, W, 3) and np.isfinite(out).all()

@pytest.mark.parametrize("name", NAMES)
def test_dur_short_and_long(name):
    for dur in (1.2, 4.0):
        for u in (0.0, 0.5, 1.0):
            out = run(name, 320, 320, u * dur, dur=dur)[2]
            assert np.isfinite(out).all() and out.min() >= -1e-3 and out.max() <= 1 + 1e-3

# ---------------------------------------------------------------- clone_row
def test_clone_row_copies_appear_both_sides_behind_subject():
    W, H = 320, 480; F, M, out = run("clone_row", W, H, 1.0)
    d = changed(F, out); assert d.sum() > 1500
    solid = M > 0.999; assert not d[solid].any(), "real subject must stay on top, untouched"
    cols = np.nonzero(d.any(0))[0]; mid = W // 2
    assert (cols < mid - 0.25 * W).any() and (cols > mid + 0.25 * W).any(), "copies on both sides"

def test_clone_row_more_copies_later_and_noop_at_ends():
    W, H = 320, 480
    F, M, early = run("clone_row", W, H, 0.03 * DUR); a = changed(F, early).sum()
    F, M, o5 = run("clone_row", W, H, 0.5 * DUR); b = changed(F, o5).sum()
    assert b > 1.5 * a and b > 3000
    assert np.abs(run("clone_row", W, H, 0.0)[2] - F).max() < 1e-3
    assert np.abs(run("clone_row", W, H, DUR)[2] - F).max() < 1e-3

def test_clone_row_params_per_side_scale_dim():
    W, H = 320, 480
    F, M, o3 = run("clone_row", W, H, 1.0, {"per_side": 3}); F, M, o1 = run("clone_row", W, H, 1.0, {"per_side": 1})
    assert changed(F, o3).sum() > changed(F, o1).sum() * 1.2
    assert np.array_equal(run("clone_row", W, H, 1.0, {"per_side": 0})[2], F)
    F, M, bright = run("clone_row", W, H, 1.0, {"dim": 0.0, "desat": 0.0}); F, M, dark = run("clone_row", W, H, 1.0, {"dim": 0.25, "desat": 0.0})
    sel = changed(F, bright) & changed(F, dark); assert sel.sum() > 200 and dark[sel].mean() < bright[sel].mean() - 0.02

# ---------------------------------------------------------------- day_dial
def test_day_dial_turns_room_into_paper_and_keeps_subject():
    W, H = 320, 480; F, M, out = run("day_dial", W, H, 0.5 * DUR, pal={"roles": {"paper": "#f3ecdd"}, "swatches": {}})
    bg = M < 0.01; assert out[bg].mean() > F[bg].mean() + 0.2, "background becomes bright paper"
    assert np.abs(out[M > 0.999] - F[M > 0.999]).max() < 1e-3, "subject stays in full colour"
    assert out[bg].mean() > 0.7

def test_day_dial_is_original_at_start_and_end():
    W, H = 320, 480; F, M, a = run("day_dial", W, H, 0.0); assert np.abs(a - F).max() < 1e-3
    assert np.abs(run("day_dial", W, H, DUR)[2] - F).max() < 1e-3

def test_day_dial_clock_wipe_goes_clockwise_from_12():
    W, H = 320, 480; F, M, out = run("day_dial", W, H, 0.2 * DUR)              # wipe about 60% round
    hx, hy = W / 2, H * 0.3; r = 0.4 * W
    px = lambda deg: (int(hx + r * np.sin(np.radians(deg))), int(hy - r * np.cos(np.radians(deg))))
    right = px(90); lowerleft = px(200); upperleft = px(320)
    assert changed(F, out)[right[1], right[0]] or out[right[1] - 3:right[1] + 3, right[0] - 3:right[0] + 3].mean() > F[right[1], right[0]].mean() + 0.1
    assert abs(out[upperleft[1], upperleft[0]] - F[upperleft[1], upperleft[0]]).max() < 1e-3, "not yet swept"
    assert abs(out[right[1] - 20:right[1] + 20, right[0] - 20:right[0] + 20].mean() - F[right[1] - 20:right[1] + 20, right[0] - 20:right[0] + 20].mean()) > 0.1

def test_day_dial_params_word_speed_paper():
    W, H = 320, 480
    a = run("day_dial", W, H, 1.0, {"word": "day"})[2]; b = run("day_dial", W, H, 1.0, {"word": ""})[2]; assert changed(a, b).sum() > 100
    c = run("day_dial", W, H, 1.0, {"speed": 0.0})[2]; d = run("day_dial", W, H, 1.0, {"speed": 60.0})[2]; assert changed(c, d).sum() > 300
    e = run("day_dial", W, H, 1.0, {"paper": "#102030"})[2]; F, M, _ = run("day_dial", W, H, 1.0)
    assert e[M < 0.01].mean() < 0.3 and a[M < 0.01].mean() > 0.6

# ---------------------------------------------------------------- orbit_ring
def test_orbit_ring_letters_grow_in_and_change_pixels():
    W, H = 320, 480; F, M, a = run("orbit_ring", W, H, 0.05 * DUR); b = run("orbit_ring", W, H, 0.5 * DUR)[2]
    assert changed(F, b).sum() > changed(F, a).sum() * 1.5 and changed(F, b).sum() > 400
    assert np.abs(run("orbit_ring", W, H, DUR)[2] - F).max() < 1e-3, "faded out at the end"

def test_orbit_ring_far_letters_behind_near_letters_in_front():
    W, H = 320, 480; P = {"text": "O", "speed": 0.25, "size": 0.9, "radius_x": 0.0, "radius_y": 0.0, "color": "#ffffff", "shade": "#000000", "y_offset": 0.0}
    F, M, back = run("orbit_ring", W, H, 3.0, P, dur=10.0)      # th = 270 deg: z = -1, far side
    d = changed(F, back); assert d.sum() > 100 and not d[M > 0.999].any(), "far letter is hidden by the subject"
    F, M, front = run("orbit_ring", W, H, 1.0, P, dur=10.0)     # th = 90 deg: z = +1, near side
    d = changed(F, front); assert d[M > 0.999].sum() > 50, "near letter is drawn over the subject"

def test_orbit_ring_text_and_colour_params():
    W, H = 320, 480; P = {"color": "#ff0000", "shade": "#000000"}
    F, M, r = run("orbit_ring", W, H, 1.0, P, dur=10.0); F, M, g = run("orbit_ring", W, H, 1.0, {"color": "#00ff00", "shade": "#000000"}, dur=10.0)
    s = changed(F, r) & changed(F, g) & (M < 0.01); assert s.sum() > 30
    assert (r[s][:, 0] - r[s][:, 1]).mean() > (g[s][:, 0] - g[s][:, 1]).mean() + 0.1
    a = run("orbit_ring", W, H, 1.0, {"text": "AB"}, dur=10.0)[2]; b = run("orbit_ring", W, H, 1.0, {"text": "ABCDEFGHIJ"}, dur=10.0)[2]
    assert changed(F, b).sum() > changed(F, a).sum()
    assert np.array_equal(run("orbit_ring", W, H, 1.0, {"text": ""}, dur=10.0)[2], F)

# ---------------------------------------------------------------- post_wall
BLACK = {"dim": 0.0, "legend": "", "day_label": "", "count_label": "", "tile_a": "#ffffff", "tile_b": "#ffffff", "color": "#ff0000"}

def black_run(t, params=None, W=480, H=270, mask=None):
    F, M = scene(W, H, mask if mask is not None else np.zeros((H, W), np.float32)); F = np.zeros_like(F)
    st = {}; P = {**BLACK, **(params or {})}
    out = fx.apply_frame("post_wall", F, F, M, t=t, dur=DUR, i=0, fps=30, palette=load_palette(), params=P, state=st)
    return F, M, out

def test_post_wall_fills_over_time_from_the_bottom_row():
    lit = lambda o: o[..., 2] > 0.4                                          # tile pixels (text is red)
    _, _, a = black_run(0.3 * DUR); _, _, b = black_run(0.6 * DUR); _, _, c = black_run(0.85 * DUR)
    na, nb, nc = lit(a).sum(), lit(b).sum(), lit(c).sum(); assert 0 < na < nb < nc
    ya, yc = np.nonzero(lit(a))[0], np.nonzero(lit(c))[0]
    assert ya.mean() > yc.mean() and ya.min() > yc.min(), "bottom rows light first, the wall rises"

def test_post_wall_counter_runs_and_wall_is_behind_subject():
    W, H = 480, 270
    _, _, a = black_run(0.3 * DUR, {"cols": 28, "rows": 12}); _, _, b = black_run(0.6 * DUR)
    box = (slice(0, int(0.08 * min(W, H))), slice(int(0.6 * W), W))
    assert (a[box][..., 0] > 0.5).sum() > 5 and np.abs(a[box] - b[box]).max() > 0.3, "number is drawn and changes"
    F, M, out = run("post_wall", 320, 480, 0.8 * DUR)
    assert np.abs(out[M > 0.999] - F[M > 0.999]).max() < 1e-3, "subject untouched, wall behind"
    assert changed(F, out)[M < 0.01].sum() > 2000
    assert np.abs(run("post_wall", 320, 480, DUR)[2] - F).max() < 1e-3, "back to the source at the end"

def test_post_wall_params_fill_to_random_dim_colours():
    _, _, a = black_run(0.8 * DUR, {"fill_to": 1.0}); _, _, b = black_run(0.8 * DUR, {"fill_to": 0.3})
    assert (a[..., 2] > 0.4).sum() > (b[..., 2] > 0.4).sum() * 1.5
    _, _, r = black_run(0.5 * DUR, {"fill": "rows"}); _, _, q = black_run(0.5 * DUR, {"fill": "random"})
    assert np.nonzero(q[..., 2] > 0.4)[0].min() < np.nonzero(r[..., 2] > 0.4)[0].min() - 5, "random fill reaches the top rows early"
    F, M, d0 = run("post_wall", 320, 320, 1.0, {"dim": 0.0}); F, M, d5 = run("post_wall", 320, 320, 1.0, {"dim": 0.5})
    assert d5[M < 0.01].mean() < d0[M < 0.01].mean() - 0.05
    _, _, red = black_run(0.8 * DUR, {"tile_a": "#ff0000", "tile_b": "#ff0000"})
    assert (red[..., 2] > 0.4).sum() < (a[..., 2] > 0.4).sum() * 0.5


# ---------------------------------------------------------------- later behaviour checks
def test_orbit_ring_letters_circle_wider_than_the_head():
    W, H = 480, 480; F, M, out = run("orbit_ring", W, H, 0.8 * DUR, {"speed": 0.0})
    head_w = 2 * 0.11 * 480; cols = np.nonzero(changed(F, out).any(0))[0]
    assert cols.max() - cols.min() > 1.8 * head_w, "the ring is wider than the head"

def test_clone_row_copy_count_follows_per_side():
    W, H = 480, 480
    cols = lambda n: np.nonzero(changed(*run("clone_row", W, H, 1.0, {"per_side": n})[::2]).any(0))[0]
    assert cols(3).max() - cols(3).min() > cols(1).max() - cols(1).min() + 20, "more copies reach farther out"

def test_day_dial_whole_ring_is_in_frame_around_a_head_and_shoulders_shot():
    W, H = 320, 480; S = 320
    F, M, out = run("day_dial", W, H, 0.6 * DUR, {"speed": 0.0, "wedge": 0.0}, pal={"roles": {"paper": "#f3ecdd"}, "swatches": {}})
    from types import SimpleNamespace
    from fx.effects._scene import head
    hx, hy, _, _ = head(SimpleNamespace(mask=M, state={}, W=W, H=H)); R = 0.44 * S             # the dial is centred on the head
    ang = np.radians(np.arange(0, 360, 15) + 7.5); hit = 0
    for a in ang:                                                            # the dial: ink somewhere between 0.85 R and R in (nearly) every direction
        rr = np.linspace(0.85 * R, 1.0 * R, 30); x = (hx + rr * np.sin(a)).astype(int); y = (hy - rr * np.cos(a)).astype(int)
        ok = (x >= 0) & (x < W) & (y >= 0) & (y < H); assert ok.all(), "ring inside the frame"
        hit += out[y, x].min() < 0.6
    assert hit >= 20, "rings and ticks are drawn all the way round"

def test_day_dial_shrinks_when_the_hub_is_near_an_edge():
    from fx.effects.day_dial import _fit_radius
    W = H = 320; R0 = int(0.44 * 320)
    for hx, hy in ((280, 160), (60, 160), (160, 285), (160, 160)):
        r = _fit_radius(R0, hx, hy, W, H); a = np.linspace(0, 2 * np.pi, 360, endpoint=False)
        x, y = hx + np.sin(a) * r, hy - np.cos(a) * r
        assert np.mean((x >= 0) & (x < W) & (y >= 0) & (y < H)) >= 0.74 and r <= R0
    assert _fit_radius(R0, 160, 160, W, H) == R0, "a centred hub keeps its size"
    assert _fit_radius(R0, 280, 160, W, H) < R0

def test_clone_row_copy_heads_line_up_with_the_real_head():
    W, H = 480, 480; S = 480; F, M, out = run("clone_row", W, H, 1.0, {"per_side": 2})
    head_top = int(H * 0.3 - S * 0.14); ch = changed(F, out)
    for sl in (slice(0, int(0.3 * W)), slice(int(0.7 * W), W)):                # copies on each side
        rows = np.nonzero(ch[:, sl].any(1))[0]; assert len(rows)
        assert head_top - 4 <= rows.min() <= head_top + 0.1 * H, "copy heads sit at (or just below) the real head height"

def test_post_wall_fill_pace_and_area_bounds():
    lit = lambda o: (o[..., 2] > 0.4).sum()
    full = lit(black_run(0.87 * DUR)[2]); half = lit(black_run(0.4 * DUR)[2])
    assert 0.35 * full <= half <= 0.65 * full, "about half full by u = 0.4"
    assert lit(black_run(0.85 * DUR)[2]) >= 0.97 * full, "full by u = 0.85"
    W, H = 480, 270
    F, M = scene(W, H, np.zeros((H, W), np.float32)); F = np.zeros_like(F)
    P = {**BLACK, "area": [0, 0, 0.7, 0.55], "legend": "NO DATA", "day_label": "DAY", "count_label": "POSTS"}
    for u in (0.3, 0.6, 0.85):
        out = fx.apply_frame("post_wall", F, F, M, t=u * DUR, dur=DUR, i=0, fps=30, palette=load_palette(), params=P, state={})
        assert np.abs(out[:, int(0.72 * W):]).max() < 1e-6, "nothing is drawn right of the area"
        assert np.abs(out[:int(0.1 * min(W, H)), :int(0.7 * W)]).max() > 0.3, "number and day label are drawn inside the area"
    out = fx.apply_frame("post_wall", F, F, M, t=0.6 * DUR, dur=DUR, i=0, fps=30, palette=load_palette(), params=P, state={})
    top = out[:int(0.1 * min(W, H))]; cols = np.nonzero((top > 0.2).any((0, 2)))[0]
    assert cols.min() < 0.12 * W and cols.max() > 0.4 * W, "day label at the left, big number at the right end of the area"


# ---------------------------------------------------------------- fix pass: timing, crashes, memory, extremes
import fx.effects.post_wall as post_wall_mod
DUR2, LAST_T = 2.5, 2.5 - 1 / 30        # fps 30: the last rendered frame of a 2.5 s window

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", [(270, 480), (480, 270)])
def test_ending_is_complete_on_the_last_rendered_frame(name, W, H):
    F, M, out = run(name, W, H, LAST_T, dur=DUR2)
    assert np.abs(out - F).max() < 1e-4, "outro finished: the plain frame is back"
    _, _, mid = run(name, W, H, 0.5 * DUR2, dur=DUR2); assert np.abs(mid - F).max() > 0.1

@pytest.mark.parametrize("W,H,params", [
    (270, 480, {"area": (0, 0, 0.3, 0.55)}), (360, 640, {"area": (0, 0, 0.3, 0.55)}), (270, 480, {"cols": 80}),
    (1080, 1920, {"cols": 300}), (64, 64, {}), (101, 57, {}), (333, 517, {"cols": 500, "rows": 500}),
    (270, 480, {"area": (0.9, 0.0, 1.0, 0.1)}), (270, 480, {"margin": 0.5})])
def test_post_wall_any_grid_draws(W, H, params):
    for t in (0.0, 0.5 * DUR, 0.9 * DUR):
        out = run("post_wall", W, H, t, params)[2]; assert out.shape == (H, W, 3) and np.isfinite(out).all()

def test_post_wall_cells_are_never_smaller_than_one_pixel_and_fewer_are_drawn():
    ctx = Ctx(*(scene(270, 480)[0],) * 2, scene(270, 480)[1], 0, 2.0, 0, 30, load_palette(), {})
    g = post_wall_mod._wall(ctx, {**fx.core.get_effect("post_wall")["defaults"], "cols": 500}, 270, 270, 480)
    assert g["cell"] >= 1 and g["cols"] < 500 and g["gw"] <= 270

@pytest.mark.parametrize("fill_to", [0.0, 0.3, 0.5, 1.0])
def test_post_wall_counters_end_on_their_targets_whatever_fill_to_is(fill_to, monkeypatch):
    seen = []; real = post_wall_mod.text_sprite
    monkeypatch.setattr(post_wall_mod, "text_sprite", lambda text, *a, **k: (seen.append(text), real(text, *a, **k))[1])
    run("post_wall", 270, 480, 0.9 * DUR, {"fill_to": fill_to, "count_to": 1500, "day_to": 365})
    assert "1,500" in seen and "DAY 365" in seen

def test_post_wall_fill_to_still_limits_the_filled_share():
    lit = lambda o: (o[..., 2] > 0.4).sum()
    full = lit(black_run(0.9 * DUR, {"fill_to": 1.0})[2]); half = lit(black_run(0.9 * DUR, {"fill_to": 0.5})[2])
    assert 0.35 * full <= half <= 0.65 * full

def test_day_dial_zero_wedge_has_no_numeric_warnings():
    with np.errstate(all="raise"):
        for t in (0.15 * DUR, 0.3 * DUR, 0.95 * DUR): run("day_dial", 270, 480, t, {"wedge": 0.0})

def test_orbit_ring_glyph_cache_is_bounded_when_the_head_size_drifts():
    W, H = 270, 480; st = {}; pal = load_palette()
    for i in range(150):
        k = 0.8 + 0.5 * i / 150; m = np.zeros((H, W), np.float32)
        cv2.ellipse(m, (W // 2, int(H * 0.3)), (int(30 * k), int(38 * k)), 0, 0, 360, 1.0, -1)
        cv2.ellipse(m, (W // 2, int(H * 0.82)), (int(90), int(130)), 0, 0, 360, 1.0, -1)
        F, _ = scene(W, H, m); fx.apply_frame("orbit_ring", F, F, m, t=i / 30, dur=6.0, i=i, fps=30, palette=pal, params={}, state=st)
    cache = st["_gc"]; assert len(cache) <= 64
    assert sum(v.nbytes for v in cache.values()) < 12e6
    assert len({k[3] for k in cache}) <= 8, "head size drifting 60 percent uses only a few quantised letter sizes"

def test_orbit_ring_size_quantiser_steps_by_about_six_percent():
    from fx.effects.orbit_ring import _quant
    assert _quant(100) == _quant(101) and all(abs(_quant(v) / v - 1) < 0.04 for v in (20, 57, 100, 333)) and _quant(1) == 12

def test_clone_row_delay_history_is_small_and_bounded():
    W, H = 270, 480; st = {}; pal = load_palette(); n, d = 3, 12
    for i in range(70):
        F, M = scene(W, H, person(W, H, dx=int(20 * np.sin(i / 8))))
        fx.apply_frame("clone_row", F, F, M, t=i / 30, dur=4.0, i=i, fps=30, palette=pal, params={"delay": d, "per_side": n}, state=st)
    buf = st["_buf"]; assert len(buf) <= n * d + 1
    ents = [v for v in buf.values() if v is not None]; assert all(v[0].dtype == np.uint8 and v[0].shape[2] == 4 for v in ents)
    assert sum(v[0].nbytes for v in ents) < (n * d + 1) * W * H * 4 * 4 / 3, "far below full float frames"

def test_clone_row_delayed_copies_lag_behind_the_subject():
    W, H = 480, 270; pal = load_palette(); outs = {}
    for d in (0, 6):
        st = {}
        for i in range(30):
            F, M = scene(W, H, person(W, H, dx=int(-60 + 4 * i))); o = fx.apply_frame("clone_row", F, F, M, t=i / 30, dur=4.0, i=i, fps=30, palette=pal, params={"delay": d, "per_side": 2, "intro": 0.01}, state=st)
        outs[d] = o
    assert np.abs(outs[0] - outs[6]).max() > 0.05

EXTREME = {
    "clone_row": [{"per_side": 0}, {"per_side": 1}, {"per_side": 9, "delay": 3}, {"intro": 0, "outro": 0}, {"scale_step": 1.0}, {"scale_step": 0.3, "spread": 0}, {"delay": 40}],
    "day_dial": [{"word": ""}, {"radius": 0.02}, {"radius": 3.0}, {"wedge": 0}, {"speed": 0, "intro": 0, "outro": 0}, {"word": "w" * 300}],
    "orbit_ring": [{"text": ""}, {"text": "A"}, {"text": " "}, {"text": "x" * 300}, {"font": "mono"}, {"font": "caveat"}, {"size": 3.0, "radius_x": 0.0}, {"intro": 0, "outro": 0}],
    "post_wall": [{"cols": 1, "rows": 1}, {"count_to": 0, "day_to": 0}, {"count_label": "", "day_label": "", "legend": ""}, {"fill_to": 0},
                  {"seed": -5}, {"seed": 3.7}, {"seed": None}, {"fill": "random", "cols": 300, "rows": 300}, {"count_label": "Z" * 200}],
}

@pytest.mark.parametrize("name", NAMES)
def test_odd_size_and_extreme_legal_params(name):
    for params in EXTREME[name]:
        for t in (0.0, 0.4 * DUR, 0.9 * DUR, LAST_T):
            F, M, out = run(name, 333, 517, t, params, dur=2.5 if t == LAST_T else DUR)
            assert out.shape == F.shape and np.isfinite(out).all() and out.min() >= -1e-3 and out.max() <= 1 + 1e-3, (name, params, t)

def test_orbit_ring_font_accepts_a_kind_a_fonts_name_and_a_file_path():
    from fx.effects import _scene as SC
    path = SC.pick_font("sans-bold")
    fonts = ["serif", "mono", "caveat", "no-such-font"] + ([path] if path.startswith("/") or path[1:3] == ":\\" else [])
    base = run("orbit_ring", 270, 480, 0.8 * DUR, {"font": "serif"})[2]
    for f in fonts:
        out = run("orbit_ring", 270, 480, 0.8 * DUR, {"font": f})[2]; assert np.isfinite(out).all()
    if len(fonts) > 4 and SC.pick_font("serif") != path:
        assert np.abs(run("orbit_ring", 270, 480, 0.8 * DUR, {"font": path})[2] - base).max() > 0.05, "a font file path really changes the letters"

@pytest.mark.parametrize("name", NAMES)
def test_every_param_is_named_in_the_docstring(name):
    from fx.core import get_effect
    e = get_effect(name); doc = e["fn"].__doc__
    assert [k for k in e["defaults"] if k not in doc] == []


# ---- review fixes
@pytest.mark.parametrize("H,W,cx,cy", [(1920, 1080, 540, 636), (1080, 1920, 960, 300), (480, 270, 135, 144), (481, 271, 100.5, 200), (333, 517, 258, 190)])
def test_day_dial_angle_map_has_no_seam_at_12_oclock(H, W, cx, cy):
    """The clockwise angle map must jump from ~2*pi straight to ~0 across the line up from the hub, never through other
    values (the old half-size map was upsampled as angles and gave [6.28, 4.71, 1.57, 0.0] in one row)."""
    tau = 2 * np.pi; a = day_dial._angles(H, W, cx, cy)
    assert a.shape == (H, W) and a.dtype == np.float32 and a.min() >= 0 and a.max() < tau + 1e-6
    above = a[:max(1, int(cy) - 40)]                                    # rows well above the hub, where a pixel step turns the angle < 0.03 rad
    d = np.abs(np.diff(above, axis=1)); d = np.minimum(d, tau - d)      # neighbour difference, modulo 2*pi
    assert d.max() < 0.05, d.max()
    lo, hi = (int(cx) - 1, int(cx) + 1) if cx == int(cx) else (int(np.floor(cx)), int(np.floor(cx)) + 1)   # the pixels either side of the line (one centred on it is 0 or 2*pi)
    left, right = above[:, lo], above[:, hi]
    assert (left > np.pi).all() and (right < np.pi).all()               # just left of the line the angle is ~2*pi, just right ~0
