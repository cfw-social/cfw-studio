"""The shape of breakdown.json: numbers and fixed labels only. Standard library only.

breakdown.json is the only thing kept from the reference reel. This check is what keeps it free of
words: every key is on a fixed list, every label is on a fixed list and matched in full, every number
has an exact type and is rounded, and the on-screen text is only counted, never stored. That removes
most of the room to hide anything, not all of it: a person who sets out to encode a short message in
the gaps between numbers could still do so. This check is not proof that nothing was taken.

The recipes r-reel-remake-plan and r-reel-remake each keep a copy of this file next to their own
scripts (it imports its own common file, one line apart) so a recipe never imports from a block. A
test checks the copy has not drifted from the block's.

A single-shot verdict is capped at 0.9 confidence. 1.0 is refused: one look at three frames is never
certain.
"""
import math
import re

from rr_common import Stop

SHOT_TYPES = ("split_presenter_media", "fullframe_presenter", "media_only", "illustration_only", "text_card",
              "title_card_over_media", "other")
MADE_WITH = ("filmed", "screen_capture", "screen_recording", "motion_graphics", "illustration", "ai_generated", "mixed", "unknown")
CAMERA_MOVES = ("static", "punch_in", "punch_out", "handheld", "pan", "n/a")
SHOT_SIZES = ("closeup", "medium_closeup", "medium", "wide", "n/a")
MEDIA_KINDS = ("none", "browser_page", "app_screen", "photo", "chart", "illustration", "product", "document", "other")
TEXT_ROLES = ("title", "keyword_caption", "label", "media_text")
JOBS = ("grab_attention", "add_information", "show_evidence", "conclude", "call_to_action")
TRANSITIONS = ("hard_cut", "punch_in", "fade", "dissolve", "unknown")
FLAGS = ("missed_cut", "media_swaps", "selection_handles", "presenter_cutout", "zoom_in_media", "highlight_wipe", "none")
BACKGROUNDS = ("paper", "solid", "gradient", "photo", "studio", "unknown")
FONT_STYLES = ("heavy_sans", "serif", "script", "mono", "mixed", "unknown")
WORKS_BECAUSE = ("numbered_items", "proof_screens", "stressed_word_pill", "presenter_card", "punch_in_for_emphasis",
                 "word_by_word_captions", "fast_cuts", "comment_cta", "pattern_interrupt", "before_after",
                 "countdown", "list_promise", "other")
ORIENTATIONS = ("portrait", "landscape", "square")

# The fields the bot answers for each shot, in order.
ANSWER_KEYS = ("shot_type", "made_with", "confidence", "camera_move", "shot_size", "presenter_visible",
               "media_kind", "on_screen_text", "text_animates", "narrative_job", "transition_in", "flags")
# The fields measured from the video (copied from shots.json, never typed by the bot).
MEASURED_KEYS = ("id", "start_s", "end_s", "len_s", "motion_mean", "static", "speech_words", "speech_share")
SHOT_KEYS = set(ANSWER_KEYS) | set(MEASURED_KEYS)
LABELS = {"shot_type": SHOT_TYPES, "made_with": MADE_WITH, "camera_move": CAMERA_MOVES, "shot_size": SHOT_SIZES,
          "media_kind": MEDIA_KINDS, "narrative_job": JOBS, "transition_in": TRANSITIONS, "flags": FLAGS,
          "text_role": TEXT_ROLES, "background": BACKGROUNDS, "font_style": FONT_STYLES,
          "works_because": WORKS_BECAUSE}

ID = re.compile(r"S[0-9]{2,3}")
BEAT = re.compile(r"(hook|item_[1-9]|close)")
HEX6 = re.compile(r"#[0-9A-Fa-f]{6}")
BOXES = ("presenter_card", "media_card_split", "media_card_full", "label_slot")
MAX_SHOTS = 400


def _bad(what, name):
    raise Stop("breakdown.json: %s: bad %s" % (what, name), 1)


def num(v, nd, lo=0.0, hi=1_000_000.0):
    """True when v is a real number (not a bool), rounded to at most nd decimals and in range."""
    return (type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi and round(v, nd) == v)


def whole(v, lo=0, hi=100000):
    return type(v) is int and lo <= v <= hi


def label(v, allowed):
    return type(v) is str and v in allowed


