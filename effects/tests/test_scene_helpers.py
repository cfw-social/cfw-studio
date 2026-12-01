"""Tests for fx.effects._scene (synthetic frame + person matte, no models)."""
import math, os
import numpy as np, cv2, pytest
import fx
from fx.core import Ctx
from fx.palette import load_palette
from fx.effects import _scene as S

W, H = 270, 480
HEAD_C, HEAD_AX = (135, 120), (30, 38)        # head ellipse centre / semi-axes
KINDS = ["sans", "sans-bold", "sans-black", "serif", "serif-bold", "serif-italic", "mono", "mono-bold", "hand", "condensed"]

def person(dx=0):
    m = np.zeros((H, W), np.float32)
    cv2.ellipse(m, (HEAD_C[0] + dx, HEAD_C[1]), HEAD_AX, 0, 0, 360, 1.0, -1)
    cv2.ellipse(m, (135 + dx, 330), (100, 130), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), 1.5)

def frame():
    f = np.zeros((H, W, 3), np.float32); f[...] = (0.2, 0.4, 0.6); return f

def mkctx(mask=None, i=0, state=None):
    F = frame(); m = person() if mask is None else mask
    return Ctx(F, F, m, i / 30, 2.0, i, 30, load_palette(), {} if state is None else state)

def test_head_box():
    cx, cy, w, h = S.head(mkctx())
    assert abs(cx - HEAD_C[0]) < 10 and abs(cy - HEAD_C[1]) < 40
    assert w < 100 and abs(w - 2 * HEAD_AX[0]) < 30          # head width, not shoulders (200)
    assert 0.18 * 300 <= h <= 0.45 * 300

def test_head_empty_fallback():
    assert S.head(mkctx(np.zeros((H, W), np.float32))) == (W / 2, H * 0.3, W * 0.22, H * 0.2)

def test_head_smooth_move():
    ctx = mkctx(); a = S.head(ctx)
    ctx.mask = person(dx=40); b = S.head(ctx)
    assert a[0] < b[0] < a[0] + 40

def test_clean_plate():
    F = frame(); F[person() > 0.5] = (0.9, 0.1, 0.1)
    ctx = Ctx(F, F, person(), 0, 2.0, 0, 30, load_palette(), {})
    p = S.clean_plate(ctx)
    assert p.shape == F.shape and p.dtype == np.float32
    assert S.clean_plate(ctx) is p
    c = (135, 330); assert np.abs(p[c[1], c[0]] - F[c[1], c[0]]).max() > 0.2
    ctx.i = 5; assert S.clean_plate(ctx) is p
    q = S.clean_plate(ctx, every=5); assert q is not p

def test_paper():
    p = S.paper(60, 80)
    assert p.shape == (60, 80, 3) and p.dtype == np.float32 and p.min() >= 0 and p.max() <= 1
    assert not p.flags.writeable
    assert np.array_equal(p, S.paper(60, 80, seed=0)) and not np.array_equal(p, S.paper(60, 80, seed=1))

@pytest.mark.parametrize("kind", KINDS)
def test_pick_font(kind):
    f = S.pick_font(kind); assert isinstance(f, str) and f
    r = fx.text.render("Ag", f, 40); assert r.ndim == 3 and r.shape[2] == 4 and r[..., 3].max() > 0

@pytest.mark.parametrize("r", [8, 20])
def test_rrect(r):
    s = S.rrect(100, 60, r, (1, 0, 0), border=4, border_rgb=(0, 0, 1))
    assert s.shape == (60, 100, 4) and s.dtype == np.float32
    assert s[30, 50, 3] > 0.99 and s[0, 0, 3] == 0 and s[-1, -1, 3] == 0
    assert s[30, 50, 0] > 0.99 and s[30, 2, 2] > 0.9 and s[30, 2, 0] < 0.1

def sprite():
    s = np.zeros((20, 20, 4), np.float32); s[..., :3] = (1, 0, 0); s[..., 3] = 1; return s

