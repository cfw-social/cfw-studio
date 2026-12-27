"""The shape of remake_plan.json: our own plan, in numbers and fixed labels. Standard library only.

The plan holds one row per visual of OUR version. Every key is on a fixed list, every label is on a
fixed list, and the only words in it are caption words, which must come from our own script (the
caller checks that, with caption_words()). There is no free-text field: a `notes` key is refused.

plan_problems() returns every problem it finds, so a bot can fix them in one round. validate_plan()
raises one Stop that names the first.
"""
import os
import re

from breakdown_schema import BEAT, SHOT_TYPES, MAX_SHOTS, num, whole
from rp_common import Stop, normalize

MEDIA_SOURCES = ("own_footage", "screen_capture", "graphic_card", "effect_sample", "illustration", "stock_licensed", "none")
ORDINALS = ("One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")
PRESENTER = ("yes", "no")
PRESENTER_SHOTS = ("split_presenter_media", "fullframe_presenter")
VISUAL_KEYS = ("id", "start_s", "end_s", "mirrors_beat", "shot_type", "media_source", "effect", "label", "caption_cues")
ID = re.compile(r"V[0-9]{2,3}")
PAGE_ID = re.compile(r"(V[0-9]{2,3}|[a-z0-9][a-z0-9-]{0,40})")
PATH_PART = r"(/[A-Za-z0-9._~!$&'()*+,;=:@%/?#-]*)?"
# a public https page, or (for a page on this computer, captured only when the bot passes --allow-host 127.0.0.1
# to capture_pages.py) an http page on the loopback address with an explicit port
PAGE_URL = re.compile(r"(https://[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?|http://127\.0\.0\.1:[0-9]{2,5})" + PATH_PART)
MAX_PAGES = 12
MAX_URL = 300
EFFECT = re.compile(r"e-[a-z0-9][a-z0-9-]{0,40}")
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’-]{0,23}")
SLACK_S = 0.02
DURATION_TOLERANCE = 0.15
BEAT_TOLERANCE = 0.25
EDGE_BEAT_TOLERANCE = 0.40          # hook and close may drift a little more


def structure_problems(obj, effects_dir=None):
    """Problems with keys, labels and numbers alone (no breakdown needed)."""
    bad = []
    if not isinstance(obj, dict):
        return ["remake_plan.json: not an object"]
    extra = set(obj) - {"plan_version", "mirrors", "duration_s", "presenter", "visuals", "pages"}
    if extra:
        bad.append("remake_plan.json: unexpected key (%s)" % str(sorted(map(str, extra))[0])[:20])
    for k in ("plan_version", "mirrors", "duration_s", "presenter", "visuals"):
        if k not in obj:
            return bad + ["remake_plan.json: missing %s" % k]
    if type(obj["plan_version"]) is not int or obj["plan_version"] != 1:
        bad.append("remake_plan.json: plan_version must be the whole number 1")
    m = obj["mirrors"]
    if not isinstance(m, dict) or set(m) != {"breakdown_shot_count", "breakdown_duration_s"} \
            or not whole(m.get("breakdown_shot_count")) or not num(m.get("breakdown_duration_s"), 2):
        bad.append("remake_plan.json: bad mirrors")
    if not num(obj["duration_s"], 2) or obj["duration_s"] <= 0:
        bad.append("remake_plan.json: bad duration_s")
    if obj["presenter"] not in PRESENTER or type(obj["presenter"]) is not str:
        bad.append("remake_plan.json: bad presenter")
    vis = obj["visuals"]
    if not isinstance(vis, list) or not 1 <= len(vis) <= MAX_SHOTS:
        return bad + ["remake_plan.json: visuals must be a list of 1 to %d" % MAX_SHOTS]
    if "pages" in obj:
        bad += page_problems(obj["pages"], vis)
    seen = set()
    for n, v in enumerate(vis, 1):
        w = "visual %d" % n
        if not isinstance(v, dict):
            bad.append("%s: not an object" % w)
            continue
        extra = set(v) - set(VISUAL_KEYS)
        if extra:
            bad.append("%s: unexpected key (%s)" % (w, str(sorted(map(str, extra))[0])[:20]))
        missing = [k for k in VISUAL_KEYS if k not in v]
        if missing:
            bad.append("%s: missing %s" % (w, missing[0]))
            continue
        number = int(v["id"][1:]) if type(v["id"]) is str and ID.fullmatch(v["id"]) else None
        if number is None or number in seen:                 # V01 and V001 are one name on the pages
            bad.append("%s: bad id" % w)
        seen.add(number)
        if not (num(v["start_s"], 2) and num(v["end_s"], 2) and v["start_s"] < v["end_s"]):
            bad.append("%s: bad start_s or end_s" % w)
        if not (type(v["mirrors_beat"]) is str and BEAT.fullmatch(v["mirrors_beat"])):
            bad.append("%s: bad mirrors_beat" % w)
        if v["shot_type"] not in SHOT_TYPES or type(v["shot_type"]) is not str:
            bad.append("%s: bad shot_type" % w)
        if v["media_source"] not in MEDIA_SOURCES or type(v["media_source"]) is not str:
            bad.append("%s: bad media_source" % w)
        eff = v["effect"]
        if eff is not None:
            if not (type(eff) is str and EFFECT.fullmatch(eff)):
                bad.append("%s: bad effect" % w)
            elif effects_dir is not None:
                path = os.path.join(effects_dir, eff)
                if os.path.islink(path) or not os.path.isdir(path):
                    bad.append("%s: effect %s does not exist under effects/" % (w, eff))
        lab = v["label"]
        if lab is not None and not (isinstance(lab, dict) and set(lab) == {"ordinal", "name_words"}
                                    and lab["ordinal"] in ORDINALS and type(lab["ordinal"]) is str
                                    and whole(lab["name_words"], 1, 4)):
            bad.append("%s: bad label" % w)
        cues = v["caption_cues"]
        if not isinstance(cues, list) or len(cues) > 4:
            bad.append("%s: bad caption_cues" % w)
            continue
        for c in cues:
            ok = isinstance(c, dict) and set(c) == {"t", "words", "pill"} and num(c["t"], 2) \
                and isinstance(c["words"], list) and 1 <= len(c["words"]) <= 3 \
                and all(type(x) is str and WORD.fullmatch(x) for x in c["words"]) \
                and (c["pill"] is None or c["pill"] in c["words"])
            if not ok:
                bad.append("%s: bad caption cue" % w)
            elif num(v["start_s"], 2) and num(v["end_s"], 2) and not v["start_s"] <= c["t"] < v["end_s"]:
                bad.append("%s: a caption cue is outside the visual" % w)
        if obj["presenter"] != "yes" and v["shot_type"] in PRESENTER_SHOTS:
            bad.append("%s: presenter is no, so show a card, a drawing or a screen here, not the presenter" % w)
        elif obj["presenter"] != "yes" and v["media_source"] == "own_footage":
            bad.append("%s: presenter is no, so own_footage cannot be used: choose another media_source" % w)
    return bad


