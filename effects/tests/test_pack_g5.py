"""Tests for the g5 effects: letter_dive, layer_explode, paper_tear, blow_away (synthetic frames, no models)."""
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx
from fx.palette import load_palette
from fx.effects import _scene as S
from fx.effects import letter_dive, layer_explode, paper_tear, blow_away  # noqa: F401  (registers the effects)

NAMES = ["letter_dive", "layer_explode", "paper_tear", "blow_away"]
SIZES = [(270, 480), (320, 320), (480, 270)]
DUR = 1.4


def person(W, H):
    m = np.zeros((H, W), np.float32); s = min(W, H) / 270
    cv2.ellipse(m, (W // 2, int(H * 0.28)), (int(30 * s), int(38 * s)), 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (W // 2, int(H * 0.68)), (int(100 * s), int(130 * s)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.5)


def frame(W, H):
    yy, xx = np.mgrid[0:H, 0:W]; rng = np.random.default_rng(1)
    f = np.dstack([xx / W, yy / H, np.full((H, W), 0.45)]).astype(np.float32)
    return np.clip(f * 0.8 + 0.1 + rng.normal(0, 0.03, (H, W, 1)).astype(np.float32), 0, 1)


def mk(W, H, u, mask=None, F=None, src=None, state=None, dur=DUR, i=0):
    F = frame(W, H) if F is None else F; src = F if src is None else src
    m = person(W, H) if mask is None else mask
    return Ctx(F, src, m, u * dur, dur, i, 25, load_palette("neutral-mono"), {} if state is None else state)


def run(name, W, H, u, params=None, **kw):
    ctx = mk(W, H, u, **kw); p = {**fx.get_effect(name)["defaults"], **(params or {})}
    return fx.get_effect(name)["fn"](ctx, p), ctx


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", SIZES)
def test_runs_everywhere(name, W, H):
    st = {}
    for u in (0.0, 0.5, 1.0):
        F = frame(W, H); M = person(W, H); F0, M0 = F.copy(), M.copy()
        out = fx.apply_frame(name, F, F, M, u * DUR, DUR, 0, 25, load_palette("neutral-mono"), {}, st)    # through the engine: default mix_in is exercised
        assert out.shape == F.shape and out.dtype == np.float32 and np.isfinite(out).all()
        assert out.min() >= -1e-3 and out.max() <= 1 + 1e-3
        assert np.array_equal(F, F0) and np.array_equal(M, M0)


@pytest.mark.parametrize("name", NAMES)
def test_deterministic_and_empty_matte(name):
    a, _ = run(name, 270, 480, 0.6); b, _ = run(name, 270, 480, 0.6)
    assert np.array_equal(a, b)
    e = np.zeros((480, 270), np.float32)
    for u in (0.0, 0.4, 1.0):
        o, _ = run(name, 270, 480, u, mask=e); assert np.isfinite(o).all() and o.shape == (480, 270, 3)


# ---------------------------------------------------------------- letter_dive
def test_letter_dive_ends_on_frame():
    o, c = run("letter_dive", 320, 320, 1.0); assert np.abs(o - c.frame).max() < 0.01
    o0, c0 = run("letter_dive", 320, 320, 0.0); assert np.abs(o0 - c0.frame).mean() > 0.2          # starts as a sheet of paper


def _live_share(o, paper):
    return float((np.abs(o - paper).max(-1) > 0.12).mean())


def test_letter_dive_hole_shows_live_frame_and_grows():
    W = H = 320; paper = np.array(S.rgbf(mk(W, H, 0), "paper"), np.float32)
    hold, c = run("letter_dive", W, H, 0.5)
    share_hold = _live_share(hold, paper); assert 0.03 < share_hold < 0.5                           # only the letters show video
    late, _ = run("letter_dive", W, H, 0.85); assert _live_share(late, paper) > share_hold + 0.1  # the hole grows during the dive
    live = np.abs(hold - paper).max(-1) > 0.3
    assert np.abs(hold[live] - c.frame[live]).mean() < 0.2 and live.any()                            # what shows through is the live frame


def test_letter_dive_params():
    red, _ = run("letter_dive", 320, 320, 0.5, {"sheet": "#ff0000"}); assert red[0, 0, 0] > 0.8 and red[0, 0, 1] < 0.3
    a, _ = run("letter_dive", 320, 320, 0.5); b, _ = run("letter_dive", 320, 320, 0.5, {"text": "go"})
    assert np.abs(a - b).mean() > 0.01


# ---------------------------------------------------------------- layer_explode
def _bg(ctx): return np.array(S.rgbf(ctx, "bg"), np.float32) * 0.45


def test_layer_explode_ends_flat():
    for u in (0.0, 1.0):
        o, c = run("layer_explode", 320, 320, u); assert np.abs(o - c.frame).max() < 1e-3


def test_layer_explode_stack_spreads():
    W = H = 320; a, c = run("layer_explode", W, H, 0.22); b, _ = run("layer_explode", W, H, 0.5)
    bg = _bg(c)
    def width(o):
        cols = (np.abs(o[int(H * 0.3):int(H * 0.8)] - bg).max(-1) > 0.08).any(0); xs = np.nonzero(cols)[0]; return xs.max() - xs.min() if len(xs) else 0
    assert width(b) > width(a) + 15                                                                  # sheets move apart in depth
    assert np.abs(b[2, 2] - bg).max() < 0.05                                                         # backdrop around the stack
    assert np.abs(b - c.frame).mean() > 0.1


def test_layer_explode_params():
    base, _ = run("layer_explode", 320, 320, 0.5)
    no_plate, _ = run("layer_explode", 320, 320, 0.5, {"plates": [], "sound": False, "labels": False})
    assert np.abs(base - no_plate).mean() > 0.003
    flat, c = run("layer_explode", 320, 320, 0.5, {"yaw": 0.0, "pitch": 0.0})
    assert np.abs(flat - base).mean() > 0.02


# ---------------------------------------------------------------- paper_tear
def _same(o, ref, tol=0.02): return float((np.abs(o - ref).max(-1) < tol).mean())


def test_paper_tear_ends_on_src_starts_on_frame():
    F = frame(320, 320); src = np.clip(F * 0.5 + 0.2, 0, 1).astype(np.float32)
    o1, _ = run("paper_tear", 320, 320, 1.0, F=F, src=src); assert np.array_equal(o1, src)
    o0, _ = run("paper_tear", 320, 320, 0.0, {"sheet": "frame"}, F=F, src=src); assert np.abs(o0 - F).max() < 1e-4


def test_paper_tear_opens_top_first_and_reveals_more_over_time():
    F = frame(320, 320); src = np.clip(1 - F, 0, 1).astype(np.float32)
    a, _ = run("paper_tear", 320, 320, 0.1, {"sheet": "frame"}, F=F, src=src)
    b, _ = run("paper_tear", 320, 320, 0.5, {"sheet": "frame"}, F=F, src=src)
    c, _ = run("paper_tear", 320, 320, 0.8, {"sheet": "frame"}, F=F, src=src)
    top, bot = slice(0, 60), slice(260, 320)
    assert _same(a[top], src[top], 0.03) > _same(a[bot], src[bot], 0.03) + 0.01 or _same(a[bot], F[bot]) > 0.95   # bottom still intact
    assert _same(a[bot], F[bot]) > 0.9
    assert _same(c, src) > _same(b, src) > _same(a, src)                                              # more clip uncovered over time


def test_paper_tear_sheet_modes_and_reveal():
    F = frame(240, 240); changed = np.clip(F * 0.5, 0, 1).astype(np.float32)
    auto_frame, _ = run("paper_tear", 240, 240, 0.0, F=changed, src=F)
    assert np.abs(auto_frame - changed).max() < 1e-4                                                  # auto -> frame when it was changed
    auto_open, _ = run("paper_tear", 240, 240, 0.0, F=F, src=F)
    assert np.array_equal(auto_open, F)                                                               # choice still open: the plain frame, no paper flash
    auto_paper, _ = run("paper_tear", 240, 240, 0.1, F=F, src=F)
    assert np.abs(auto_paper - F).mean() > 0.1                                                        # auto -> paper when it was not
    col, _ = run("paper_tear", 240, 240, 0.6, {"reveal": "#00ff00", "sheet": "frame"}, F=F, src=F)
    assert ((col[..., 1] > 0.9) & (col[..., 0] < 0.1)).mean() > 0.05


# ---------------------------------------------------------------- blow_away
def test_blow_away_ends_on_clean_plate():
    st = {}; o, c = run("blow_away", 320, 320, 1.0, state=st)
    assert np.abs(o - S.clean_plate(c)).max() < 1e-6
    o2, c2 = run("blow_away", 320, 320, 0.96); assert np.abs(o2 - S.clean_plate(c2)).max() < 1e-6


def test_blow_away_person_dissolves_progressively():
    W = H = 320; m = person(W, H); body = m > 0.5
    def gone(u, params=None, st=None):
        o, c = run("blow_away", W, H, u, params, state=st if st is not None else {})
        return float((np.abs(o - c.frame).max(-1)[body] > 0.05).mean()), o, c
    st = {}
    g0, _, _ = gone(0.0, st=st); g1, _, _ = gone(0.3, st=st); g2, _, _ = gone(0.6, st=st); g3, _, _ = gone(0.8, st=st)
    assert g0 < 0.02 and g1 < g2 < g3 and g3 > 0.6
    _, o, c = gone(0.3, st=st)
    far = np.zeros((H, W), bool); far[:20, :20] = True                                                # background far from the person stays
    assert np.abs(o[far] - c.frame[far]).max() < 0.02


def test_blow_away_wind_direction():
    W = H = 320; body = person(W, H) > 0.5; ys, xs = np.nonzero(body); mid = (xs.min() + xs.max()) // 2
    def side(direction):
        st = {}; o, c = run("blow_away", W, H, 0.3, {"direction": direction, "particles": 10}, state=st)
        ch = np.abs(o - c.frame).max(-1) > 0.05; return ch[:, :mid][body[:, :mid]].mean(), ch[:, mid:][body[:, mid:]].mean()
    l0, r0 = side(0.0); l1, r1 = side(180.0)
    assert l0 > r0 and r1 > l1                                                                        # front starts where the wind comes from


def test_blow_away_dust_exists():
    W = H = 320; st = {}
    o, c = run("blow_away", W, H, 0.5, {"particles": 6000}, state=st)
    o0, _ = run("blow_away", W, H, 0.5, {"particles": 0 + 1}, state={})
    assert np.abs(o - o0).mean() > 0.003                                                              # the dust adds to the picture


# ---------------------------------------------------------------- window end, chain, odd sizes, extreme params
PAL = load_palette("neutral-mono")


def _window(name, W=128, H=128, params=None, mask=None, dur=2.5, fps=30, F=None, src=None):
    """Render every frame of a window with the engine's real timing (last frame at t = dur - 1/fps).
    Returns (last_out, F, state)."""
    F = frame(W, H) if F is None else F; src = F if src is None else src
    m = person(W, H) if mask is None else mask; st = {}; out = None
    for i in range(int(round(dur * fps))):
        out = fx.apply_frame(name, F, src, m, i / fps, dur, i, fps, PAL, params or {}, st)
    return out, F, st


@pytest.mark.parametrize("name", ["letter_dive", "layer_explode", "paper_tear"])
def test_last_rendered_frame_is_the_plain_frame(name):
    out, F, _ = _window(name)
    assert np.abs(out - F).max() < 1e-3


def test_blow_away_last_rendered_frame_is_the_clean_plate():
    out, F, st = _window("blow_away")
    c = Ctx(F, F, person(128, 128), 0.0, 2.5, 0, 30, PAL, st)
    assert np.abs(out - S.clean_plate(c)).max() < 1e-6


def test_blow_away_keeps_an_earlier_grade_and_leaves_an_empty_matte_alone():
    F = frame(128, 128); graded = np.clip(F * 0.5, 0, 1).astype(np.float32)
    out, _, _ = _window("blow_away", F=graded, src=F)
    assert out.mean() < F.mean() * 0.75                                           # the room it leaves is the graded one, not the source
    e = np.zeros((128, 128), np.float32); out2, _, _ = _window("blow_away", mask=e)
    assert np.array_equal(out2, F)                                                # nobody in the picture: unchanged


def test_paper_tear_after_press_front_chain():
    from fx.effects import press_front  # noqa: F401
    W = H = 160; F = frame(W, H); m = person(W, H); dur, fps = 2.5, 30; st1, st2 = {}, {}; firsts = None
    for i in range(int(round(dur * fps))):
        t = i / fps
        page = fx.apply_frame("press_front", F, F, m, t, dur, i, fps, PAL, {}, st1)
        out = fx.apply_frame("paper_tear", page, F, m, t, dur, i, fps, PAL, {"sheet": "frame"}, st2)
        if i == 0: firsts = (page, out)
    assert np.abs(firsts[1] - firsts[0]).max() < 1e-4                              # first frame is the page
    assert np.abs(out - F).max() < 1e-3                                           # last rendered frame is the source


def test_paper_tear_auto_re_decides_until_the_tear_opens_then_locks():
    W = H = 96; F = frame(W, H); changed = np.clip(F * 0.5, 0, 1).astype(np.float32); m = person(W, H); st = {}
    fn = lambda fr, i: fx.apply_frame("paper_tear", fr, F, m, i / 30, 2.5, i, 30, PAL, {}, st)
    fn(F, 0); assert st["_pt_mode"] == "paper"                                     # first frame equals the source (e.g. an effect fading in)
    fn(changed, 1); assert st["_pt_mode"] == "frame"                               # a later frame differs: it is re-decided
    for i in range(2, 30): fn(changed if i < 10 else F, i)
    assert st["_pt_mode"] == "frame"                                               # locked once the tear opens


def test_paper_tear_sheet_image_goes_through_load_cover(tmp_path):
    img = np.zeros((40, 80, 3), np.uint8); img[..., 1] = 200; p = tmp_path / "sheet.png"; cv2.imwrite(str(p), img)
    out, _ = run("paper_tear", 96, 96, 0.0, {"sheet": str(p)})
    assert out[48, 48, 1] > 0.6 and out[48, 48, 0] < 0.2                          # the image fills the frame
    with pytest.raises(ValueError): run("paper_tear", 96, 96, 0.0, {"sheet": str(tmp_path / "missing.png")})


def test_letter_dive_blank_text_returns_the_frame_and_font_accepts_a_name():
    for t in ("", "   ", "\n"):
        o, c = run("letter_dive", 160, 160, 0.5, {"text": t}); assert np.array_equal(o, c.frame)
    o, c = run("letter_dive", 160, 160, 0.5, {"font": "sans-black"}); assert np.isfinite(o).all()


def test_layer_explode_labels_keep_a_gap_and_use_the_label_params():
    a, _ = run("layer_explode", 320, 320, 0.5, {"room_label": "BACK", "you_label": "PERSON", "sound_label": "AUDIO"})
    b, _ = run("layer_explode", 320, 320, 0.5)
    assert np.abs(a - b).mean() > 1e-4                                            # the words changed
    z, _ = run("layer_explode", 320, 320, 0.5, {"tip_end": 0.0}); assert np.isfinite(z).all()


EXTREME = {
    "letter_dive": [dict(text=""), dict(text="a"), dict(text="very long text that goes on and on " * 3), dict(text="a\nb\nc"), dict(dive_letter=99)],
    "layer_explode": [dict(plates=[]), dict(plates=[dict(label="", text="")], sound=False, labels=False), dict(tip_end=0.0), dict(gap=0.0),
                      dict(room_label="", you_label="", sound_label="")],
    "paper_tear": [dict(sheet="frame"), dict(sheet="paper"), dict(x=0.0), dict(x=1.0), dict(open_end=0.0), dict(reveal="#ff0000")],
    "blow_away": [dict(particles=0), dict(particles=1), dict(life=0.01), dict(direction=360.0)],
}


@pytest.mark.parametrize("name", NAMES)
def test_odd_size_and_extreme_params_do_not_raise(name):
    W, H = 333, 517
    for prm in [{}] + EXTREME[name]:
        for u in (0.0, 0.5, 1.0):
            out, _ = run(name, W, H, u, prm)
            assert out.shape == (H, W, 3) and np.isfinite(out).all(), (name, prm, u)


@pytest.mark.parametrize("txt", ["​", "﻿", "​​\n﻿"])
def test_letter_dive_text_without_visible_glyphs_returns_the_frame(txt):
    F = np.full((320, 180, 3), 0.4, np.float32); M = np.zeros((320, 180), np.float32); M[60:260, 40:140] = 1
    out = fx.apply_frame("letter_dive", F, F, M, 0.5, 2.0, 15, 30, fx.load_palette(), {"text": txt}, {})
    assert np.array_equal(out, F)


def test_paper_tear_auto_never_flashes_paper_while_the_choice_is_open():
    from fx.effects import voice_note  # noqa: F401
    W, H, dur, fps = 270, 480, 2.5, 30; F = frame(W, H); m = person(W, H); st1, st2 = {}, {}
    sheet = S.paper(H, W, (0.953, 0.925, 0.867)); kinds = []
    for i in range(4):
        t = i / fps
        mid = fx.apply_frame("voice_note", F, F, m, t, dur, i, fps, PAL, {}, st1)
        out = fx.apply_frame("paper_tear", mid, F, m, t, dur, i, fps, PAL, {"mix_in": 0.0}, st2)     # no fade-in: shows the raw choice
        near_paper = float(np.abs(out - sheet).mean()); near_frame = float(np.abs(out - mid).mean())
        kinds.append("paper" if near_paper < 0.5 * near_frame else "frame")
    assert "paper" not in kinds, kinds


# ---- review fixes
def _big(W, H):
    F = np.full((H, W, 3), 0.4, np.float32); M = np.zeros((H, W), np.float32); M[H // 4:3 * H // 4, W // 3:2 * W // 3] = 1
    return F, M


@pytest.mark.parametrize("txt,W,H", [("A", 1920, 1080), ("!", 1080, 1920), ("I", 1280, 720), ("A\nB\nC", 1080, 1920), ("I", 1080, 1920)])
def test_letter_dive_one_letter_and_stacked_short_words_render(txt, W, H):
    """Old: DecompressionBombError (262 million pixels) for "A" at 1920 x 1080, "!" at 1080 x 1920 and "I" at 1280 x 720."""
    F, M = _big(W, H); st = {}
    for t in (0.0, 0.9, 1.3):
        out = fx.apply_frame("letter_dive", F, F, M, t, 1.4, int(t * 30), 30, load_palette("neutral-mono"), {"text": txt}, st)
        assert out.shape == F.shape and np.isfinite(out).all() and out.min() >= -1e-3 and out.max() <= 1 + 1e-3
    g = st["_ld"]
    assert g["sdf_lo"].size <= letter_dive.LO_BUDGET and g["hi"].size <= letter_dive.LO_BUDGET     # the biggest rasters it asks for
    assert g["sdf_lo"].size < 5e7 and g["hi"].size < 1e7                                            # well under Pillow's 89 million pixel warning
    big_glyph = max((i["bb"][2] - i["bb"][0]) * (i["bb"][3] - i["bb"][1]) for i in g["items"]) * g["K_hi"] ** 2
    assert big_glyph <= letter_dive.HI_GLYPH_BUDGET * 1.01 and big_glyph < 5e7                      # old: 152 million pixels for "I" at 1080 x 1920


@pytest.mark.parametrize("txt,W,H", [("A", 1080, 1920), ("A\nB\nC", 1080, 1920), ("A\nB\nC\nD", 1920, 1080), ("dive.", 1920, 1080), ("I", 1920, 1080)])
def test_letter_dive_word_block_fits_the_frame_in_both_directions(txt, W, H):
    F, M = _big(W, H); ctx = Ctx(F, F, M, 0.8, 1.4, 24, 30, load_palette("neutral-mono"), {})
    p = {**fx.get_effect("letter_dive")["defaults"], "text": txt}
    g = letter_dive._build(ctx, p); bb = [i["bb"] for i in g["items"]]
    w = max(b[2] for b in bb) - min(b[0] for b in bb); h = max(b[3] for b in bb) - min(b[1] for b in bb)       # the block in sheet units = frame px at the word view
    assert w <= p["fit"] * W * 1.02 and h <= p["fit"] * H * 1.02, (w, h)        # old: "A\nB\nC" at 1080 x 1920 was 1.6 frame heights tall


def test_letter_dive_coarse_sheet_stays_inside_a_pixel_budget(monkeypatch):
    monkeypatch.setattr(letter_dive, "LO_BUDGET", 5e5)
    F, M = _big(640, 360); ctx = Ctx(F, F, M, 0.8, 1.4, 24, 30, load_palette("neutral-mono"), {})
    g = letter_dive._build(ctx, {**fx.get_effect("letter_dive")["defaults"], "text": "WIDE WORD"})
    assert g["sdf_lo"].size <= 5e5 and g["K_lo"] < letter_dive.K_LO


# the normal look must not move: block-average fingerprints (4 x 6 grid of the mean over the colour channels, in 1/100) of the
# default word, taken from the version before the size cap and pixel budget
_LD_REF = {
    (360, 640, 0.2): [98, 86, 64, 57, 83, 98, 71, 85, 59, 47, 80, 95, 89, 98, 69, 54, 82, 98, 70, 84, 76, 73, 83, 92],
    (360, 640, 1.1): [91, 98, 98, 98, 99, 98, 62, 92, 82, 85, 97, 88, 50, 98, 81, 57, 81, 83, 82, 94, 99, 91, 90, 97],
    (640, 360, 0.5): [98, 97, 98, 99, 98, 98, 90, 66, 74, 91, 86, 99, 74, 72, 71, 76, 70, 90, 98, 98, 98, 98, 98, 98],
}


@pytest.mark.parametrize("W,H,t", sorted(_LD_REF))
def test_letter_dive_default_word_looks_as_before(W, H, t):
    F = frame(W, H); M = person(W, H)
    out = fx.apply_frame("letter_dive", F, F, M, t, 1.4, int(round(t * 30)), 30, load_palette(), {}, {})
    grid = cv2.resize(out.mean(2), (6, 4), interpolation=cv2.INTER_AREA).ravel()
    assert np.abs(grid * 100 - np.array(_LD_REF[(W, H, t)])).max() < 1.01, np.round(grid * 100).astype(int).tolist()


def test_letter_dive_sdf_matches_the_plain_numpy_formula():
    """The in-place _sdf (it runs on sheets of millions of pixels) gives exactly the old values."""
    r = np.random.default_rng(1); m = (cv2.GaussianBlur((r.random((120, 160)) > 0.5).astype(np.float32), (0, 0), 3) * 255).astype(np.uint8)
    m = np.clip((m.astype(np.float32) - 110) * 4, 0, 255).astype(np.uint8)
    m[0, :] = np.arange(160) % 256; m[1, :96] = np.arange(160, 256)       # every byte value once, so a threshold that is off by one shows
    a = m.astype(np.float32) / 255.0; ins = (a >= 0.5).astype(np.uint8)
    din = cv2.distanceTransform(ins, cv2.DIST_L2, 5); dout = cv2.distanceTransform(1 - ins, cv2.DIST_L2, 5)
    want = np.where(ins > 0, din - 0.5, -(dout - 0.5)).astype(np.float32)
    edge = (a > 0.02) & (a < 0.98); want[edge] = np.clip(a[edge] - 0.5, -0.5, 0.5)
    assert np.array_equal(letter_dive._sdf(m), want)