def check_keys(obj, keys, what, optional=()):
    if not isinstance(obj, dict):
        raise Stop("breakdown.json: %s: not an object" % what, 1)
    extra = set(obj) - set(keys) - set(optional)
    if extra:
        raise Stop("breakdown.json: %s: unexpected key (%s)" % (what, str(sorted(map(str, extra))[0])[:20]), 1)
    missing = set(keys) - set(obj)
    if missing:
        raise Stop("breakdown.json: %s: missing %s" % (what, sorted(missing)[0]), 1)


def check_box(box, what):
    check_keys(box, ("x", "y", "w", "h"), what)
    for k in ("x", "y", "w", "h"):
        if not num(box[k], 2, 0.0, 1.0):
            _bad(what, k)
    if box["w"] <= 0 or box["h"] <= 0 or box["x"] + box["w"] > 1.0 + 1e-6 or box["y"] + box["h"] > 1.0 + 1e-6:
        _bad(what, "box")


def check_shot_row(s, n):
    what = "shot %d" % n
    check_keys(s, SHOT_KEYS, what)
    if not (type(s["id"]) is str and ID.fullmatch(s["id"])):
        _bad(what, "id")
    for k in ("start_s", "end_s", "len_s", "speech_share"):
        if not num(s[k], 2):
            _bad(what, k)
    if not s["start_s"] < s["end_s"]:
        _bad(what, "start_s")
    if abs(s["len_s"] - (s["end_s"] - s["start_s"])) > 0.011:
        _bad(what, "len_s")
    if not num(s["motion_mean"], 3):
        _bad(what, "motion_mean")
    if not whole(s["speech_words"]):
        _bad(what, "speech_words")
    for k in ("static", "presenter_visible", "text_animates"):
        if type(s[k]) is not bool:
            _bad(what, k)
    if not num(s["confidence"], 1, 0.0, 0.9):
        _bad(what, "confidence")           # 1.0 is refused on purpose: the cap is 0.9
    for k, allowed in (("shot_type", SHOT_TYPES), ("made_with", MADE_WITH), ("camera_move", CAMERA_MOVES),
                       ("shot_size", SHOT_SIZES), ("media_kind", MEDIA_KINDS), ("narrative_job", JOBS),
                       ("transition_in", TRANSITIONS)):
        if not label(s[k], allowed):
            _bad(what, k)
    text = s["on_screen_text"]
    if not isinstance(text, list) or len(text) > 4:
        _bad(what, "on_screen_text")
    for t in text:
        check_keys(t, ("role", "words", "highlight"), what + " on_screen_text")
        if not label(t["role"], TEXT_ROLES) or not whole(t["words"], 0, 12) or type(t["highlight"]) is not bool:
            _bad(what, "on_screen_text")
    flags = s["flags"]
    if not isinstance(flags, list) or len(flags) > 4 or len(set(map(str, flags))) != len(flags) \
            or not all(label(f, FLAGS) for f in flags) or ("none" in flags and len(flags) > 1):
        _bad(what, "flags")


def check_layout(lay):
    check_keys(lay, (), "layout", optional=BOXES + ("caption_center_y", "background", "font_style", "palette"))
    for k in BOXES:
        if k in lay:
            check_box(lay[k], "layout " + k)
    if "caption_center_y" in lay:
        c = lay["caption_center_y"]
        check_keys(c, ("split", "media_only", "fullframe"), "layout caption_center_y")
        for k in c:
            if not num(c[k], 2, 0.0, 1.0):
                _bad("layout caption_center_y", k)
    if "background" in lay and not label(lay["background"], BACKGROUNDS):
        _bad("layout", "background")
    if "font_style" in lay and not label(lay["font_style"], FONT_STYLES):
        _bad("layout", "font_style")
    if "palette" in lay:
        p = lay["palette"]
        if not isinstance(p, list) or len(p) > 6 or not all(type(c) is str and HEX6.fullmatch(c) for c in p):
            _bad("layout", "palette")