def shoot_list(visuals):
    """What a person films or finds, each with its visuals. A split shot is in two rows, the presenter and the media
    beside them, unless the bot makes that media or there is none."""
    def media(source):
        return [v for v in visuals if v["media_source"] == source]
    return (("Presenter on camera", [v for v in visuals if v["shot_type"] in PRESENTER_SHOTS]),
            ("Other clips you film", [v for v in media("own_footage") if v["shot_type"] != "fullframe_presenter"]),
            ("Screen recordings or page pictures", media("screen_capture")),
            ("Stock clips with a licence", media("stock_licensed")))


def build_list(visuals):
    """What the bot makes, each with its visuals. With no media and no presenter, the picture itself is still to be made."""
    def made(v):
        if v["media_source"] == "none" and v["shot_type"] not in PRESENTER_SHOTS:
            return "illustration" if v["shot_type"] == "illustration_only" else "graphic_card"
        return v["media_source"]
    return tuple((name, [v for v in visuals if made(v) == source])
                 for name, source in (("Cards", "graphic_card"), ("Drawings", "illustration"), ("Effect clips", "effect_sample")))


def page_problems(pages, visuals):
    """The optional pages list: public https pages (or pages on this computer, http://127.0.0.1:PORT) to capture as pictures. At most 12, each {id, url}.
    An id that looks like a visual id (V01) must name a visual of this plan. No other key, no text."""
    if not isinstance(pages, list) or len(pages) > MAX_PAGES:
        return ["remake_plan.json: pages must be a list of at most %d" % MAX_PAGES]
    bad, seen = [], set()
    vids = {v.get("id") for v in visuals if isinstance(v, dict)}
    for n, pg in enumerate(pages, 1):
        w = "page %d" % n
        if not isinstance(pg, dict) or set(pg) != {"id", "url"}:
            bad.append("%s: each page is exactly {id, url}" % w)
            continue
        i, u = pg["id"], pg["url"]
        if not (type(i) is str and PAGE_ID.fullmatch(i)) or i in seen:
            bad.append("%s: bad or repeated id" % w)
        elif ID.fullmatch(i) and i not in vids:
            bad.append("%s: id %s names no visual of this plan" % (w, i))
        seen.add(i)
        if not (type(u) is str and len(u) <= MAX_URL and PAGE_URL.fullmatch(u)):
            bad.append("%s: the url must be a plain https address (no login part, no spaces), or http://127.0.0.1:PORT for a page on this computer" % w)
    return bad


