"""Brand palettes map onto fx roles. Effects draw from those roles."""
import os, re
import numpy as np
import cv2
import pytest
import fx
from fx.compose import f32

BRAND_HEXES = ("0F172A", "F97316", "F1F5F9")
BRAND = {"bg": "#102030", "fg": "#F4F1EA", "accent": "#E24A3B"}
NEW_EFFECTS = (
    "effects/fx/effects/checklist.py",
    "effects/fx/effects/command_window.py",
    "effects/fx/effects/editor_timeline.py",
    "effects/fx/effects/glass_widgets.py",
    "effects/fx/effects/match_cut.py",
    "effects/fx/effects/toggles.py",
    "effects/fx/effects/progress_list.py",
    "effects/fx/effects/clone_wall.py",
    "effects/fx/effects/app_card.py",
    "effects/fx/effects/comment_sheet.py",
    "effects/fx/effects/studio_split.py",
    "effects/fx/effects/follow_button.py",
    "effects/fx/effects/backdrop_words.py",
)
PACK_MODULES = tuple("effects/fx/effects/%s.py" % n for n in (
    "clone_row", "day_dial", "orbit_ring", "post_wall", "sketch_words", "impact_frame", "banknote", "press_front", "live_cursor",
    "predict_keys", "comment_drop", "voice_note", "head_stack", "code_body", "rack_focus", "blade_slice", "letter_dive",
    "layer_explode", "paper_tear", "blow_away", "_scene"))