def test_put():
    F = frame(); F0 = F.copy(); out = S.put(F, sprite(), 100, 100)
    assert np.array_equal(F, F0) and out is not F
    assert np.allclose(out[100, 100], (1, 0, 0)) and np.allclose(out[80, 80], F0[80, 80]) and np.allclose(out[130, 130], F0[130, 130])
    out2 = S.put(F, sprite(), 100, 100, scale=2.0, angle=30)
    assert out2[100, 100, 0] > 0.9 and np.array_equal(F, F0)
    half = S.put(F, sprite(), 100, 100, opacity=0.5); assert abs(half[100, 100, 0] - 0.6) < 1e-5
    for pos in [(-500, -500), (5000, 40), (0, 0), (W, H)]:
        for kw in ({}, dict(scale=1.5, angle=20)):
            o = S.put(F, sprite(), *pos, **kw); assert o.shape == F.shape and np.isfinite(o).all()
    assert np.array_equal(S.put(F, sprite(), -500, -500), F0) and np.array_equal(S.put(F, sprite(), 500, 900, scale=2, angle=10), F0)

def test_put_behind():
    F = frame(); m = np.zeros((H, W), np.float32); m[90:110, 90:105] = 1
    for kw in ({}, dict(scale=1.2, angle=15)):
        out = S.put_behind(F, sprite(), 100, 100, m, **kw)
        assert np.allclose(out[100, 95], F[100, 95]) and out[100, 107, 0] > 0.9
    assert np.array_equal(S.put_behind(F, sprite(), -500, -500, m), F)

def test_text_sprite():
    s = S.text_sprite("Hi", "serif", 48, rgb=(1, 0, 0), stroke=2, stroke_rgb=(0, 0, 1))
    assert s.dtype == np.float32 and s.shape[2] == 4
    i = np.unravel_index(np.argmax(s[..., 3] * (s[..., 0] > 0.9)), s.shape[:2]); assert s[i][0] > 0.9

def test_rgbf():
    ctx = mkctx(); pal = fx.load_palette()
    assert np.allclose(S.rgbf(ctx, "accent"), np.array(fx.color(pal, "accent")) / 255, atol=1e-6)
    assert np.allclose(S.rgbf(ctx, "#ff8000"), (1, 128 / 255, 0))
    assert S.rgbf(ctx, (0.25, 0.5, 1.0)) == (0.25, 0.5, 1.0)
    assert np.allclose(S.rgbf(ctx, (255, 128, 0)), (1, 128 / 255, 0))

def test_stagger():
    for ov in (0, 0.5, 1):
        assert S.stagger(0, 0, 4, ov) == 0 and S.stagger(1, 3, 4, ov) == 1
    assert S.stagger(0.5, 0, 4, 0) == 1 and S.stagger(0.5, 3, 4, 0) == 0
    assert S.stagger(0.5, 0, 3, 0.5) >= S.stagger(0.5, 1, 3, 0.5) >= S.stagger(0.5, 2, 3, 0.5)
    assert S.stagger(0.3, 0, 3, 1) == S.stagger(0.3, 2, 3, 1)

def test_seeded():
    a, b = S.seeded(3, 4, 5), S.seeded(3, 4, 5)
    assert a.shape == (4, 5) and a.dtype == np.float32 and np.array_equal(a, b) and not np.array_equal(a, S.seeded(4, 4, 5))
    assert isinstance(S.seeded(1), float) and S.seeded(1) == S.seeded(1) and a.min() >= 0 and a.max() < 1

def test_line_height_and_baseline_do_not_depend_on_letters():
    a = S.line("ace", "sans-bold", 40, (1.0, 1.0, 1.0)); b = S.line("gy|", "sans-bold", 40, (1.0, 1.0, 1.0))
    assert a[0].shape[0] == b[0].shape[0] and a[2] == b[2]
    spr, pad, base, w = a
    assert spr.shape[1] == w + 2 * pad and 0 < base < spr.shape[0]
    assert spr[..., 3].max() > 0.5

