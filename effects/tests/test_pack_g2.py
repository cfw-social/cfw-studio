"""Tests for the paper-and-ink effects: sketch_words, impact_frame, banknote, press_front (synthetic frames, no models)."""
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx, apply_frame
from fx.palette import load_palette
from fx.effects import sketch_words, impact_frame, banknote, press_front  # noqa: F401  (importing registers them)

NAMES = ["sketch_words", "impact_frame", "banknote", "press_front"]
SIZES = [(270, 480), (320, 320), (480, 270)]
DUR = 2.0
PAL = load_palette()


def person(W, H, dx=0.0):
    m = np.zeros((H, W), np.float32)
    cv2.ellipse(m, (int(W * 0.5 + dx), int(H * 0.27)), (int(W * 0.11), int(H * 0.1)), 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (int(W * 0.5 + dx), int(H * 0.7)), (int(W * 0.36), int(H * 0.3)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.2)


def scene(W, H):
    """A coloured, patterned frame with a brighter subject so luminance varies."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    F = np.stack([0.25 + 0.3 * xx / W, 0.35 + 0.2 * yy / H, 0.5 + 0.1 * np.sin(xx / 9)], -1).astype(np.float32)
    m = person(W, H)
    F = F * (1 - m[..., None]) + np.array([0.75, 0.55, 0.45], np.float32) * m[..., None]
    return np.clip(F, 0, 1).astype(np.float32), m


def run(name, W, H, u, params=None, mask=None, state=None, i=None, fps=30):
    F, m = scene(W, H)
    if mask is not None: m = mask
    t = u * DUR; i = int(round(t * fps)) if i is None else i
    return apply_frame(name, F, F.copy(), m, t, DUR, i, fps, PAL, params, {} if state is None else state), F, m


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("size", SIZES)
def test_runs_clean(name, size):
    W, H = size
    for u in (0.0, 0.5, 1.0):
        F, m = scene(W, H); F0, m0 = F.copy(), m.copy()
        out = apply_frame(name, F, F, m, u * DUR, DUR, int(u * DUR * 30), 30, PAL, {}, {})
        assert out.shape == (H, W, 3) and np.isfinite(out).all()
        assert out.min() >= -1e-3 and out.max() <= 1 + 1e-3
        assert np.array_equal(F, F0) and np.array_equal(m, m0)


@pytest.mark.parametrize("name", NAMES)
def test_deterministic(name):
    a, _, _ = run(name, 320, 320, 0.6); b, _, _ = run(name, 320, 320, 0.6)
    assert np.array_equal(a, b)


@pytest.mark.parametrize("name", NAMES)
def test_empty_matte(name):
    out, _, _ = run(name, 270, 480, 0.5, mask=np.zeros((480, 270), np.float32))
    assert np.isfinite(out).all() and out.shape == (480, 270, 3)


# ---------------- sketch_words ----------------

def test_sketch_subject_stays_background_changes():
    out, F, m = run("sketch_words", 320, 320, 0.8)
    core = m > 0.98
    assert np.abs(out[core] - F[core]).max() < 0.02                     # subject pixels keep their colour
    bgm = m < 0.01
    assert np.abs(out[bgm] - F[bgm]).mean() > 0.1                      # the room became paper


def test_sketch_hatching_grows_left_to_right():
    W = H = 320
    prm = {"ink": "#0000ff", "pencil": "#000000"}
    a, _, _ = run("sketch_words", W, H, 0.4, prm); b, _, _ = run("sketch_words", W, H, 0.7, prm)
    top = slice(0, int(H * 0.4))
    red = lambda o: ((o[..., 2] - o[..., 0]) > 0.5)[top]                 # blue hatch ink on paper (the subject is not blue)
    ra, rb = red(a), red(b)
    assert rb.sum() > ra.sum() * 1.3 and rb.sum() > 50
    # at u=0.4 the left half has more ink than the right half (wipe goes left to right)
    h = ra.shape[1] // 2
    assert ra[:, :h].sum() >= ra[:, h:].sum()


def test_sketch_underline_uses_accent_and_text_param():
    W = H = 320
    early, _, _ = run("sketch_words", W, H, 0.3); late, _, _ = run("sketch_words", W, H, 0.9, {"accent": "#0000ff"})
    blue = lambda o: ((o[..., 2] - o[..., 0]) > 0.25).sum()
    assert blue(late) > blue(early) + 20
    plain, _, _ = run("sketch_words", W, H, 0.9, {"kicker": ""})
    assert np.abs(plain - late).max() > 0.1                             # kicker and accent change the picture


def test_sketch_boil_changes_lines_every_few_frames():
    W = H = 320
    st = {}
    a, _, _ = run("sketch_words", W, H, 0.5, state=st, i=30)
    c, _, _ = run("sketch_words", W, H, 0.5 + 3 / 30 / DUR, state=st, i=33)
    top = slice(0, int(H * 0.4))
    assert np.abs(a[top] - c[top]).max() > 0.05                         # lines move after `boil` frames


# ---------------- impact_frame ----------------

def test_impact_two_colours_only():
    out, _, _ = run("impact_frame", 320, 320, 0.5)
    from fx.palette import colorf
    white = np.array(colorf(PAL, "paper")); black = np.array(colorf(PAL, "ink"))        # the defaults are the paper and ink roles
    t = ((out - black) / (white - black)).mean(-1)                      # position on the black-white line
    off = np.abs(out - (black + (white - black) * t[..., None])).max()
    assert off < 0.02                                                   # every pixel lies on the black-white line
    assert ((t < 0.15) | (t > 0.85)).mean() > 0.9                       # and almost all are near an end


def _reversals(fps, dur=2.5, params=None):
    """Count full-frame black/white reversals over `dur` seconds, rendering every frame."""
    W = H = 96
    F, m = scene(W, H); prm = dict(params or {}, punch=1.0, shake=0.0, white="#ffffff", black="#000000")
    state = {}; flags = []
    for i in range(int(round(dur * fps))):
        t = i / fps
        a = apply_frame("impact_frame", F, F, m, t, dur, i, fps, PAL, prm, state)
        r = apply_frame("impact_frame", F, F, m, t, dur, i, fps, PAL, dict(prm, flash_hz=0.0), {})
        flags.append(np.abs(a - (1 - r)).mean() < np.abs(a - r).mean())
    return sum(1 for x, y in zip(flags, flags[1:]) if x != y), flags


@pytest.mark.parametrize("fps", [30, 60])
def test_impact_flash_safety_default(fps):
    n, flags = _reversals(fps)
    assert any(flags) and not all(flags)                      # it does strobe
    assert n <= 3 * 2.5


@pytest.mark.parametrize("fps", [30, 60])
def test_impact_flash_rate_is_capped_unless_allowed(fps):
    n, _ = _reversals(fps, params={"flash_hz": 30.0})
    assert n <= 3 * 2.5
    n2, _ = _reversals(fps, params={"flash_hz": 30.0, "allow_fast_flash": True})
    assert n2 > 3 * 2.5
    n3, _ = _reversals(fps, params={"flash_every": 1})        # legacy frame-based param goes through the same cap
    assert n3 <= 3 * 2.5


def test_impact_flash_zero_means_no_strobe():
    n, flags = _reversals(30, params={"flash_hz": 0.0})
    assert n == 0 and not any(flags)


def test_impact_zero_lines_does_not_raise():
    out, _, _ = run("impact_frame", 270, 480, 0.5, {"lines": 0})
    assert np.isfinite(out).all()


def test_impact_text_param_and_speed_lines_around_head():
    W = H = 320
    a, _, _ = run("impact_frame", W, H, 0.9, {"text": "IMPACT", "punch": 1.0, "flash_hz": 0.0})
    b, _, _ = run("impact_frame", W, H, 0.9, {"text": "BOOM", "punch": 1.0, "flash_hz": 0.0})
    low = slice(int(H * 0.7), int(H * 0.9))
    assert np.abs(a[low] - b[low]).mean() > 0.02
    # background corners carry black speed lines, not an empty ground
    corner = a[: H // 5, : W // 5].mean(-1)
    assert (corner < 0.3).mean() > 0.05 and (corner > 0.7).mean() > 0.05


def test_impact_punch_in():
    a, _, _ = run("impact_frame", 320, 320, 0.0, {"punch": 1.3, "shake": 0.0, "flash_hz": 0.0})
    b, _, _ = run("impact_frame", 320, 320, 0.0, {"punch": 1.0, "shake": 0.0, "flash_hz": 0.0})
    assert np.abs(a - b).mean() > 0.02


# ---------------- banknote ----------------

def test_banknote_count_grows_and_ends_on_target():
    W, H = 320, 320
    early, _, _ = run("banknote", W, H, 0.05, {"count_to": 100000}); mid, _, _ = run("banknote", W, H, 0.3, {"count_to": 100000})
    end, _, _ = run("banknote", W, H, 0.9, {"count_to": 100000})
    plate = (slice(int(H * 0.66), int(H * 0.82)), slice(int(W * 0.1), int(W * 0.9)))
    ink = lambda o: (o[plate].mean(-1) < 0.5).sum()
    assert ink(end) > ink(early) and ink(mid) > ink(early)
    end2, _, _ = run("banknote", W, H, 0.92, {"count_to": 100000}); assert np.abs(end2 - end).mean() < 0.01   # count has settled


def test_banknote_single_ink_on_paper_and_portrait_moves():
    W, H = 320, 320
    out, _, _ = run("banknote", W, H, 0.9, {"ink": "#1f4a3a", "paper": "#f3ecdd"})
    ink = np.array([0x1F, 0x4A, 0x3A]) / 255; paper = np.array([0xF3, 0xEC, 0xDD]) / 255
    d = ink - paper; t = ((out - paper) @ d) / (d @ d)
    assert np.abs(out - (paper + t[..., None] * d)).max() < 0.1          # every pixel is a mix of the ink and the paper
    # the oval window shows the live frame: a different frame gives a different portrait
    oval = (slice(int(H * 0.2), int(H * 0.55)), slice(int(W * 0.3), int(W * 0.7)))
    f3, _, _ = run("banknote", W, H, 0.9, {"ink": "#1f4a3a", "paper": "#f3ecdd"}, mask=np.zeros((H, W), np.float32))
    assert np.abs(f3[oval] - out[oval]).mean() > 0.005                  # portrait depends on the subject in the frame


def test_banknote_text_params_change_the_note():
    a, _, _ = run("banknote", 320, 320, 0.9); b, _, _ = run("banknote", 320, 320, 0.9, {"title": "A DIFFERENT TITLE LINE", "footer": "NOTHING"})
    assert np.abs(a - b).mean() > 0.001


# ---------------- press_front ----------------

def test_press_page_is_mostly_paper_with_black_ink():
    out, _, _ = run("press_front", 480, 480, 0.9, {"intro": 0.1})
    lum = out.mean(-1)
    assert 0.6 < np.median(lum) < 1.0 and (lum < 0.3).mean() > 0.05      # light page, real ink on it
    assert (lum < 0.3).mean() < 0.5


def test_press_photo_follows_the_video():
    W = H = 480
    a, _, _ = run("press_front", W, H, 0.9)
    F, m = scene(W, H); F2 = 1 - F
    b = apply_frame("press_front", F2, F2, m, 0.9 * DUR, DUR, 54, 30, PAL, {}, {})
    mid = (slice(int(H * 0.55), int(H * 0.9)), slice(int(W * 0.3), int(W * 0.7)))
    edge = (slice(int(H * 0.02), int(H * 0.08)), slice(int(W * 0.3), int(W * 0.7)))
    assert np.abs(a[mid] - b[mid]).mean() > 0.01                        # photo changes with the frame
    assert np.abs(a[edge] - b[edge]).mean() < 1e-6                      # masthead does not


def test_press_intro_drops_in_and_settles():
    W = H = 320
    first, _, _ = run("press_front", W, H, 0.0); settled, _, _ = run("press_front", W, H, 0.5)
    later, _, _ = run("press_front", W, H, 0.7)
    assert np.abs(first - settled).mean() > 0.02                        # page starts larger and turned
    assert np.abs(settled - later).mean() < 0.03                        # and then rests


def test_press_text_fits_at_small_and_large_sizes():
    for W, H in ((270, 480), (480, 270), (1080, 1080)):
        out, _, _ = run("press_front", W, H, 0.9)
        # a strip along every page edge stays paper: nothing overflows the margins
        b = 2 if W < 400 else 6
        edges = [out[:, :b], out[:, -b:], out[-b:], out[:b]]
        assert all(e.mean() > 0.75 for e in edges), (W, H)


def test_press_columns_param():
    a, _, _ = run("press_front", 480, 480, 0.9)
    b, _, _ = run("press_front", 480, 480, 0.9, {"columns": [{"head": "Left", "body": "one two three four five six seven"},
                                                              {"head": "Right", "body": "alpha beta gamma delta"}]})
    side = (slice(int(480 * 0.55), int(480 * 0.95)), slice(int(480 * 0.04), int(480 * 0.25)))
    assert np.abs(a[side] - b[side]).mean() > 0.003


# ---------------- sketch_words position, text params and sizes ----------------
def test_sketch_x_moves_the_word_sideways():
    W = H = 320; prm = {"ink": "#0000ff", "pencil": "#000000", "width": 0.4, "kicker": "", "stretch": 1.0}
    blue = lambda o: ((o[..., 2] - o[..., 0]) > 0.5)[:int(H * 0.4)]
    l, _, _ = run("sketch_words", W, H, 0.7, dict(prm, x=0.25)); r, _, _ = run("sketch_words", W, H, 0.7, dict(prm, x=0.75))
    bl, br = blue(l), blue(r); h = W // 2
    assert bl[:, :h].sum() > 3 * bl[:, h:].sum() and br[:, h:].sum() > 3 * br[:, :h].sum() and bl.sum() > 20


def test_impact_zoom_punches_in_on_the_head():
    W = H = 320
    flat = np.ones((H, W, 3), np.float32) * 0.9
    base = {"punch": 1.0, "flash_hz": 0.0, "text_y": 3.0, "burst": 2.0, "shake": 0.0}      # no word, no speed lines: only the outline
    def head_width(z):
        F = flat.copy(); m = person(W, H)
        out = apply_frame("impact_frame", F, F, m, 0.9 * DUR, DUR, 54, 30, PAL, dict(base, zoom=z), {})
        row = out[int(0.34 * H)].mean(1) < 0.5; xs = np.nonzero(row)[0]
        return (xs.max() - xs.min()) if len(xs) else 0
    assert head_width(2.0) > 1.6 * head_width(1.0) > 20


def test_banknote_oval_is_big():
    from fx.effects.banknote import _layout
    for W, H in ((1080, 1080), (320, 320)):
        cx, cy, rx, ry = _layout(W, H, {})["oval"]
        assert 2 * rx > 0.38 * W and 2 * ry > 0.42 * H and cy < 0.45 * H, (W, H)


def test_press_front_masthead_param_changes_the_title_strip():
    a, _, _ = run("press_front", 320, 320, 0.9); b, _, _ = run("press_front", 320, 320, 0.9, {"masthead": "A Test Title"})
    strip = slice(int(320 * 0.02), int(320 * 0.12))
    assert np.abs(a[strip] - b[strip]).mean() > 0.002


@pytest.mark.parametrize("prm", [dict(headline=""), dict(headline="  "), dict(masthead=""), dict(subhead=""), dict(caption=""), dict(dateline=[]),
                                 dict(ear_left=[], ear_right=[""]),
                                 dict(masthead="", headline="", subhead="", caption="", dateline=[], ear_left=[], ear_right=[])])
def test_press_front_blank_text_items_do_not_raise(prm):
    out, _, _ = run("press_front", 270, 480, 0.5, prm)
    assert np.isfinite(out).all() and out.shape == (480, 270, 3)


# ---------------- window end, odd sizes, extreme params ----------------

END_DUR, END_FPS = 2.5, 30


def _render_window(name, W, H, params=None, mask=None, dur=END_DUR, fps=END_FPS):
    """Render every frame of a window with the engine's real timing (last frame at t = dur - 1/fps); return (last_out, F)."""
    F, m = scene(W, H); m = m if mask is None else mask; st = {}; out = None
    for i in range(int(round(dur * fps))):
        out = apply_frame(name, F, F, m, i / fps, dur, i, fps, PAL, params or {}, st)
    return out, F


@pytest.mark.parametrize("name", ["banknote", "sketch_words", "press_front"])
def test_last_rendered_frame_is_the_plain_frame(name):
    out, F = _render_window(name, 128, 128)
    assert np.abs(out - F).max() < 1e-3


ODD = (333, 517)
EXTREME = {
    "sketch_words": [dict(text=""), dict(text="x"), dict(text="a very long word " * 8), dict(kicker=""), dict(boil=0)],
    "impact_frame": [dict(text=""), dict(lines=0), dict(lines=1), dict(text="W" * 80), dict(flash_hz=0), dict(zoom=1.0)],
    "banknote": [dict(count_to=0), dict(engrave_lines=0), dict(engrave_lines=1), dict(title="", footer="", serial=""), dict(title="T" * 120)],
    "press_front": [dict(headline=""), dict(headline="X"), dict(headline="WORD " * 40), dict(columns=[]), dict(columns=[dict(head="", body="")]),
                    dict(masthead="", caption="", dateline=[], ear_left=[], ear_right=[])],
}


@pytest.mark.parametrize("name", NAMES)
def test_odd_size_and_extreme_params_do_not_raise(name):
    W, H = ODD
    for prm in [{}] + EXTREME[name]:
        for u in (0.0, 0.5, 1.0):
            out, _, _ = run(name, W, H, u, prm)
            assert out.shape == (H, W, 3) and np.isfinite(out).all(), (name, prm, u)


def test_banknote_counting_number_does_not_fill_the_text_cache():
    from fx import text as T
    run("banknote", 160, 160, 0.0)                                       # warm the static parts
    before = T.render.cache_info().currsize
    F, m = scene(160, 160); st = {}
    for i in range(40): apply_frame("banknote", F, F, m, i / 30, 3.0, i, 30, PAL, {"count_to": 987654}, st)
    assert T.render.cache_info().currsize - before <= 6                  # the changing number is not cached per frame


@pytest.mark.parametrize("size", [(270, 480), (360, 640), (180, 320), (1080, 1920)])
def test_press_front_very_short_headline_draws(size):
    W, H = size; F = np.full((H, W, 3), 0.4, np.float32); M = np.zeros((H, W), np.float32); M[H // 5:H * 4 // 5, W // 4:W * 3 // 4] = 1
    out = fx.apply_frame("press_front", F, F, M, 1.0, 2.0, 30, 30, fx.load_palette(), {"headline": "A B"}, {})
    assert out.shape == F.shape and np.isfinite(out).all()


# ---- review fixes
def test_impact_flash_cap_lifts_only_for_the_boolean_true():
    from fx.effects.impact_frame import _rates
    P = {"flash_hz": 30.0, "line_hz": 30.0}
    for v in ("false", "False", "true", "yes", 1, 2.0, 0, None, "", [True]):
        assert _rates({**P, "allow_fast_flash": v}, 30) == (3.0, 3.0), repr(v)       # old: "false" and 1 lifted the cap
    assert _rates({**P, "allow_fast_flash": True}, 30) == (30.0, 30.0)
    assert _rates(P, 30) == (3.0, 3.0)
    n, _ = _reversals(30, params={"flash_hz": 30.0, "allow_fast_flash": "false"}); assert n <= 3 * 2.5
    n, _ = _reversals(30, params={"flash_hz": 30.0, "allow_fast_flash": 1}); assert n <= 3 * 2.5


def test_sketch_words_and_impact_frame_do_not_fill_the_shared_text_cache():
    """Both draw the word at half the frame width but keep only a resized copy: the big sprite stays out of fx.text's 256-slot cache."""
    from fx import text as T
    for name in ("sketch_words", "impact_frame"):
        T.render.cache_clear()
        F, m = scene(180, 320)
        for k in range(8):
            apply_frame(name, F, F, m, 0.6, 2.0, 18, 30, PAL, {"text": "wordnumber%d" % k}, {})
        assert T.render.cache_info().currsize <= 2, (name, T.render.cache_info())      # old: +8 (about 30 MB each at 1080 x 1920)