def check_pattern(pat, shots, duration):
    """The beats must tile the shots: in order, each shot in exactly one beat, the first beat starting at the
    first shot and the last ending at the last shot. Each beat's times are those of its first and last shot."""
    check_keys(pat, ("beat_table", "item_pattern", "visuals_per_10s", "fullframe_moments", "works_because"), "pattern")
    ids = [s["id"] for s in shots]
    by_id = {s["id"]: s for s in shots}
    table = pat["beat_table"]
    if not isinstance(table, list) or not 1 <= len(table) <= 12:
        _bad("pattern", "beat_table")
    seen, pos = set(), 0
    for n, b in enumerate(table, 1):
        what = "beat %d" % n
        check_keys(b, ("beat", "shots", "start_s", "end_s", "job"), what)
        if not (type(b["beat"]) is str and BEAT.fullmatch(b["beat"])) or b["beat"] in seen:
            _bad(what, "beat")
        what = "beat %s" % b["beat"]
        seen.add(b["beat"])
        if not num(b["start_s"], 2) or not num(b["end_s"], 2) or not b["start_s"] < b["end_s"] \
                or b["end_s"] > duration + 0.05:
            _bad(what, "start_s")
        if not label(b["job"], JOBS):
            _bad(what, "job")
        sh = b["shots"]
        if not isinstance(sh, list) or not sh or not all(type(i) is str and i in by_id for i in sh):
            _bad(what, "shots")          # a beat may only name shots that exist
        if sh != ids[pos:pos + len(sh)]:
            raise Stop("breakdown.json: %s: its shots must be the next shots in order, each shot in one beat%s"
                       % (what, " (expected %s first)" % ids[pos] if pos < len(ids) else ""), 1)
        if abs(b["start_s"] - by_id[sh[0]]["start_s"]) > 0.011 or abs(b["end_s"] - by_id[sh[-1]]["end_s"]) > 0.011:
            _bad(what, "start_s or end_s (they must be the times of its first and last shot)")
        pos += len(sh)
    if pos != len(ids):
        raise Stop("breakdown.json: the beats stop before the last shot (%s)" % ids[pos], 1)
    ip = pat["item_pattern"]
    if not isinstance(ip, list) or len(ip) > 5 or not all(label(x, SHOT_TYPES) for x in ip):
        _bad("pattern", "item_pattern")
    if not num(pat["visuals_per_10s"], 2):
        _bad("pattern", "visuals_per_10s")
    ff = pat["fullframe_moments"]
    if not isinstance(ff, list) or len(ff) > 6 or not all(type(i) is str and i in ids for i in ff):
        _bad("pattern", "fullframe_moments")
    wb = pat["works_because"]
    if not isinstance(wb, list) or not 1 <= len(wb) <= 5 or len(set(map(str, wb))) != len(wb) \
            or not all(label(x, WORKS_BECAUSE) for x in wb):
        _bad("pattern", "works_because")


def validate_breakdown(obj):
    """Raise Stop unless obj is a clean breakdown. Returns obj."""
    check_keys(obj, ("breakdown_version", "video", "shots", "pattern"), "top level", optional=("layout",))
    if type(obj["breakdown_version"]) is not int or obj["breakdown_version"] != 1:
        _bad("top level", "breakdown_version")
    v = obj["video"]
    check_keys(v, ("duration_s", "width", "height", "fps", "orientation", "shot_count", "cut_count", "cuts_per_10s",
                   "mean_shot_s", "word_count", "wpm", "speech_span_share"), "video")
    for k in ("duration_s", "fps", "cuts_per_10s", "mean_shot_s", "wpm", "speech_span_share"):
        if not num(v[k], 2):
            _bad("video", k)
    for k in ("width", "height", "shot_count", "cut_count", "word_count"):
        if not whole(v[k]):
            _bad("video", k)
    if not label(v["orientation"], ORIENTATIONS) or v["duration_s"] <= 0:
        _bad("video", "orientation")
    shots = obj["shots"]
    if not isinstance(shots, list) or not 1 <= len(shots) <= MAX_SHOTS:
        _bad("top level", "shots")
    if v["shot_count"] != len(shots) or v["cut_count"] != len(shots) - 1:
        _bad("video", "shot_count")
    ids, prev_end = [], 0.0
    for n, s in enumerate(shots, 1):
        check_shot_row(s, n)
        if s["id"] in ids or abs(s["start_s"] - prev_end) > 0.02:
            _bad("shot %d" % n, "id or start_s")        # ids are unique and the shots have no gap
        ids.append(s["id"])
        prev_end = s["end_s"]
    if abs(prev_end - v["duration_s"]) > 0.06:
        _bad("shots", "end_s")
    if "layout" in obj:
        check_layout(obj["layout"])
    check_pattern(obj["pattern"], shots, v["duration_s"])
    return obj