def test_line_width_grows_with_text_and_matches_text_w():
    w1 = S.line("ab", "sans", 30, (1.0, 1.0, 1.0))[3]; w2 = S.line("abcdef", "sans", 30, (1.0, 1.0, 1.0))[3]
    assert 0 < w1 < w2
    assert abs(S.text_w("abcdef", "sans", 30) - w2) <= 1
    assert S.text_w("abcdef", "sans", 60) > S.text_w("abcdef", "sans", 30)

def test_line_colour_is_honoured():
    spr = S.line("HI", "sans-bold", 40, (0.9, 0.2, 0.1))[0]
    inked = spr[spr[..., 3] > 0.99][:, :3]
    assert len(inked) and np.allclose(inked, (0.9, 0.2, 0.1), atol=1e-6)
    other = S.line("HI", "sans-bold", 40, (0.1, 0.3, 0.8))[0]
    assert np.allclose(other[other[..., 3] > 0.99][:, :3], (0.1, 0.3, 0.8), atol=1e-6)

# ---- step 0 helpers: progress, uncached text, plate source, cover loader, seeds, fonts ----
def _ctx_t(t, dur=2.5, fps=30):
    F = frame(); return Ctx(F, F, person(), t, dur, 0, fps, load_palette(), {})

def test_progress_reaches_one_on_last_rendered_frame():
    fps, dur = 30, 2.5; last = dur - 1 / fps
    assert S.progress(_ctx_t(0.0)) == 0.0
    assert _ctx_t(last).u < 1.0 and S.progress(_ctx_t(last)) == 1.0
    vals = [S.progress(_ctx_t(i / fps)) for i in range(int(round(dur * fps)))]
    assert vals == sorted(vals) and vals[-1] == 1.0 and 0.45 < S.progress(_ctx_t(dur / 2)) < 0.55

@pytest.mark.parametrize("fps,dur", [(25, 2.5), (24, 1.3), (30, 2.5), (60, 0.2), (30, 0.01)])
def test_progress_is_one_on_last_rendered_frame_for_any_fps_and_dur(fps, dur):
    n = max(1, int(round(dur * fps)))
    vals = [S.progress(_ctx_t(i / fps, dur=dur, fps=fps)) for i in range(n)]
    assert vals[-1] == 1.0 and vals == sorted(vals) and all(0.0 <= v <= 1.0 for v in vals)
    assert n == 1 or vals[0] == 0.0

def test_banknote_last_frame_is_the_plain_frame_in_a_real_run(tmp_path):
    import json, shutil
    from PIL import Image
    if not shutil.which("ffmpeg"): pytest.skip("ffmpeg not on PATH")
    clip = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "examples", "assets", "synthetic_mannequin.mp4"))
    fps, dur = 25, 1.01; n = int(round(dur * fps)); t_last = (n - 1) / fps
    def run(name, effects):
        r = {"out": str(tmp_path / (name + ".mp4")), "size": [180, 320], "fps": fps,
             "seg": {"backend": "chroma", "chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"},
             "segments": [{"src": clip, "in": 0.0, "dur": dur, "effects": effects}]}
        p = tmp_path / (name + ".json"); p.write_text(json.dumps(r))
        fx.run_recipe(str(p), stills=[t_last], log=lambda *a: None)
        return np.asarray(Image.open(str(tmp_path / ("%s_still_%06.2f.jpg" % (name, t_last)))), np.float32) / 255
    plain = run("plain", []); note = run("note", [{"name": "banknote"}])
    assert np.abs(note - plain).mean() < 0.03

def test_progress_short_windows():
    assert S.progress(_ctx_t(0.0, dur=1 / 30)) == 1.0 and S.progress(_ctx_t(0.0, dur=0.0)) == 1.0
    assert S.progress(_ctx_t(5.0)) == 1.0 and S.progress(_ctx_t(-1.0)) == 0.0

def test_text_sprite_cache_flag():
    a = S.text_sprite("42", "sans-bold", 40); b = S.text_sprite("42", "sans-bold", 40)
    assert a is b                                         # shared lru cache
    c = S.text_sprite("42", "sans-bold", 40, cache=False)
    assert c is not a and np.array_equal(c, a)
    assert S.text_sprite("42", "sans-bold", 40, cache=False) is not c

