"""Tests for the g3 effects: live_cursor, predict_keys, comment_drop, voice_note (synthetic frames, no models)."""
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx
from fx.palette import load_palette
from fx.effects import live_cursor, predict_keys, comment_drop, voice_note  # noqa: F401  (registers them)

NAMES = ["live_cursor", "predict_keys", "comment_drop", "voice_note"]
SIZES = [(270, 480), (320, 320), (480, 270)]
DUR = 2.0

def person(W, H, empty=False):
    m = np.zeros((H, W), np.float32)
    if empty: return m
    s = min(W, H) / 270
    cv2.ellipse(m, (W // 2, int(H * 0.28)), (int(30 * s), int(38 * s)), 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (W // 2, int(H * 0.68)), (int(90 * s), int(120 * s)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.5)

def frame(W, H):
    yy, xx = np.mgrid[0:H, 0:W]
    return np.dstack([xx / W * 0.5 + 0.2, yy / H * 0.4 + 0.2, np.full((H, W), 0.5)]).astype(np.float32)

def run(name, u, W=270, H=480, params=None, mask=None, state=None, palette=None):
    F = frame(W, H); M = person(W, H) if mask is None else mask
    F0, M0 = F.copy(), M.copy()
    out = fx.apply_frame(name, F, F, M, u * DUR, DUR, 0, 30, palette or load_palette(), params or {}, {} if state is None else state)
    assert np.array_equal(F, F0) and np.array_equal(M, M0), "input modified"
    return F0, out

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", SIZES)
def test_runs_all_sizes(name, W, H):
    for u in (0.0, 0.5, 1.0):
        F, out = run(name, u, W, H)
        assert out.shape == F.shape and np.isfinite(out).all() and out.min() >= -1e-3 and out.max() <= 1 + 1e-3

@pytest.mark.parametrize("name", NAMES)
def test_deterministic_and_empty_matte(name):
    _, a = run(name, 0.6); _, b = run(name, 0.6)
    assert np.array_equal(a, b)
    for u in (0.1, 0.6):
        run(name, u, mask=person(270, 480, empty=True))

@pytest.mark.parametrize("name", NAMES)
def test_not_noop_midway(name):
    F, out = run(name, 0.6); assert np.abs(out - F).max() > 0.2

# ---- live_cursor
def test_live_cursor_box_grows_and_fades():
    F, a = run("live_cursor", 0.25); _, b = run("live_cursor", 0.5)
    assert (np.abs(b - F).sum(-1) > 0.05).sum() > (np.abs(a - F).sum(-1) > 0.05).sum()
    _, end = run("live_cursor", 1.0); assert np.abs(end - F).max() < 1e-3

def test_live_cursor_subject_pixels_get_a_box_outline_and_target_param():
    F, a = run("live_cursor", 0.6, params={"target": "subject"})
    F, b = run("live_cursor", 0.6, params={"target": [0.1, 0.1, 0.3, 0.3]})
    assert np.abs(a - b).max() > 0.2
    F, c = run("live_cursor", 0.6, params={"name": ""}); F, d = run("live_cursor", 0.6)
    assert np.abs(c - d).max() > 0.2          # the name tag is drawn

def test_live_cursor_colour_param():
    _, a = run("live_cursor", 0.6, params={"color": "#ff0000"}); _, b = run("live_cursor", 0.6, params={"color": "#0000ff"})
    assert a[..., 0].sum() - b[..., 0].sum() > 0 and b[..., 2].sum() - a[..., 2].sum() > 0

# ---- predict_keys
def keyboard_rows(out, F, H):
    return (np.abs(out - F).sum(-1) > 0.05)[int(H * 0.55):].mean()

def test_predict_keys_slides_up_and_back():
    F, a = run("predict_keys", 0.02); _, b = run("predict_keys", 0.5); _, c = run("predict_keys", 1.0)
    assert keyboard_rows(a, F, 480) < keyboard_rows(b, F, 480) and np.abs(c - F).max() < 1e-3
    assert np.abs(b[:int(480 * 0.5)] - F[:int(480 * 0.5)]).max() < 1e-6      # top half untouched

def test_predict_keys_text_grows():
    def ink(u):
        F, o = run("predict_keys", u, 1080 // 4, 1080 // 4 * 2)
        h = F.shape[0]; y0 = int(h * 0.62); band = np.abs(o - F).sum(-1)[y0:y0 + int(h * 0.06)]
        return (band > 0.05).sum()
    assert ink(0.62) >= ink(0.3) and ink(0.3) > 0
    _, a = run("predict_keys", 0.3, params={"text": "ab"}); _, b = run("predict_keys", 0.3, params={"text": "Predict keys"})
    assert np.abs(a - b).max() > 0.1

def test_predict_keys_completion_uses_accent_and_height_cap():
    _, a = run("predict_keys", 0.74, params={"accent": "#ff0000"}); _, b = run("predict_keys", 0.74, params={"accent": "#0000ff"})
    assert np.abs(a - b).max() > 0.1
    F, o = run("predict_keys", 0.5, 480, 270)
    assert np.abs(o[:int(270 * 0.5)] - F[:int(270 * 0.5)]).max() < 1e-6

# ---- comment_drop
def test_comment_drop_phases():
    F, a = run("comment_drop", 0.05); _, b = run("comment_drop", 0.3); _, c = run("comment_drop", 0.5); _, d = run("comment_drop", 0.78)
    cnt = lambda o: (np.abs(o - F).sum(-1) > 0.05).sum()
    assert cnt(a) > 0 and cnt(d) > cnt(c)            # a reply card arrives after the posted comment
    assert np.abs(b - c).max() > 0.1                 # card changes when posted
    _, e = run("comment_drop", 1.0); assert np.abs(e - F).max() < 1e-3

def test_comment_drop_word_falls_and_replies_param():
    F, a = run("comment_drop", 0.02); _, b = run("comment_drop", 0.1)
    top = lambda o: np.nonzero((np.abs(o - F).sum(-1) > 0.4)[:46].any(1))[0].max(initial=-1)
    assert top(b) > top(a)                           # the big word has moved further down
    _, r0 = run("comment_drop", 0.72, params={"replies": []}); _, r2 = run("comment_drop", 0.78, params={"replies": [{"handle": "a", "text": "x"}, {"handle": "b", "text": "y"}]})
    assert (np.abs(r2 - F).sum(-1) > 0.05).sum() > (np.abs(r0 - F).sum(-1) > 0.05).sum()

def test_comment_drop_heart_uses_hot_role():
    pal = lambda h: load_palette({"roles": {"hot": h}})
    _, a = run("comment_drop", 0.6, palette=pal("#ff0000")); _, b = run("comment_drop", 0.6, palette=pal("#0000ff"))
    assert np.abs(a - b).max() > 0.2

# ---- voice_note
def test_voice_note_slides_and_plays():
    F, a = run("voice_note", 0.05); _, b = run("voice_note", 0.3); _, c = run("voice_note", 0.8); _, e = run("voice_note", 1.0)
    cnt = lambda o: (np.abs(o - F).sum(-1) > 0.05).sum()
    assert cnt(b) > cnt(a) and np.abs(e - F).max() < 1e-3
    box = (slice(0, 70), slice(0, 190))
    assert np.abs(b[box] - c[box]).max() > 0.2        # playhead moved

def test_voice_note_params():
    _, a = run("voice_note", 0.5, params={"label": ""}); _, b = run("voice_note", 0.5)
    assert np.abs(a - b).max() > 0.2
    _, c = run("voice_note", 0.5, params={"avatar": False}); assert np.abs(c - b).max() > 0.1
    _, d = run("voice_note", 0.5, params={"levels": [1.0] * 10}); assert np.abs(d - b).max() > 0.1
    _, f = run("voice_note", 0.5, params={"pos": [0.3, 0.5]}); assert np.abs(f - b).max() > 0.2

# ---- predict_keys width / align
def changed_cols(o, F, thr=0.02):
    return np.nonzero((np.abs(o - F).sum(-1) > thr).any(0))[0]

def test_predict_keys_width_and_align():
    W = 270
    F, a = run("predict_keys", 0.5, params={"width": 0.7, "align": "left"}); c = changed_cols(a, F)
    assert len(c) and c.max() <= int(0.7 * W) + 1 and c.min() <= 3, "left aligned keyboard stays in the left 70%"
    F, b = run("predict_keys", 0.5, params={"width": 0.7, "align": "right"}); c = changed_cols(b, F)
    assert c.min() >= W - int(0.7 * W) - 1 and c.max() >= W - 3
    F, m = run("predict_keys", 0.5, params={"width": 0.7}); c = changed_cols(m, F)
    assert abs((c.min() + c.max()) / 2 - W / 2) < 4, "centred by default"
    F, full = run("predict_keys", 0.5); assert changed_cols(full, F).max() >= W - 3
    # balloon and chips still fit: everything drawn is inside the keyboard width, at every typing step
    for u in (0.25, 0.4, 0.6, 0.7):
        F, o = run("predict_keys", u, params={"width": 0.7, "align": "left"}); assert changed_cols(o, F).max() <= int(0.7 * W) + 1

def test_predict_keys_letters_are_large():
    """The key letters are about half the key height."""
    from fx.effects.predict_keys import _geometry
    W, H = 540, 960; F, o = run("predict_keys", 0.5, W, H, params={"height": 0.38, "text": " "})
    Hk = int(0.38 * H); G = _geometry(W, Hk); x, y, w, h, _ = G["keys"]["d"]
    key = o[H - Hk + int(y + 0.12 * h):H - Hk + int(y + 0.88 * h), int(x + 0.12 * w):int(x + 0.88 * w)]
    cap = np.median(key.reshape(-1, 3), 0); ink = (np.abs(key - cap).sum(-1) > 0.5).any(1); rows = np.nonzero(ink)[0]
    assert len(rows) and 0.4 * h <= (rows.max() - rows.min() + 1) <= 0.65 * h, "letter height about half the key height"

# ---- comment_drop width / x / story / word / heart
def run_dur(name, t, dur, params=None, W=270, H=480, palette=None):
    F = frame(W, H); M = person(W, H)
    return F, fx.apply_frame(name, F, F, M, t, dur, 0, 30, palette or load_palette(), params or {}, {})

def test_comment_drop_width_and_x():
    W = 270
    F, a = run("comment_drop", 0.6, params={"width": 0.5, "x": 0.0}); c = changed_cols(a, F, 0.08)
    assert c.min() <= 3 and c.max() <= int(0.5 * W) + 8, "nothing drawn right of the card width (soft shadow aside)"
    F, b = run("comment_drop", 0.6, params={"width": 0.5}); c = changed_cols(b, F, 0.08)
    assert abs((c.min() + c.max()) / 2 - W / 2) < 6 and c.max() - c.min() > 0.4 * W, "centred by default"
    F, d = run("comment_drop", 0.6, params={"width": 0.5, "x": 0.3}); c = changed_cols(d, F, 0.08)
    assert c.min() >= int(0.3 * W) - 8

def test_comment_drop_story_phases_finish_early_then_hold():
    F, a = run_dur("comment_drop", 2.5, 6.0); _, b = run_dur("comment_drop", 4.0, 6.0)
    assert np.abs(a - b).max() < 1e-3, "default story is 2.4 s, then the cards stay still"
    cnt = lambda o: (np.abs(o - F).sum(-1) > 0.05).sum()
    _, early = run_dur("comment_drop", 1.4, 4.2); assert cnt(early) > 0
    _, c = run_dur("comment_drop", 1.0, 6.0, {"story": 1.0}); _, d = run_dur("comment_drop", 3.0, 6.0, {"story": 1.0})
    assert np.abs(c - d).max() < 1e-3, "story=1.0: finished after one second"
    _, e = run_dur("comment_drop", 0.5, 6.0, {"story": 1.0}); assert np.abs(e - c).max() > 0.05
    _, f = run_dur("comment_drop", 5.99, 6.0); assert np.abs(f - F).max() < 0.2, "faded away at the end"

def test_comment_drop_big_word_is_small_and_fully_in_frame():
    for W, H in ((270, 480), (480, 270)):
        S = min(W, H); F, o = run("comment_drop", 0.01, W, H); m = (np.abs(o - F).sum(-1) > 0.3)[:int(0.15 * H) - 3]      # above the card
        rows = np.nonzero(m.any(1))[0]; assert len(rows) and rows.min() >= 1, "not cut off at the top edge"
        assert rows.max() - rows.min() + 1 <= 0.12 * S

def test_comment_drop_heart_is_inside_the_card_and_hot():
    W, H = 270, 480; pal = load_palette({"roles": {"hot": "#ff0000"}})
    F, o = run("comment_drop", 0.6, params={"width": 0.6, "x": 0.0}, palette=pal)
    hot = (o[..., 0] > 0.85) & (o[..., 1] < 0.35) & (o[..., 2] < 0.35); ys, xs = np.nonzero(hot)
    assert len(xs) > 15, "filled heart in the hot colour"
    assert xs.max() <= int(0.6 * W) and xs.min() >= 0.45 * W * 0.6, "heart sits at the right end of the card"


# ---------------------------------------------------------------- fix pass: timing, edges, text fit, extremes
import fx.effects.comment_drop as comment_drop_mod
DUR2, LAST_T = 2.5, 2.5 - 1 / 30        # fps 30: the last rendered frame of a 2.5 s window

def run_t(name, t, dur=DUR2, W=270, H=480, params=None, mask=None, state=None):
    F = frame(W, H); M = person(W, H) if mask is None else mask
    out = fx.apply_frame(name, F, F, M, t, dur, int(round(t * 30)), 30, load_palette(), params or {}, {} if state is None else state)
    return F, out

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("W,H", [(270, 480), (480, 270)])
def test_ending_is_complete_on_the_last_rendered_frame(name, W, H):
    F, out = run_t(name, LAST_T, W=W, H=H)
    assert np.abs(out - F).max() < 1e-4, "keyboard slid away / overlay faded out completely"
    F, mid = run_t(name, 0.55 * DUR2, W=W, H=H); assert np.abs(mid - F).max() > 0.2

def test_comment_drop_story_as_long_as_the_effect_still_ends_clean():
    F, out = run_t("comment_drop", LAST_T, params={"story": DUR2}); assert np.abs(out - F).max() < 1e-4

def tag_pixels(out):
    return (out[..., 0] > 0.9) & (out[..., 1] < 0.1) & (out[..., 2] > 0.9)

@pytest.mark.parametrize("target", [[0.55, 0.78, 0.45, 0.22], [0.6, 0.3, 0.4, 0.7], [0.0, 0.8, 1.0, 0.2], "subject", "head"])
@pytest.mark.parametrize("W,H", [(270, 480), (480, 270)])
def test_live_cursor_name_tag_stays_whole_inside_the_frame(target, W, H):
    P = {"target": target, "name": "Designer name", "tag_color": "#ff00ff", "tag_text": "#ffffff", "fade_out": 0.05}
    mask = person(W, H) if target != "subject" else np.zeros((H, W), np.float32)
    if target == "subject": mask[int(H * 0.55):, int(W * 0.5):] = 1.0              # a subject that fills the bottom right
    _, out = run_t("live_cursor", 0.7 * DUR2, W=W, H=H, params=P, mask=mask)
    _, ref = run_t("live_cursor", 0.7 * DUR2, W=W, H=H, params={**P, "target": [0.25, 0.25, 0.4, 0.4]}, mask=mask)
    n, nref = tag_pixels(out).sum(), tag_pixels(ref).sum()
    assert nref > 200 and n >= 0.95 * nref, "the whole tag is drawn, not cut off by the frame edge"

def test_live_cursor_tag_sits_beside_the_cursor_when_there_is_room():
    P = {"target": [0.2, 0.2, 0.4, 0.4], "name": "You", "tag_color": "#ff00ff", "tag_text": "#ffffff"}
    _, out = run_t("live_cursor", 0.7 * DUR2, params=P); ys, xs = np.nonzero(tag_pixels(out))
    box_x1, box_y1 = 0.6 * 270, 0.6 * 480
    assert xs.min() > box_x1 - 5 and ys.min() > box_y1 - 5, "below and right of the resting cursor, as before"

def test_comment_drop_fit_text_shrinks_to_a_floor_then_cuts_with_dots():
    fit = comment_drop_mod._fit_text
    s, sc = fit("short", 20, 400); assert s == "short" and sc == 1.0
    s, sc = fit("a bit longer text here", 20, 150); assert s == "a bit longer text here" and 0.55 <= sc < 1.0
    long = "word " * 80; s, sc = fit(long, 20, 150)
    assert sc == 0.55 and s.endswith("...") and len(s) < len(long) and fx.effects._scene.text_w(s, "sans-bold", 20 * 0.55) <= 150
    assert fit("", 20, 100) == ("", 1.0)
    s, sc = fit("x" * 50, 20, 1); assert s.endswith("...") and sc == 0.55          # a room that fits nothing still returns something drawable

@pytest.mark.parametrize("W,H", [(270, 480), (333, 517), (480, 270)])
def test_comment_drop_long_texts_do_not_crash(W, H):
    P = {"comment": "c" * 220, "word": "w" * 12, "replies": [{"handle": "h" * 40, "text": "r" * 260, "likes": 3}, {"handle": "b", "text": "d" * 300}]}
    for u in (0.1, 0.3, 0.5, 0.7, 0.95):
        F, out = run("comment_drop", u, W, H, P); assert np.isfinite(out).all() and out.shape == F.shape
    for P2 in ({"word": "W" * 200}, {"comment": "z" * 3000}, {"post_label": "P" * 80}):
        F, out = run("comment_drop", 0.5, W, H, P2); assert np.isfinite(out).all()

def test_comment_drop_time_label_and_reply_handle_are_params():
    _, a = run("comment_drop", 0.78); _, b = run("comment_drop", 0.78, params={"time_label": "now", "reply_handle": "someone"})
    assert np.array_equal(a, b), "the defaults are the old hard-coded strings"
    _, c = run("comment_drop", 0.78, params={"time_label": "5m"}); _, d = run("comment_drop", 0.78, params={"reply_handle": "a_much_longer_handle"})
    assert np.abs(c - a).max() > 0.05 and np.abs(d - a).max() > 0.05
    _, e = run("comment_drop", 0.78, params={"replies": [{"text": "HELLO"}], "reply_handle": "someone"}); assert np.array_equal(a, e), "a reply without a handle uses reply_handle"

EXTREME = {
    "live_cursor": [{"name": ""}, {"name": "N" * 120}, {"target": [0.9, 0.9, 0.5, 0.5]}, {"target": [0, 0, 0, 0]}, {"target": "subject"}, {"thickness": 0}, {"glide": 0.5, "drag_end": 0.4}, {"fade_out": 0}],
    "predict_keys": [{"text": ""}, {"text": "a"}, {"text": "Z"}, {"text": "x" * 300}, {"text": "  "}, {"text": "No keys: 123 !?"}, {"suggestions": {}, "words": []}, {"width": 0.0, "height": 0}, {"complete_last": False}],
    "comment_drop": [{"word": "", "comment": ""}, {"word": "A"}, {"likes": 0, "replies": []}, {"replies": [{}]}, {"width": 0.0}, {"story": 0}, {"story": 0.2}, {"comment": "x" * 500}],
    "voice_note": [{"bars": 0}, {"bars": 1}, {"bars": 400}, {"levels": [0.5]}, {"levels": []}, {"label": ""}, {"avatar": False}, {"seed": None}, {"seed": -4}, {"seed": 2.5}, {"time_from": 99999}, {"label": "L" * 100}],
}

@pytest.mark.parametrize("name", NAMES)
def test_odd_size_and_extreme_legal_params(name):
    for params in EXTREME[name]:
        for t in (0.0, 0.3 * DUR2, 0.6 * DUR2, LAST_T):
            F, out = run_t(name, t, W=333, H=517, params=params)
            assert out.shape == F.shape and np.isfinite(out).all() and out.min() >= -1e-3 and out.max() <= 1 + 1e-3, (name, params, t)

@pytest.mark.parametrize("name", NAMES)
def test_every_param_is_named_in_the_docstring(name):
    from fx.core import get_effect
    e = get_effect(name); assert [k for k in e["defaults"] if k not in e["fn"].__doc__] == []


# ---- review fixes
@pytest.mark.parametrize("glide,drag_end", [(0, 0), (0.0, 0.0), (0.4, 0.4), (0.0, 0.001), (0.9, 0.2)])
def test_live_cursor_zero_length_glide_and_drag_do_not_divide_by_zero(glide, drag_end):
    for u in (0.0, 0.0005, 0.3, 0.7, 1.0):
        F, out = run("live_cursor", u, params={"glide": glide, "drag_end": drag_end})      # old: ZeroDivisionError for glide = drag_end = 0
        assert out.shape == F.shape and np.isfinite(out).all()