def coverage_problems(obj):
    """Visuals run from 0 to duration_s with no gap and no overlap (0.02 s slack)."""
    vis, bad = obj["visuals"], []
    if vis[0]["start_s"] > SLACK_S:
        bad.append("the visuals must start at 0")
    for a, b in zip(vis, vis[1:]):
        if abs(b["start_s"] - a["end_s"]) > SLACK_S:
            bad.append("visual %s and %s %s" % (a["id"], b["id"], "overlap" if b["start_s"] < a["end_s"] else "leave a gap"))
    if abs(vis[-1]["end_s"] - obj["duration_s"]) > SLACK_S:
        bad.append("the last visual must end at duration_s")
    return bad


def breakdown_problems(obj, bd):
    """Checks against the reference breakdown: mirrors, duration, beats and their lengths."""
    bad = []
    v, table = bd["video"], bd["pattern"]["beat_table"]
    ref_dur = v["duration_s"]
    if obj["mirrors"]["breakdown_shot_count"] != v["shot_count"] or abs(obj["mirrors"]["breakdown_duration_s"] - ref_dur) > 0.01:
        bad.append("mirrors do not match breakdown.json")
    if abs(obj["duration_s"] - ref_dur) > DURATION_TOLERANCE * ref_dur:
        bad.append("duration_s is %.1f; the reference is %.1f, so stay within 15 percent" % (obj["duration_s"], ref_dur))
    ref_labels = [b["beat"] for b in table]
    ours = []
    for x in obj["visuals"]:
        if not ours or ours[-1] != x["mirrors_beat"]:
            ours.append(x["mirrors_beat"])
    if set(ours) != set(ref_labels):
        bad.append("the beats do not match: the plan has %s; the reference has %s" % (", ".join(sorted(set(ours))), ", ".join(ref_labels)))
        return bad
    if len(ours) != len(set(ours)) or ours != ref_labels:
        bad.append("the visuals must follow the reference's beat order (%s), each beat in one run" % ", ".join(ref_labels))
        return bad
    for b in table:
        mine = [x for x in obj["visuals"] if x["mirrors_beat"] == b["beat"]]
        length = mine[-1]["end_s"] - mine[0]["start_s"]
        ref_len = b["end_s"] - b["start_s"]
        tol = EDGE_BEAT_TOLERANCE if b["beat"] in ("hook", "close") else BEAT_TOLERANCE
        if abs(length - ref_len) > tol * ref_len:
            bad.append("beat %s is %.1f s; the reference beat is %.1f s, so stay within %d percent"
                       % (b["beat"], length, ref_len, round(tol * 100)))
        if b["beat"].startswith("item_") and len(b["shots"]) >= 3 and len(mine) < 2:
            bad.append("beat %s has one visual; the reference item had %d shots, so use at least 2" % (b["beat"], len(b["shots"])))
    return bad


def caption_words(obj):
    return [w for v in obj["visuals"] for c in v["caption_cues"] for w in c["words"]]


def script_word_problems(obj, script_text):
    """Every caption word must be a word of our own script (case and punctuation ignored)."""
    have = set(normalize(script_text)) | set(normalize(script_text, joined=True))
    bad = []
    for v in obj["visuals"]:
        for c in v["caption_cues"]:
            for w in c["words"]:
                toks = normalize(w, joined=True)
                if not toks or any(t not in have for t in toks):
                    bad.append("visual %s: a caption word is not in the script" % v["id"])
    return sorted(set(bad))


def plan_problems(obj, breakdown=None, effects_dir=None, script_text=None):
    bad = structure_problems(obj, effects_dir)
    if bad and not isinstance(obj, dict):
        return bad
    if isinstance(obj, dict) and isinstance(obj.get("visuals"), list) and obj["visuals"] \
            and all(isinstance(v, dict) and num(v.get("start_s"), 2) and num(v.get("end_s"), 2) for v in obj["visuals"]) \
            and num(obj.get("duration_s"), 2):
        bad += coverage_problems(obj)
        if breakdown is not None and not bad:
            bad += breakdown_problems(obj, breakdown)
        if script_text is not None and not any("caption" in b for b in bad):
            bad += script_word_problems(obj, script_text)
    return bad


def validate_plan(obj, breakdown=None, effects_dir=None, script_text=None):
    """Raise Stop (exit 1) unless the plan is clean. Returns obj."""
    bad = plan_problems(obj, breakdown, effects_dir, script_text)
    if bad:
        raise Stop(bad[0] + (" (and %d more)" % (len(bad) - 1) if len(bad) > 1 else ""), 1)
    return obj