def test_line_cache_flag():
    a = S.line("hi", "sans", 30, (1.0, 1.0, 1.0)); assert S.line("hi", "sans", 30, (1.0, 1.0, 1.0)) is a
    b = S.line("hi", "sans", 30, (1.0, 1.0, 1.0), cache=False)
    assert b[0] is not a[0] and np.array_equal(b[0], a[0]) and b[1:] == a[1:]

def test_clean_plate_uses_the_graded_frame_by_default():
    src = frame(); src[person() > 0.5] = (0.9, 0.1, 0.1)
    graded = src * 0.5
    ctx = Ctx(graded, src, person(), 0, 2.0, 0, 30, load_palette(), {})
    p = S.clean_plate(ctx); assert abs(float(p[20, 20, 2]) - 0.3) < 0.02         # background kept the grade (0.6 * 0.5)
    q = S.clean_plate(ctx, key="_p2", source="src"); assert abs(float(q[20, 20, 2]) - 0.6) < 0.02
    with pytest.raises(ValueError): S.clean_plate(ctx, key="_p3", source="nope")

def test_load_cover_crops_and_handles_unicode_paths(tmp_path):
    im = np.zeros((40, 100, 3), np.uint8); im[:, :50] = (255, 0, 0); im[:, 50:] = (0, 0, 255)       # BGR: left blue, right red
    d = tmp_path / "bildä" ; d.mkdir(); p = d / "café.png"
    ok, buf = cv2.imencode(".png", im); assert ok; buf.tofile(str(p))
    o = S.load_cover(str(p), 60, 80)
    assert o.shape == (80, 60, 3) and o.dtype == np.float32 and 0 <= o.min() and o.max() <= 1
    assert o[40, 2, 2] > 0.9 and o[40, 57, 0] > 0.9                    # RGB order: left is blue, right is red
    assert S.load_cover(str(p), 200, 50).shape == (50, 200, 3)

def test_load_cover_errors_name_the_path(tmp_path):
    bad = tmp_path / "nope.png"
    with pytest.raises(ValueError, match="nope.png"): S.load_cover(str(bad), 10, 10)
    junk = tmp_path / "junk.png"; junk.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="junk.png"): S.load_cover(str(junk), 10, 10)
    empty = tmp_path / "empty.png"; empty.write_bytes(b"")
    with pytest.raises(ValueError, match="empty.png"): S.load_cover(str(empty), 10, 10)

@pytest.mark.parametrize("seed", [0, 7, -5, 3.9, -2.5, None, 2 ** 70, "12", "x", float("nan"), float("inf")])
def test_seed_int(seed):
    v = S.seed_int(seed); assert isinstance(v, int) and v >= 0
    np.random.default_rng(v)
    assert S.seed_int(seed) == v

def test_pick_font_accepts_file_paths_and_known_names():
    path = S.pick_font("sans-bold")
    if os.path.isfile(path): assert S.pick_font(path) == path
    real = next((p for p in [S.pick_font(k) for k in KINDS] if os.path.isfile(p)), None)
    if real: assert S.pick_font(real) == real and fx.text.render("Ag", S.pick_font(real), 30)[..., 3].max() > 0
    for n, (fn, _) in fx.text.FONTS.items():
        if n not in ("mono",) and fx.text.find_font(fn): assert S.pick_font(n) == n
    assert S.pick_font("no-such-kind-xyz") == S.pick_font("sans-bold")
    assert S.pick_font("/no/such/file.ttf") == S.pick_font("sans-bold")

# ---- shared drawing helpers: key, mix, blit, text, disc, icon_up, shadowed
def test_key_and_mix():
    assert S.key((0.123456, 0.5, 1.0, 0.3)) == (0.123, 0.5, 1.0)
    assert S.mix((0, 0, 0), (1, 0.5, 1), 0) == (0, 0, 0) and S.mix((0, 0, 0), (1, 0.5, 1), 1) == (1, 0.5, 1)
    assert np.allclose(S.mix((0.2, 0.4, 0.6), (0.6, 0.8, 1.0), 0.5), (0.4, 0.6, 0.8))