# clone_row, rack_focus and blow_away draw no palette colour (copies, blur, the subject's own pixels), so they are left out of the colour check
PACK_COLOUR_EFFECTS = {  # name -> (params, time in seconds of a 2 s window)
    "day_dial": ({}, 1.0), "orbit_ring": ({"color": "accent"}, 1.0), "post_wall": ({}, 1.0), "sketch_words": ({}, 1.0), "impact_frame": ({}, 0.4),
    "banknote": ({}, 1.0), "press_front": ({}, 1.0), "live_cursor": ({}, 0.9), "predict_keys": ({}, 1.0),
    "comment_drop": ({}, 1.5), "voice_note": ({}, 1.0), "head_stack": ({}, 1.0), "code_body": ({}, 1.0),
    "blade_slice": ({}, 0.5), "letter_dive": ({}, 1.0), "layer_explode": ({}, 1.0), "paper_tear": ({"sheet": "paper"}, 1.0),
}
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def synth(W=270, H=480):
    yy, xx = np.mgrid[0:H, 0:W]
    frame = np.dstack([(xx / W * 255), (yy / H * 255), np.full_like(xx, 120)]).astype(np.uint8)
    mask = np.zeros((H, W), np.float32)
    cv2.ellipse(mask, (W // 2, H // 2), (60, 130), 0, 0, 360, 1.0, -1)
    return f32(frame), cv2.GaussianBlur(mask, (0, 0), 2)


def frame(name, palette, params=None, t=0.5):
    F, M = synth()
    params = {} if params is None else params
    if name == "redact":
        params = {"rects": [[0, 0, 0.5, 0.2]]}
    return fx.apply_frame(name, F, F, M, t=t, dur=2.0, i=1, fps=30, palette=fx.load_palette(palette), params=params, state={})


def test_navy_amber_stays_the_default():
    assert fx.DEFAULT_PRESET == "navy-amber"
    assert fx.color(fx.load_palette(), "accent") == (253, 161, 7)
    assert fx.color(fx.load_palette("navy-amber"), "text") == (253, 253, 252)
    assert fx.color(fx.load_palette("neutral-mono"), "text") == (255, 255, 255)
    assert fx.color(fx.load_palette({"roles": {"accent": "#112233"}}), "accent") == (17, 34, 51)


def test_explicit_roles_win_over_a_brand_key():
    pal = fx.load_palette({"roles": {"accent": "#112233"}, "accent": "#ABCDEF", "bg": "#010203"})
    assert fx.color(pal, "accent") == (17, 34, 51)
    assert fx.color(pal, "bg") == (1, 2, 3)


def test_bg_fg_accent_maps_onto_roles_and_fills_the_rest_from_navy_amber():
    pal = fx.load_palette(BRAND)
    assert fx.color(pal, "bg") == (16, 32, 48)
    assert fx.color(pal, "panel") == (16, 32, 48)
    assert fx.color(pal, "text") == (244, 241, 234)
    assert fx.color(pal, "paper") == (244, 241, 234)
    assert fx.color(pal, "accent") == (226, 74, 59)
    assert fx.color(pal, "punch") == fx.color(pal, "accent")
    assert fx.color(pal, "glow") == fx.color(pal, "accent")
    assert fx.color(pal, "highlight") == fx.color(pal, "accent")
    assert fx.color(pal, "hot") == (244, 76, 45)  # navy-amber, not the brand accent


def test_primary_is_not_text():
    pal = fx.load_palette({"primary": "#F97316"})
    assert fx.color(pal, "accent") == (249, 115, 22)
    assert fx.color(pal, "punch") == (249, 115, 22)
    assert fx.color(pal, "text") == (253, 253, 252)
    assert fx.color(pal, "bg") == (12, 24, 66)
    social = fx.load_palette({"primary": "#111111", "secondary": "#F4F4F4", "accent": "#3B82F6"})
    assert fx.color(social, "text") == (253, 253, 252)
    assert fx.color(social, "accent") == (59, 130, 246)
    assert fx.color(social, "secondary") == (244, 244, 244)


def test_captions_v2_primary_stays_text():
    pal = fx.load_palette({"primary": "#FDFDFC", "punch": "#010203", "outline": "#040506"})
    assert fx.color(pal, "text") == (253, 253, 252)
    assert fx.color(pal, "punch") == (1, 2, 3)
    assert fx.color(pal, "outline") == (4, 5, 6)
    assert fx.color(pal, "accent") == (253, 161, 7)


def test_light_background_keeps_readable_text():
    pal = fx.load_palette({"bg": "#F4F4F4", "accent": "#3B82F6"})
    assert fx.color(pal, "bg") == (244, 244, 244)
    assert fx.color(pal, "text") == (12, 24, 66)


def test_both_presets_define_the_same_roles():
    import json
    navy = json.load(open(os.path.join(ROOT, "effects", "presets", "navy-amber.json")))
    mono = json.load(open(os.path.join(ROOT, "effects", "presets", "neutral-mono.json")))
    assert set(navy["roles"]) == set(mono["roles"]) == set(fx.DEFAULT_PALETTE["roles"])
    for name in ("navy-amber", "neutral-mono"):
        pal = fx.load_palette(name)
        for role in navy["roles"]:
            fx.color(pal, role)


@pytest.mark.parametrize("palette", [None, "neutral-mono", BRAND])
@pytest.mark.parametrize("name", sorted(fx.list_effects()))
def test_each_effect_renders_on_navy_neutral_and_a_brand_palette(name, palette):
    out = frame(name, palette)
    F, _ = synth()
    assert out.shape == F.shape and np.isfinite(out).all()


@pytest.mark.parametrize("name", ["checklist", "toggles", "match_cut", "editor_timeline", "glass_widgets", "command_window", "backdrop_words", "limelight",
                                  "progress_list", "clone_wall", "app_card", "comment_sheet", "studio_split", "follow_button"])
def test_brand_palette_changes_the_drawn_colours(name):
    params = {"word": "LIT", "beam": False, "sparkles": 0} if name == "limelight" else {}
    if name == "backdrop_words":
        params = {"glow": "glow"}
    if name == "glass_widgets":
        params = {"ui_scale": 1.5}
    if name == "clone_wall":
        params = {"word": "24", "cols": 3, "rows": 3}
    a = frame(name, None, params)
    b = frame(name, BRAND, params)
    assert np.abs(a - b).mean() > 1e-4


def test_effects_do_not_hardcode_a_brand_hex():
    roots = [os.path.join(ROOT, "effects", "fx", "effects")]
    effects = os.path.join(ROOT, "effects")
    roots += [os.path.join(effects, name) for name in os.listdir(effects) if name.startswith("e-")]
    bad = []
    for root in roots:
        for dirpath, _dirs, files in os.walk(root):
            for fn in files:
                if not fn.endswith((".py", ".md", ".yaml", ".json")):
                    continue
                path = os.path.join(dirpath, fn)
                text = open(path, encoding="utf-8").read().upper()
                for hx in BRAND_HEXES:
                    if hx in text:
                        bad.append("%s has #%s" % (os.path.relpath(path, ROOT), hx))
    assert bad == []


def test_new_effects_have_no_hex_literals():
    for rel in NEW_EFFECTS:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert re.search(r"#[0-9A-Fa-f]{3,8}\b", text) is None, rel


def test_pack_effects_have_no_hex_literals():
    for rel in PACK_MODULES:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert re.search(r"#[0-9A-Fa-f]{3,8}\b", text) is None, rel


@pytest.mark.parametrize("name", sorted(PACK_COLOUR_EFFECTS))
def test_brand_palette_changes_the_drawn_colours_in_the_pack(name):
    params, t = PACK_COLOUR_EFFECTS[name]
    a = frame(name, None, params, t=t)
    b = frame(name, BRAND, params, t=t)
    assert np.abs(a - b).mean() > 1e-3, name


def test_impact_frame_defaults_follow_the_palette():
    a = frame("impact_frame", None, {}, t=0.4)
    b = frame("impact_frame", BRAND, {}, t=0.4)                                   # light colour = the brand's paper
    assert np.abs(a - b).mean() > 1e-3
    c = frame("impact_frame", {"bg": "#F4F4F4", "fg": "#1B2A41"}, {}, t=0.4)      # dark colour = the brand's ink
    assert np.abs(a - c).mean() > 1e-3
    assert fx.list_effects()["impact_frame"]["defaults"]["white"] == "paper"
    assert fx.list_effects()["impact_frame"]["defaults"]["black"] == "ink"


def test_comment_drop_post_label_is_readable_on_a_light_brand():
    light = {"bg": "#F4F4F4", "accent": "#3B82F6"}
    F, M = synth()
    pal = fx.load_palette(light)
    with_label = fx.apply_frame("comment_drop", F, F, M, t=0.7, dur=2.0, i=1, fps=30, palette=pal, params={"post_label": "Post"}, state={})
    no_label = fx.apply_frame("comment_drop", F, F, M, t=0.7, dur=2.0, i=1, fps=30, palette=pal, params={"post_label": " "}, state={})
    assert np.abs(with_label - no_label).max() > 0.3       # the label differs strongly from the button colour


LIGHT_BRAND = {"bg": "#F4F4F4", "accent": "#3B82F6"}      # light bg, navy text, off-white paper


def _lum(a):
    return a @ np.array([0.299, 0.587, 0.114], np.float32)


def test_banknote_ink_is_readable_on_a_light_brand():
    out = frame("banknote", LIGHT_BRAND, {}, t=1.0)
    assert _lum(out).min() < 0.4        # engraving and numbers are dark on the paper (the old bg-coloured ink gave 0.84: a blank note)


def test_code_body_head_is_readable_on_a_light_brand():
    L = _lum(frame("code_body", LIGHT_BRAND, {}, t=1.0))
    head, room = L[150:200, 105:165], L[20:80, 10:60]            # head cells of the 270 x 480 test matte / the dimmed room
    assert head.max() > room.mean() + 0.3                         # bright head on a dark room (old navy head: 0.09 on 0.10)


def test_voice_note_play_button_is_readable_on_a_light_brand():
    L = _lum(frame("voice_note", LIGHT_BRAND, {}, t=1.0))
    pos = fx.list_effects()["voice_note"]["defaults"]["pos"]; x0, y0 = pos[0] * 270, pos[1] * 480
    disc, bubble = L[int(y0 + 15), int(x0 + 8)], L[int(y0 + 2), int(x0 + 15)]      # left part of the play disc / the bubble just above it
    assert abs(disc - bubble) > 0.5                                  # old bg-coloured disc: 0.96 on 0.99


def test_post_wall_counters_and_tiles_are_readable_on_a_light_brand():
    L = _lum(frame("post_wall", LIGHT_BRAND, {}, t=1.0))
    band, tiles = L[5:32, 150:265], L[42:125, 5:265]                 # the counters row / the tile grid of the 270 x 480 test frame
    assert band.max() - np.median(band) > 0.5                        # old navy counters on the dimmed room: 0.06
    assert tiles.max() - np.median(tiles) > 0.5                      # old navy tiles: 0.40


OLD_DEFAULTS = {"banknote": {"ink": "bg"}, "code_body": {"tint": ["text", "hot"]}, "post_wall": {"color": "text", "tile_a": "text"}}


@pytest.mark.parametrize("palette", [None, "neutral-mono"])
@pytest.mark.parametrize("name", sorted(OLD_DEFAULTS))
def test_readable_defaults_keep_the_look_on_the_two_presets(name, palette):
    """bg == outline and text == paper in both presets, so the role swaps for light brands change nothing there."""
    assert np.array_equal(frame(name, palette, {}, t=1.0), frame(name, palette, OLD_DEFAULTS[name], t=1.0))


def _paint(out, rgb, lo=0.6, hi=0.3):
    """Mask of pixels close to a pure colour (channels at 1 are > lo, channels at 0 are < hi)."""
    m = np.ones(out.shape[:2], bool)
    for c, v in enumerate(rgb):
        m &= (out[..., c] > lo) if v else (out[..., c] < hi)
    return m


def test_post_wall_grey_tiles_follow_the_muted_role():
    green = _paint(frame("post_wall", {"roles": {"muted": "#00FF00"}}, {}, t=1.5), (0, 1, 0))
    assert green.sum() > 20                                          # a literal grey would give none
    assert _paint(frame("post_wall", None, {}, t=1.5), (0, 1, 0)).sum() == 0


def _cursor_paint(palette):
    """Magenta masks around a selection handle and around the arrow of live_cursor with an explicit box (frame 270 x 480, box 54,144 to 189,288)."""
    out = frame("live_cursor", palette, {"target": [0.2, 0.3, 0.5, 0.3]}, t=1.5)
    mg = _paint(out, (1, 0, 1), lo=0.9, hi=0.1)
    return int(mg[138:151, 48:61].sum()), int(mg[292:318, 192:219].sum())           # the top-left handle / the arrow body below-right of the tip


def test_live_cursor_handles_follow_the_paper_role():
    handle, _ = _cursor_paint({"roles": {"paper": "#FF00FF"}})
    assert handle >= 4                                               # a literal white handle gives none
    assert _cursor_paint(None)[0] == 0


def test_live_cursor_arrow_fill_follows_the_paper_role():
    _, arrow = _cursor_paint({"roles": {"paper": "#FF00FF"}})
    assert arrow >= 15                                               # a literal white arrow gives none
    assert _cursor_paint(None)[1] == 0


def test_pack_role_names_exist():
    roles = set(fx.DEFAULT_PALETTE["roles"])
    used = set()
    for rel in PACK_MODULES:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        used |= set(re.findall(r'(?:rgbf|colorf|color)\((?:ctx|pal|ctx\.palette)[\w.]*, *"([a-z0-9]+)"', text))
    assert used and used <= roles, used - roles


def test_spotlight_is_a_deprecated_alias_of_limelight():
    assert "limelight" in fx.list_effects()
    assert "spotlight" not in fx.list_effects()
    assert fx.list_aliases() == {"spotlight": "limelight"}
    assert fx.canonical_name("spotlight") == "limelight"
    F, M = synth()
    pal = fx.load_palette()
    params = {"sparkles": 0, "beam": False}
    a = fx.apply_frame("limelight", F, F, M, t=0.5, dur=2.0, i=1, fps=30, palette=pal, params=params, state={})
    b = fx.apply_frame("spotlight", F, F, M, t=0.5, dur=2.0, i=1, fps=30, palette=pal, params=params, state={})
    assert np.array_equal(a, b)


def test_match_cut_label_says_magazine():
    yaml = open(os.path.join(ROOT, "effects", "e-match-cut", "effect.yaml"), encoding="utf-8").read()
    skill = open(os.path.join(ROOT, "effects", "e-match-cut", "SKILL.md"), encoding="utf-8").read().lower()
    assert 'label: "Magazine (match cut)"' in yaml
    assert "locked" not in yaml.lower()
    assert "magazine" in skill


def _defaults():
    return {"name": "navy-amber", "swatches": dict(fx.palette.DEFAULT_PALETTE["swatches"]), "roles": dict(fx.palette.DEFAULT_PALETTE["roles"])}


def _with(overrides, swatches=None, name="navy-amber"):
    exp = _defaults()
    exp["name"] = name
    exp["roles"].update(overrides)
    exp["swatches"].update(swatches or {})
    return exp


def test_a_swatch_named_like_a_role_fills_that_role():
    pal = fx.load_palette({"name": "study", "swatches": {"ink": "#14201A", "cream": "#F3ECDD", "muted": "#AA0000", "line": "#00AA00"},
                           "roles": {"outline": "ink", "text": "cream"}})
    assert [fx.role_hex(pal, k) for k in ("ink", "outline", "muted", "line")] == ["#14201A", "#14201A", "#AA0000", "#00AA00"]
    assert fx.role_hex(pal, "text") == "#F3ECDD"
    assert fx.role_hex(pal, "ok") == "#1F9D6A"  # a role the palette does not touch keeps the default


def test_explicit_role_wins_over_a_same_named_swatch():
    pal = fx.load_palette({"swatches": {"ink": "#14201A", "navy": "#0000FF"}, "roles": {"ink": "navy"}})
    assert fx.role_hex(pal, "ink") == "#0000FF"


def test_brand_key_wins_over_a_same_named_swatch():
    pal = fx.load_palette({"swatches": {"bg": "#111111"}, "bg": "#222222"})
    assert fx.role_hex(pal, "bg") == "#222222" and fx.role_hex(pal, "panel") == "#222222"
    pal = fx.load_palette({"swatches": {"accent": "#111111"}, "accent": "#222222"})
    assert fx.role_hex(pal, "accent") == "#222222" and fx.role_hex(pal, "highlight") == "#222222"


def test_top_level_role_key_wins_over_a_same_named_swatch():
    pal = fx.load_palette({"swatches": {"muted": "#111111"}, "muted": "#222222"})
    assert fx.role_hex(pal, "muted") == "#222222" and fx.role_hex(pal, "track4") == "#222222"


def test_role_chain_follows_a_swatch():
    pal = fx.load_palette({"swatches": {"bg": "#111111"}})
    assert fx.role_hex(pal, "bg") == "#111111" and fx.role_hex(pal, "panel") == "#111111"
    assert fx.role_hex(pal, "text") == "#FDFDFC"


def test_a_non_hex_swatch_does_not_break_loading_or_other_roles():
    pal = fx.load_palette({"swatches": {"ink": "not a colour", "mist": "#123456"}})
    assert pal["swatches"]["ink"] == "not a colour"
    assert fx.role_hex(pal, "ink") == "#0C1842" and fx.role_hex(pal, "muted") == "#123456"


def _preset(name):
    import json
    with open(os.path.join(fx.palette.PRESETS, name + ".json")) as fh:
        d = json.load(fh)
    return _with(d["roles"], d["swatches"], d["name"])


def test_palettes_without_a_name_clash_load_exactly_as_before():
    assert fx.load_palette() == _preset("navy-amber") == _defaults()
    assert fx.load_palette("navy-amber") == _defaults()
    assert fx.load_palette("neutral-mono") == _preset("neutral-mono")
    assert fx.load_palette(BRAND) == _with({"bg": "#102030", "panel": "#102030", "outline": "#102030", "text": "#F4F1EA", "paper": "#F4F1EA",
                                            "accent": "#E24A3B", "punch": "#E24A3B", "glow": "#E24A3B", "highlight": "#E24A3B"})
    social = {"primary": "#111111", "secondary": "#F4F4F4", "accent": "#3B82F6"}
    assert fx.load_palette(social) == _with({"accent": "#3B82F6", "punch": "#3B82F6", "glow": "#3B82F6", "highlight": "#3B82F6",
                                             "secondary": "#F4F4F4", "note": "#F4F4F4"})
    caps = {"primary": "#FFFFFF", "punch": "#FFD400", "outline": "#000000"}
    assert fx.load_palette(caps) == _with({"text": "#FFFFFF", "punch": "#FFD400", "outline": "#000000"})
