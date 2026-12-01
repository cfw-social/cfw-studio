"""Fast tests with synthetic frames + a synthetic mask (no models needed)."""
import numpy as np, cv2, pytest
import fx
from fx.compose import f32

def synth(W=270, H=480):
    yy, xx = np.mgrid[0:H, 0:W]
    frame = np.dstack([(xx / W * 255), (yy / H * 255), np.full_like(xx, 120)]).astype(np.uint8)
    mask = np.zeros((H, W), np.float32); cv2.ellipse(mask, (W // 2, H // 2), (60, 130), 0, 0, 360, 1.0, -1)
    return f32(frame), cv2.GaussianBlur(mask, (0, 0), 2)

@pytest.mark.parametrize("name", sorted(fx.list_effects()))
def test_effect_runs(name):
    F, M = synth(); pal = fx.load_palette(); st = {}
    params = {"rects": [[0, 0, 0.5, 0.2]]} if name == "redact" else {}
    for i in range(4):
        out = fx.apply_frame(name, F, F, M, t=i / 30 + 0.5, dur=2.0, i=i, fps=30, palette=pal, params=params, state=st)
        assert out.shape == F.shape and np.isfinite(out).all()

def test_palette_presets():
    assert fx.color(fx.load_palette(), "accent") == (253, 161, 7)
    assert fx.color(fx.load_palette("neutral-mono"), "text") == (255, 255, 255)
    assert fx.color(fx.load_palette({"roles": {"accent": "#112233"}}), "accent") == (17, 34, 51)

def test_easing():
    assert fx.ease("out_cubic", 0) == 0 and fx.ease("out_cubic", 1) == 1
    k = fx.Keyframes([(0, 0.0), (1, 10.0)], "linear"); assert abs(k(0.5) - 5) < 1e-6

def test_recipe_mask_src(tmp_path):
    """mask_src: segment on one copy of the source, render another (e.g. a privacy-blurred copy)."""
    import json, os, shutil
    if not shutil.which("ffmpeg"): pytest.skip("ffmpeg not on PATH")
    clip = os.path.join(os.path.dirname(__file__), "..", "examples", "assets", "synthetic_mannequin.mp4")
    clip = os.path.abspath(clip)
    out = tmp_path / "out.mp4"
    r = {"out": str(out), "size": [180, 320], "fps": 30, "seg": {"backend": "chroma", "chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"},
         "segments": [{"src": clip, "mask_src": clip, "in": 0.0, "dur": 0.3,
                       "effects": [{"name": "spotlight", "params": {"sparkles": 5}}]}]}  # deprecated alias of limelight
    p = tmp_path / "r.json"; p.write_text(json.dumps(r))
    fx.run_recipe(str(p), log=lambda *a: None)
    assert out.exists() and out.stat().st_size > 0


def test_text_render_and_measure_multiline_give_int_sizes():
    from fx import text as T
    a = T.render("BIG\nHIT", "nunito", 60, stroke=3)
    assert a.ndim == 3 and a.shape[2] == 4 and a.shape[0] > 0 and a.shape[1] > 0
    w, h = T.measure("BIG\nHIT", "nunito", 60, 3)
    assert isinstance(w, int) and isinstance(h, int)
    assert h > T.measure("BIG", "nunito", 60, 3)[1]


@pytest.mark.parametrize("name,key", [("stamp", "text"), ("label", "text")])
def test_older_text_effects_accept_a_line_break(name, key):
    F = np.full((320, 180, 3), 0.4, np.float32); M = np.zeros((320, 180), np.float32); M[80:300, 50:130] = 1
    out = fx.apply_frame(name, F, F, M, 0.5, 1.0, 15, 30, fx.load_palette(), {key: "BIG\nHIT"}, {})
    assert out.shape == F.shape and np.isfinite(out).all()


@pytest.mark.parametrize("raw", ["a\r\nb", "a\rb"])
def test_text_treats_a_carriage_return_as_a_line_break(raw):
    from fx import text as T
    assert np.array_equal(T.render(raw, "nunito", 40), T.render("a\nb", "nunito", 40))
    assert T.measure(raw, "nunito", 40) == T.measure("a\nb", "nunito", 40)
    assert T.fit_size(raw, "nunito", 300) == T.fit_size("a\nb", "nunito", 300)


def test_text_render_stays_a_cached_function():
    from fx import text as T
    assert all(hasattr(T.render, n) for n in ("cache_info", "cache_clear", "__wrapped__"))


def test_text_still_takes_bytes():
    """Bytes text rendered before the carriage-return fix; the fix only rewrites real strings."""
    from fx import text as T
    assert np.array_equal(T.render(b"abc", "nunito", 40), T.render("abc", "nunito", 40))
    assert T.measure(b"abc", "nunito", 40) == T.measure("abc", "nunito", 40)


@pytest.mark.parametrize("name,params", [("stamp", {"text": "BIG{}HIT"}), ("label", {"text": "BIG{}HIT"}), ("backdrop_words", {"text": "BIG{}HIT", "drift": 0})])
def test_older_text_effects_accept_a_carriage_return(name, params):
    F = np.full((320, 180, 3), 0.4, np.float32); M = np.zeros((320, 180), np.float32); M[80:300, 50:130] = 1
    def run(sep):
        p = {k: v.format(sep) if isinstance(v, str) else v for k, v in params.items()}
        return fx.apply_frame(name, F, F, M, 0.5, 1.0, 15, 30, fx.load_palette(), p, {})
    assert np.array_equal(run("\r\n"), run("\n"))


@pytest.mark.parametrize("name,params", [
    ("limelight", {"word": "LIT", "bg_blur": 2, "beam": False, "sparkles": 0}),
    ("backdrop_words", {"text": "PUNCH", "bg_dim": 0.2, "drift": 0}),
    ("glass_widgets", {"layer": "behind"}),
    ("checklist", {"reframe": {"scale": 1.1, "x": -0.2}, "pos": [0.48, 0.1], "width": 0.48}),
    ("editor_timeline", {"headline": "Cut in code", "headline_accent": "code"}),
    ("command_window", {"done": ["a", "b"], "ui_scale": 1.3}),
    ("backdrop_words", {"text": "LIGHTS\nON", "glow": "glow", "drift": 0}),
    ("progress_list", {"items": ["a", "b", "c"], "steps": [0.1, 0.5, 0.9], "ui_scale": 1.3, "chip": True}),
    ("clone_wall", {"word": "24", "cols": 4, "rows": 4}),
    ("app_card", {"highlight": "one", "tagline": "Only one place.", "zoom_at": 0.6, "ui_scale": 1.2}),
    ("comment_sheet", {"comments": [{"user": "a", "text": "hi"}], "type_at": 0.2, "type_dur": 0.4, "post_at": 0.9}),
    ("studio_split", {"click_at": 0.6, "split": 0.45}),
    ("follow_button", {"tap_at": 0.6, "label": "Join", "done_label": "Joined"}),
])
def test_optional_params_run(name, params):
    F, M = synth(); pal = fx.load_palette(); st = {}
    for i in range(6):
        out = fx.apply_frame(name, F, F, M, t=i * 0.3, dur=2.0, i=i, fps=30, palette=pal, params=params, state=st)
        assert out.shape == F.shape and np.isfinite(out).all()

def test_match_cut_word_stays_locked():
    """The boxed word is at the same pixels on every page and after the burst."""
    F, M = synth(); pal = fx.load_palette(); st = {}; H, W = F.shape[:2]
    p = {"word": "LOCK", "cut": 0.1, "box": [0.5, 0.44], "box_w": 0.34, "box_h": 0.11, "box_shadow": False}
    bw, bh = int(0.34 * W), int(0.11 * W); x0, y0 = int(0.5 * W - bw / 2) + 2, int(0.44 * H - bh / 2) + 2
    crops = []
    for i, t in enumerate([0.05, 0.15, 0.25, 0.35, 1.5]):
        out = fx.apply_frame("match_cut", F, F, M, t=t, dur=2.0, i=i, fps=30, palette=pal, params=p, state=st)
        crops.append(out[y0:y0 + bh - 4, x0:x0 + bw - 4])
    for c in crops[1:]: assert np.abs(c - crops[0]).max() < 1e-5

def test_command_window_hard_cut():
    F, M = synth(); pal = fx.load_palette(); st = {}
    p = {"type_at": 0.1, "type_dur": 0.3, "cut_at": 0.8}
    before = fx.apply_frame("command_window", F, F, M, t=0.5, dur=2.0, i=0, fps=30, palette=pal, params=p, state=st)
    after = fx.apply_frame("command_window", F, F, M, t=0.8, dur=2.0, i=1, fps=30, palette=pal, params=p, state=st)
    assert np.abs(before - F).mean() > 0.05
    assert np.array_equal(after, F)

def test_apply_effect_precomputed_matte(tmp_path):
    """--matte: a white matte means the subject is everywhere, so a behind-the-subject word is fully hidden."""
    import shutil
    if not shutil.which("ffmpeg"): pytest.skip("ffmpeg not on PATH")
    from fx.vio import Writer, read_frames
    W, H, n = 96, 160, 8
    clip, matte, out = tmp_path / "clip.mp4", tmp_path / "matte.mp4", tmp_path / "out.mp4"
    wc, wm = Writer(str(clip), W, H, 10, crf=0), Writer(str(matte), W, H, 10, crf=0)
    for i in range(n):
        wc.write(np.full((H, W, 3), 90 + i, np.uint8)); wm.write(np.full((H, W, 3), 255, np.uint8))
    wc.close(); wm.close()
    fx.apply_effect("backdrop_words", str(clip), str(out), params={"text": "HIDDEN", "shadow": 0}, matte=str(matte), log=lambda *a: None)
    a = np.stack(list(read_frames(str(clip), 0, n / 10, 10))).astype(np.float32)
    b = np.stack(list(read_frames(str(out), 0, n / 10, 10))).astype(np.float32)
    assert np.abs(a - b).max() <= 3


def test_follow_button_changes_once():
    """Before tap_at the pill shows the first label; after the ripple has gone it shows the second, and holds."""
    F, M = synth(); pal = fx.load_palette(); st = {}
    a = fx.apply_frame("follow_button", F, F, M, t=0.5, dur=2.0, i=15, fps=30, palette=pal, params={"tap_at": 0.8}, state=st)
    b = fx.apply_frame("follow_button", F, F, M, t=1.6, dur=2.0, i=48, fps=30, palette=pal, params={"tap_at": 0.8}, state=st)
    c = fx.apply_frame("follow_button", F, F, M, t=1.9, dur=2.0, i=57, fps=30, palette=pal, params={"tap_at": 0.8}, state=st)
    assert np.abs(a - b).max() > 0.1
    assert np.abs(b - c).max() < 1e-6


def test_clone_wall_keeps_subject_pixels():
    """Inside a solid matte the subject pixels are untouched (the wall only replaces the background)."""
    F, M = synth(); pal = fx.load_palette(); st = {}
    M = (M > 0.99).astype(np.float32)
    out = fx.apply_frame("clone_wall", F, F, M, t=1.0, dur=2.0, i=30, fps=30, palette=pal, params={"rim_strength": 0}, state=st)
    inside = M > 0.5
    assert np.abs(out[inside] - F[inside]).max() < 1e-5
    assert np.abs(out[~inside] - F[~inside]).mean() > 0.05