def test_blit_alpha_over_in_place_and_opacity():
    L = np.zeros((40, 40, 4), np.float32); s = sprite()
    S.blit(L, s, 10.4, 10.6); assert np.allclose(L[15, 15], (1, 0, 0, 1)) and L[5, 5, 3] == 0 and s[..., 3].min() == 1
    L2 = np.zeros((40, 40, 4), np.float32); S.blit(L2, s, 10, 10, 0.5); assert abs(L2[15, 15, 3] - 0.5) < 1e-6 and s[..., 3].min() == 1
    L3 = np.zeros((40, 40, 4), np.float32); S.blit(L3, s, 10, 10, 0); S.blit(L3, np.zeros((0, 5, 4), np.float32), 3, 3); assert not L3.any()
    S.blit(L3, s, -100, 500); S.blit(L3, s, 35, 35); assert L3[39, 39, 3] == 1               # off-canvas parts are clipped

def test_text_draws_and_returns_the_width():
    L = np.zeros((60, 200, 4), np.float32)
    w = S.text(L, "Hello", 10, 30, 30, (1, 1, 1)); assert abs(w - S.text_w("Hello", "sans", 30)) <= 1 and L[..., 3].max() > 0.5
    assert S.text(L, "", 10, 30, 30, (1, 1, 1)) == 0.0
    for al in ("l", "c", "r"):
        L = np.zeros((60, 200, 4), np.float32); S.text(L, "Hello", 100, 30, 30, (1, 1, 1), align=al)
        xs = np.nonzero(L[..., 3].max(0) > 0.1)[0]
        assert {"l": xs.min() >= 98, "c": xs.min() < 100 < xs.max(), "r": xs.max() <= 102}[al]
    L = np.zeros((60, 200, 4), np.float32); S.text(L, "Hi", 10, 30, 30, (1, 1, 1), op=0.5); assert L[..., 3].max() <= 0.51
    S.text(L, "tiny", 10, 30, 0.2, (1, 1, 1))                                                     # size is floored: no crash
    assert S.text_w("abc", "sans", 0) >= 0

def test_disc_and_icon_up_are_cached_read_only_sprites():
    d = S.disc(30, (1.0, 0.0, 0.0)); assert d is S.disc(30, (1.0, 0.0, 0.0)) and not d.flags.writeable
    assert d.shape == (30, 30, 4) and d[15, 15, 3] > 0.99 and d[0, 0, 3] == 0 and np.allclose(d[15, 15, :3], (1, 0, 0))
    assert S.disc(0, (1, 1, 1)).shape == (1, 1, 4)
    i = S.icon_up(40, (0.0, 0.0, 1.0)); assert i is S.icon_up(40, (0.0, 0.0, 1.0)) and not i.flags.writeable and i.shape == (40, 40, 4)
    a = i[..., 3]; assert a.max() > 0.9 and a[:, :3].max() < 0.05 and a[:3].max() < 0.05 and a[int(0.3 * 40):int(0.8 * 40), 18:22].max() > 0.9     # a shaft in the middle
    assert S.icon_up(0, (0, 0, 0)).shape == (1, 1, 4)

def test_shadowed_adds_a_soft_shadow_below_the_glyph():
    g = np.zeros((20, 20, 4), np.float32); g[5:15, 5:15] = (1, 1, 1, 1)
    o = S.shadowed(g, (0, 0, 0), 6, 2, 2.0, 0.7)
    assert o.shape == (32, 32, 4) and o.dtype == np.float32 and np.allclose(o[11:21, 11:21, 3], 1) and np.allclose(o[11:21, 11:21, :3], 1)
    assert o[..., 3].sum() > g[..., 3].sum(), "shadow adds coverage"
    below, above = o[22:26, 14:18, 3].sum(), o[6:10, 14:18, 3].sum(); assert below > above > 0 or below > above
    assert o[..., :3].min() >= 0 and o[..., :3].max() <= 1 + 1e-6 and o[3, 3, 3] < 0.02
    assert np.array_equal(g[5:15, 5:15], np.ones((10, 10, 4), np.float32)), "input untouched"

def test_single_line_helpers_turn_line_breaks_into_spaces():
    import numpy as np
    a = S.line("a b", "sans", 30, (1.0, 1.0, 1.0)); b = S.line("a\nb", "sans", 30, (1.0, 1.0, 1.0))
    assert np.array_equal(a[0], b[0]) and a[1:] == b[1:]
    c = S.line("a\r\n\tb", "sans", 30, (1.0, 1.0, 1.0), cache=False); assert c[0].shape[0] == a[0].shape[0]
    assert S.text_w("a\nb", "sans", 30) == S.text_w("a b", "sans", 30)
    L = np.zeros((60, 200, 4), np.float32)
    assert S.text(L, "x\ny", 5, 30, 20, (1.0, 1.0, 1.0)) > 0

TEXT_PARAMS = {"text", "word", "title", "footer", "serial", "count_suffix", "placeholder", "handle", "post_label", "time_label",
               "reply_handle", "labels", "headline", "masthead", "ear_left", "ear_right", "dateline", "subhead", "caption", "name",
               "label_text", "count_label", "day_label", "legend", "room_label", "you_label", "sound_label", "items", "total",
               "tiers", "label", "comment", "kicker", "tag_text_value", "plates", "replies", "messages", "blocks"}
EXTRA_PARAMS = {"comment_drop": {"replies": [{"handle": "a\nb", "text": "c\nd", "likes": 3}]},
                "press_front": {"columns": [{"head": "a\nb", "body": "c\nd e"}, {"head": "f\ng", "body": "h"}]},
                "layer_explode": {"plates": [{"label": "x", "text": "y", "pos": [0.1, 0.1]}]}}

COLOUR_NAMED_LIKE_TEXT = {("key_rain", "legend")}      # a palette colour that happens to share a text param's name

def _dirty(v, key):
    """Put a line break inside every string that sits under a text-valued param name."""
    if isinstance(v, str): return (v[:1] + "\n" + v[1:] if len(v) > 1 else v + "\n" + v) if key in TEXT_PARAMS else v
    if isinstance(v, (list, tuple)): return [_dirty(x, key) for x in v]
    if isinstance(v, dict): return {k: _dirty(x, k) for k, x in v.items()}
    return v

def test_every_new_effect_accepts_a_line_break_in_every_text_param():
    from fx.core import list_effects, apply_frame
    new = ["banknote", "blade_slice", "chat_window", "code_body", "colour_collage", "comment_drop", "countdown_behind", "day_dial",
           "digital_zoom", "dot_mosaic", "giant_captions", "glass_card", "grid_collage", "head_stack", "impact_frame", "key_rain",
           "layer_explode", "letter_dive", "live_cursor", "locked_on", "moody_grade", "orbit", "orbit_ring", "paper_cut", "paper_tear",
           "post_wall", "predict_keys", "press_front", "profile_wall", "rabbit_hole", "rack_focus", "receipt_scroll",
           "scribble_outline", "shadow_puppet", "sketch_words", "tier_list", "vertigo", "voice_note"]
    reg = list_effects(); F = frame(); M = person(); pal = load_palette(); bad = []; ran = 0
    for n in new:
        if n not in reg: continue
        p = {k: (v if (n, k) in COLOUR_NAMED_LIKE_TEXT else _dirty(v, k)) for k, v in reg[n]["defaults"].items()}
        for k, v in EXTRA_PARAMS.get(n, {}).items(): p[k] = v
        st = {}; ran += 1
        try:
            for i in range(3): apply_frame(n, F, F, M, i / 30, 2.0, i, 30, pal, p, st)
        except Exception as e: bad.append((n, type(e).__name__, str(e)[:80]))
    assert ran > 20 and not bad, bad

def test_fit_text_size_fits_the_box_and_respects_the_floor():
    from fx import text as T
    s = S.fit_text_size("HELLO WORLD", "sans-bold", 200, 60, 400)
    w, h = T.measure("HELLO WORLD", S.pick_font("sans-bold"), s, 0)
    assert 6 <= s < 400 and w <= 200 and h <= 60
    assert S.fit_text_size("HELLO WORLD", "sans-bold", 200, 60, 400) >= S.fit_text_size("HELLO WORLD", "sans-bold", 100, 60, 400)
    assert S.fit_text_size("a long line of text " * 20, "sans-bold", 20, 10, 50, lo=14) == 14      # nothing fits: the floor wins
    assert S.fit_text_size("x", "sans-bold", 10 ** 5, 10 ** 5, 40) == 40


# ---- review fixes: windows that start between frames, carriage returns in text ----
def _window_frames(start, end, fps):
    """What fx.run_recipe renders for an effect window [start, end): (frame index i given to the effect, local t, dur)."""
    es = int(round(start * fps)); n_all = int(math.ceil(end * fps)) + 1
    return [(i - es, i / fps - start, end - start) for i in range(n_all) if start <= i / fps < end]

def _ctx_at(i, t, dur, fps):
    F = frame(); return Ctx(F, F, person(), t, dur, i, fps, load_palette(), {})

@pytest.mark.parametrize("start,end,fps", [(0.35, 2.0, 30), (0.35, 1.0, 30), (0.1, 1.55, 25), (0.02, 0.5, 60), (1.0 / 3 + 0.01, 2.5, 30)])
def test_progress_is_one_on_the_last_rendered_frame_when_the_window_starts_between_frames(start, end, fps):
    fr = _window_frames(start, end, fps)
    vals = [S.progress(_ctx_at(i, t, dur, fps)) for i, t, dur in fr]
    assert vals[-1] == 1.0, vals[-3:]                    # old formula: 0.98 for start=0.35, end=2.0 at 30 fps (one frame late)
    assert vals[-2] < 1.0 and vals == sorted(vals) and vals[0] < 0.1

def test_progress_whole_frame_windows_keep_the_old_timing():
    """A window that starts on a frame is timed exactly as before, even when dur * fps is a half frame (1.65 s at 30 fps)."""
    for start, end, fps in [(0.0, 2.5, 25), (1.0, 2.65, 30), (0.0, 1.55, 30), (2.0, 4.0, 30), (0.0, 1.65, 30)]:
        fr = _window_frames(start, end, fps); dur = end - start; n = max(1, int(round(dur * fps)))
        for i, t, d in fr:
            v = S.progress(_ctx_at(i, t, d, fps)); last_t = (n - 1) / fps
            want = 1.0 if t / last_t > 1 - 1e-9 else max(0.0, t / last_t)
            assert v == pytest.approx(want, abs=1e-9), (start, end, fps, i)

@pytest.mark.parametrize("name,params", [("banknote", {}), ("press_front", {}), ("sketch_words", {}), ("predict_keys", {}), ("orbit_ring", {}), ("live_cursor", {})])
def test_last_frame_of_a_window_that_starts_between_frames_is_the_plain_frame(name, params):
    fps, start, end = 30, 0.35, 2.0; F = frame(); M = person(); st = {}; out = None
    for i, t, dur in _window_frames(start, end, fps):
        out = fx.apply_frame(name, F, F, M, t, dur, i, fps, load_palette("neutral-mono"), params, st)
    assert np.abs(out - F).max() < 1e-3                  # old timing: the effect was still 2% from done (banknote mean diff 0.18)

def test_banknote_last_frame_is_the_plain_frame_in_a_real_run_with_an_off_grid_start(tmp_path):
    import json, shutil
    from PIL import Image
    if not shutil.which("ffmpeg"): pytest.skip("ffmpeg not on PATH")
    clip = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "examples", "assets", "synthetic_mannequin.mp4"))
    fps, dur = 30, 2.0
    def run(name, effects):
        r = {"out": str(tmp_path / (name + ".mp4")), "size": [180, 320], "fps": fps,
             "seg": {"backend": "chroma", "chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"},
             "segments": [{"src": clip, "in": 0.0, "dur": dur, "effects": effects}]}
        p = tmp_path / (name + ".json"); p.write_text(json.dumps(r)); t_last = (int(round(dur * fps)) - 1) / fps
        fx.run_recipe(str(p), stills=[t_last], log=lambda *a: None)
        return np.asarray(Image.open(str(tmp_path / ("%s_still_%06.2f.jpg" % (name, t_last)))), np.float32) / 255
    plain = run("plain", []); note = run("note", [{"name": "banknote", "start": 0.35, "end": 2.0}])
    assert np.abs(note - plain).mean() < 0.03            # old timing: 0.18

_CR_TEXT = {  # effect -> (time of a 2 s window, text params that take a line or a word)
    "day_dial": (1.0, ["word"]), "orbit_ring": (1.0, ["text"]), "post_wall": (1.0, ["count_label", "day_label", "legend"]),
    "sketch_words": (1.0, ["text", "kicker"]), "impact_frame": (0.4, ["text"]), "banknote": (1.0, ["serial", "count_suffix", "title", "footer"]),
    "press_front": (1.0, ["masthead", "dateline", "headline", "subhead", "caption"]), "live_cursor": (0.9, ["name"]),
    "predict_keys": (1.0, ["text"]), "comment_drop": (1.5, ["word", "placeholder", "handle", "post_label", "time_label", "reply_handle"]),
    "voice_note": (1.0, ["label"]), "letter_dive": (1.0, ["text"]), "layer_explode": (1.0, ["room_label", "you_label", "sound_label"]),
    "code_body": (1.0, ["code"]),
}
_CR_CASES = [(n, k) for n, (_t, ks) in _CR_TEXT.items() for k in ks] + [
    ("press_front", "ear_left"), ("press_front", "ear_right"), ("press_front", "columns"), ("head_stack", "labels"), ("layer_explode", "plates")]

def _cr_value(key, text):
    if key in ("ear_left", "ear_right", "labels"): return [text, text]
    if key == "plates": return [{"text": text, "label": text}]
    if key == "columns": return [{"head": text, "body": text + "\r\n" + text}, {"head": text, "body": text}] if "\r" in text else [{"head": text, "body": text + "\n" + text}, {"head": text, "body": text}]
    if key == "dateline": return [text, text, text]
    return text

@pytest.mark.parametrize("name,key", _CR_CASES)
def test_carriage_returns_in_text_params_draw_like_line_breaks(name, key):
    t = _CR_TEXT.get(name, (1.0, []))[0]; F = frame(); M = person(); pal = load_palette("neutral-mono")
    ref = None
    for text in ("one\ntwo", "one\r\ntwo", "one\rtwo"):                  # old: RuntimeError raqm_layout() failed (not for every parameter)
        out = fx.apply_frame(name, F, F, M, t, 2.0, int(t * 30), 30, pal, {key: _cr_value(key, text)}, {})
        assert np.isfinite(out).all()
        if ref is None: ref = out
        else: assert np.array_equal(out, ref), (name, key, repr(text))

def test_normalize_newlines_and_text_sprite_take_carriage_returns():
    assert S.normalize_newlines("a\r\nb\rc\nd") == "a\nb\nc\nd" and S.normalize_newlines(5) == "5"
    a = S.text_sprite("one\ntwo", "sans-bold", 30, cache=False)
    assert np.array_equal(S.text_sprite("one\r\ntwo", "sans-bold", 30, cache=False), a)
    assert np.array_equal(S.text_sprite("one\rtwo", "sans-bold", 30), a)
    assert S.fit_text_size("one\r\ntwo", "sans-bold", 200, 100, 80) == S.fit_text_size("one\ntwo", "sans-bold", 200, 100, 80)
    assert S.text_w("one\r\ntwo", "sans", 20) == S.text_w("one two", "sans", 20)

def test_text_sprite_cache_false_leaves_the_shared_cache_alone():
    from fx import text as T
    T.render.cache_clear()
    for k in range(5): S.text_sprite("word%d" % k, "sans-bold", 40, cache=False)
    assert T.render.cache_info().currsize == 0 and T.render.cache_info().misses == 0
    for k in range(5): S.text_sprite("word%d" % k, "sans-bold", 40)
    assert T.render.cache_info().currsize == 5
