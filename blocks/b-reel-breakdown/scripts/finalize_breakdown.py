#!/usr/bin/env python3
"""Join the measured shots with the bot's answers into breakdown.json, and write the report.

  python3 finalize_breakdown.py [--shots work/shots.json] [--answers work/shot_answers.json]
          [--layout work/layout_answers.json] [--pattern work/pattern_answers.json] [--words ref/words.json]
          [--out saves/breakdown.json] [--report saves/breakdown_report.md]

Numbers come from shots.json. Labels come from the bot's answer files. The result is checked against
breakdown_schema.py before anything is written, so free text, an unknown label, a confidence above
0.9, a shot with no answer, or a beat that does not follow the shots in order is refused (exit 1).
Each beat is given as a name, its shots and a job. Its start and end are taken from its first and last
shot: the beats must tile the shots, in order, each shot in exactly one beat.

A shot answer may hold `split_at_s` (a time inside the shot, 0.25 s or more from each end) to fix a cut
the measuring missed. The shot becomes two shots and every id after it moves up. The two shots share the
answer; an optional `after_split` object overrides answer fields for the second one. The motion numbers
are copied, and the spoken words are counted again for each half from ref/words.json. In the beat table,
S05 means both halves of S05, S05.1 the first and S05.2 the second. The report is built from the checked
JSON only, in six layers: card, overview, timeline, shots, layers, word budget. It prints one line.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import ANSWER_KEYS, MEASURED_KEYS, num, validate_breakdown  # noqa: E402
from measure_shots import MIN_SHOT_S, speech_in  # noqa: E402
from brb_common import Stop, main, read_json, rel, resolve, timed_words, work_root, write_atomic, write_json  # noqa: E402

PATTERN_ANSWER_KEYS = ("beat_table", "item_pattern", "fullframe_moments", "works_because")
BEAT_ANSWER_KEYS = ("beat", "shots", "job")
SPLIT, AFTER = "split_at_s", "after_split"
TOP_VIDEO = ("duration_s", "width", "height", "fps", "word_count", "wpm", "speech_span_share")
TOLERANCE = 0.15


def allowed_range(target, tol):
    """The fewest and the most words a script may have: within tol of the reference's word count."""
    return math.ceil(target * (1 - tol) - 1e-9), math.floor(target * (1 + tol) + 1e-9)


def orientation(w, h):
    return "portrait" if h > w * 1.1 else ("landscape" if w > h * 1.1 else "square")


def answer_row(sid, ans):
    """The twelve answer fields of one shot, with the optional split keys taken off. Returns (fields, split, after)."""
    if not isinstance(ans, dict):
        raise Stop("answer for shot %s: not an object" % sid, 1)
    core = {k: v for k, v in ans.items() if k not in (SPLIT, AFTER)}
    if set(core) != set(ANSWER_KEYS):
        extra = sorted(map(str, set(core) - set(ANSWER_KEYS)))
        miss = sorted(set(ANSWER_KEYS) - set(core))
        raise Stop("answer for shot %s: %s" % (sid, ("unexpected key (%s)" % extra[0][:20]) if extra else "missing %s" % miss[0]), 1)
    if AFTER in ans and SPLIT not in ans:
        raise Stop("answer for shot %s: after_split needs split_at_s" % sid, 1)
    after = ans.get(AFTER, {})
    if not isinstance(after, dict) or not set(after) <= set(ANSWER_KEYS):
        raise Stop("answer for shot %s: after_split may hold only answer fields" % sid, 1)
    return core, ans.get(SPLIT), after


def drop_missed_cut(flags):
    """A split fixes a missed cut, so the flag goes; an empty list becomes none."""
    if not isinstance(flags, list):
        return flags
    kept = [f for f in flags if f != "missed_cut"]
    return kept or ["none"]


def make_rows(shots, answers, words):
    """One row per shot (a split shot makes two), ids numbered again. Returns (rows, {old id: [new ids]})."""
    rows, idmap = [], {}
    for s in shots:
        core, at, after = answer_row(s["id"], answers[s["id"]])
        base = {k: s.get(k) for k in MEASURED_KEYS}
        base.update(core)
        if at is None:
            parts = [(s["start_s"], s["end_s"], dict(core))]
        else:
            if not num(at, 2) or not s["start_s"] + MIN_SHOT_S <= at <= s["end_s"] - MIN_SHOT_S:
                raise Stop("shot %s: split_at_s must be a time inside the shot, %.2f s or more from each end" % (s["id"], MIN_SHOT_S), 1)
            if words is None:
                raise Stop("shot %s: split_at_s needs the word times (ref/words.json) to count the words again" % s["id"], 1)
            second = dict(core)
            second.update(after)
            parts = [(s["start_s"], at, dict(core, flags=drop_missed_cut(core["flags"]))),
                     (at, s["end_s"], dict(second, flags=drop_missed_cut(second["flags"])))]
        idmap[s["id"]] = []
        for a, b, fields in parts:
            row = dict(base)
            row.update(fields)
            row["id"] = "S%02d" % (len(rows) + 1)
            row["start_s"], row["end_s"], row["len_s"] = round(a, 2), round(b, 2), round(b - a, 2)
            if at is not None:
                row["speech_words"], share = speech_in(words, a, b)
                row["speech_share"] = round(share, 2)
            idmap[s["id"]].append(row["id"])
            rows.append(row)
    return rows, idmap


def expand(tokens, idmap, what):
    """S05 is every shot S05 became; S05.1 and S05.2 are its two halves."""
    if not isinstance(tokens, list):
        raise Stop("%s: shots must be a list" % what, 1)
    out = []
    for t in tokens:
        head, dot, tail = str(t).partition(".")
        new = idmap.get(head)
        if new is None or (dot and tail not in ("1", "2")) or (dot and len(new) != 2):
            raise Stop("%s: unknown shot (%s)" % (what, str(t)[:8]), 1)
        out += [new[int(tail) - 1]] if dot else new
    return out


def build(shots_doc, answers, layout, pattern, words=None):
    shots = shots_doc.get("shots") if isinstance(shots_doc, dict) else None
    if not isinstance(shots, list) or not shots:
        raise Stop("shots.json is not a shot list from measure_shots.py", 1)
    if not isinstance(answers, dict):
        raise Stop("shot_answers.json must be an object with one entry per shot id", 1)
    ids = [s.get("id") for s in shots]
    for i in ids:
        if i not in answers:
            raise Stop("shot_answers.json has no answer for shot %s" % str(i)[:8], 1)
    for k in answers:
        if k not in ids:
            raise Stop("shot_answers.json answers a shot that does not exist (%s)" % str(k)[:8], 1)
    rows, idmap = make_rows(shots, answers, words)
    if not isinstance(pattern, dict) or set(pattern) != set(PATTERN_ANSWER_KEYS):
        raise Stop("pattern_answers.json must hold exactly: %s" % ", ".join(PATTERN_ANSWER_KEYS), 1)
    by_id = {r["id"]: r for r in rows}
    table = []
    if not isinstance(pattern["beat_table"], list):
        raise Stop("pattern_answers.json: beat_table must be a list", 1)
    for n, b in enumerate(pattern["beat_table"], 1):
        what = "beat %s" % (str(b.get("beat"))[:12] if isinstance(b, dict) else n)
        if not isinstance(b, dict) or set(b) != set(BEAT_ANSWER_KEYS):
            extra = sorted(map(str, set(b) - set(BEAT_ANSWER_KEYS))) if isinstance(b, dict) else []
            raise Stop("%s: each beat holds exactly beat, shots and job%s" % (
                what, " (not %s: the times come from the shots)" % extra[0][:20] if extra else ""), 1)
        sh = expand(b["shots"], idmap, what)
        if not sh:
            raise Stop("%s: it names no shot" % what, 1)
        first, last = by_id[sh[0]], by_id[sh[-1]]
        table.append({"beat": b["beat"], "shots": sh, "start_s": first["start_s"], "end_s": last["end_s"], "job": b["job"]})
    dur = shots_doc.get("duration_s")
    video = {k: shots_doc.get(k) for k in TOP_VIDEO}
    video["orientation"] = orientation(shots_doc.get("width") or 0, shots_doc.get("height") or 0)
    video["shot_count"] = len(rows)
    video["cut_count"] = len(rows) - 1
    ok = isinstance(dur, (int, float)) and dur > 0
    video["cuts_per_10s"] = round((len(rows) - 1) / dur * 10.0, 2) if ok else 0
    video["mean_shot_s"] = round(dur / len(rows), 2) if ok else 0
    vp = round(len(rows) / dur * 10.0, 2) if ok else 0
    doc = {"breakdown_version": 1, "video": video, "shots": rows,
           "pattern": {"beat_table": table, "item_pattern": pattern["item_pattern"],
                       "visuals_per_10s": vp,
                       "fullframe_moments": expand(pattern["fullframe_moments"], idmap, "fullframe_moments"),
                       "works_because": pattern["works_because"]}}
    if layout is not None:
        doc["layout"] = layout
    return validate_breakdown(doc)


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def box(b):
    return "x %.2f, y %.2f, w %.2f, h %.2f" % (b["x"], b["y"], b["w"], b["h"])


def counts(values):
    """'a 3, b 1' from a list of labels, most common first (ties in name order)."""
    tally = {}
    for v in values:
        tally[v] = tally.get(v, 0) + 1
    return ", ".join("%s %d" % (k, n) for k, n in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))) or "none"


def caption_words(shot, role="keyword_caption"):
    return sum(t["words"] for t in shot["on_screen_text"] if t["role"] == role)


def budget(doc):
    """The words our script may have in all, and about how many for each beat (the beat's share of the spoken words)."""
    target = doc["video"]["word_count"]
    lo, hi = allowed_range(target, TOLERANCE)
    by_id = {s["id"]: s for s in doc["shots"]}
    per = [(b["beat"], sum(by_id[i]["speech_words"] for i in b["shots"])) for b in doc["pattern"]["beat_table"]]
    total = sum(w for _, w in per) or 1
    out = ["The script may have %d to %d words in all (the reference had %d, give or take %d percent). Write one paragraph per beat, "
           "each with at least one sentence." % (lo, hi, target, round(TOLERANCE * 100)), ""]
    return out + table(("Beat", "Share of the words", "Aim for about"),
                       [(name, "%d%%" % round(100.0 * w / total), max(1, round(target * w / total))) for name, w in per])


def card(doc):
    """Five lines: length, shots, cuts per 10 s, beats, and what the shots were made with (share of the length)."""
    v, shots = doc["video"], doc["shots"]
    secs = {}
    for s in shots:
        secs[s["made_with"]] = secs.get(s["made_with"], 0.0) + s["len_s"]
    total = sum(secs.values()) or 1.0
    mix = ", ".join("%s %d%%" % (k, round(100.0 * n / total)) for k, n in sorted(secs.items(), key=lambda kv: (-kv[1], kv[0])))
    return ["- Length: %.2f s, %d x %d, %s" % (v["duration_s"], v["width"], v["height"], v["orientation"]),
            "- Shots: %d (mean shot %.2f s)" % (v["shot_count"], v["mean_shot_s"]),
            "- Cuts per 10 s: %.2f" % v["cuts_per_10s"],
            "- Beats: %d (%s)" % (len(doc["pattern"]["beat_table"]), ", ".join(b["beat"] for b in doc["pattern"]["beat_table"])),
            "- Made with: %s" % mix]


def overview(doc):
    pat = doc["pattern"]
    out = table(("Beat", "From", "To", "Job", "Shots"),
                [(b["beat"], "%.2f" % b["start_s"], "%.2f" % b["end_s"], b["job"], ", ".join(b["shots"])) for b in pat["beat_table"]])
    out += ["",
            "- Order inside one item: %s" % (", ".join(pat["item_pattern"]) or "none given"),
            "- Visuals per 10 s: %.2f" % pat["visuals_per_10s"],
            "- Full-frame moments: %s" % (", ".join(pat["fullframe_moments"]) or "none"),
            "- Works because: %s" % ", ".join(pat["works_because"])]
    return out


def timeline(doc):
    return table(("Id", "Time", "Type", "Made with", "Media", "Caption words", "Job"),
                 [(s["id"], "%.2f-%.2f" % (s["start_s"], s["end_s"]), s["shot_type"], s["made_with"], s["media_kind"],
                   caption_words(s), s["narrative_job"]) for s in doc["shots"]])


def shot_sections(doc):
    out = []
    for s in doc["shots"]:
        txt = ", ".join("%s %d%s" % (t["role"], t["words"], " (highlight)" if t["highlight"] else "") for t in s["on_screen_text"]) or "none"
        out += ["### %s, %.2f to %.2f s" % (s["id"], s["start_s"], s["end_s"]), "",
                "- Type: %s. Made with: %s (confidence %.1f). Job: %s. Comes in by: %s." % (
                    s["shot_type"], s["made_with"], s["confidence"], s["narrative_job"], s["transition_in"]),
                "- Camera: %s. Framing: %s. Presenter visible: %s. Media: %s." % (
                    s["camera_move"], s["shot_size"], "yes" if s["presenter_visible"] else "no", s["media_kind"]),
                "- On-screen text (word counts): %s. Text moves: %s." % (txt, "yes" if s["text_animates"] else "no"),
                "- Motion: %.3f%s. Spoken words: %d (%.2f of the shot). Flags: %s." % (
                    s["motion_mean"], " (static)" if s["static"] else "", s["speech_words"], s["speech_share"],
                    ", ".join(s["flags"]) or "none"), ""]
    return out[:-1] if out else out


def layers(doc):
    v, shots = doc["video"], doc["shots"]
    roles = {}
    for s in shots:
        for t in s["on_screen_text"]:
            roles[t["role"]] = roles.get(t["role"], 0) + t["words"]
    pieces = [t for s in shots for t in s["on_screen_text"]]
    out = ["### Picture", "",
           "- Shot types: %s" % counts(s["shot_type"] for s in shots),
           "- Camera: %s" % counts(s["camera_move"] for s in shots),
           "- Framing: %s" % counts(s["shot_size"] for s in shots),
           "- Presenter visible in %d of %d shots" % (sum(1 for s in shots if s["presenter_visible"]), len(shots)),
           "- Lighting: not measured"]
    lay = doc.get("layout")
    if lay:
        out += ["- %s: %s" % (k, box(lay[k])) for k in ("presenter_card", "media_card_split", "media_card_full", "label_slot") if k in lay]
        if "caption_center_y" in lay:
            c = lay["caption_center_y"]
            out.append("- Caption centre (share of height): split %.2f, media only %.2f, full frame %.2f" % (c["split"], c["media_only"], c["fullframe"]))
        for k in ("background", "font_style"):
            if k in lay:
                out.append("- %s: %s" % (k.replace("_", " ").capitalize(), lay[k]))
        if lay.get("palette"):
            out.append("- Palette: %s" % ", ".join(lay["palette"]))
    out += ["", "### Packaging", "",
            "- Text pieces: %d in all (%s)" % (len(pieces), counts(t["role"] for t in pieces)),
            "- Text words by role: %s" % (", ".join("%s %d" % (k, n) for k, n in sorted(roles.items())) or "none"),
            "- Shots where the text moves: %d of %d" % (sum(1 for s in shots if s["text_animates"]), len(shots)),
            "- Text pieces with a highlighted word: %d" % sum(1 for t in pieces if t["highlight"]),
            "- Cuts come in by: %s" % counts(s["transition_in"] for s in shots[1:]),
            "", "### Sound", "",
            "- Spoken words: %d, at %.2f words a minute" % (v["word_count"], v["wpm"]),
            "- Speech span share: %.2f" % v["speech_span_share"],
            "- Music: not measured"]
    return out


def report(doc):
    """The layered report: card, overview, timeline, shots, layers, word budget. Numbers and labels only."""
    out = ["# Reel breakdown", "",
           "Numbers and labels only. Built from `breakdown.json`; it holds no word from the reference.",
           "Read it top down: stop at the card for a quick look, go on for more detail.", "",
           "## 1. Card", ""] + card(doc)
    out += ["", "## 2. Overview", ""] + overview(doc)
    out += ["", "## 3. Timeline", ""] + timeline(doc)
    out += ["", "## 4. Shots", ""] + shot_sections(doc)
    out += ["", "## 5. Layers", ""] + layers(doc)
    out += ["", "## 6. Word budget", ""] + budget(doc)
    return "\n".join(out) + "\n"


def run(argv):
    ap = argparse.ArgumentParser(prog="finalize_breakdown.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--shots", default="work/shots.json")
    ap.add_argument("--answers", default="work/shot_answers.json")
    ap.add_argument("--layout", default="work/layout_answers.json")
    ap.add_argument("--pattern", default="work/pattern_answers.json")
    ap.add_argument("--words", default="ref/words.json", help="read only when a shot answer holds split_at_s")
    ap.add_argument("--out", default="saves/breakdown.json")
    ap.add_argument("--report", default="saves/breakdown_report.md")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    paths = [resolve(root, p) for p in (a.shots, a.answers, a.layout, a.pattern, a.words, a.out, a.report)]
    if len(set(paths)) != 7:
        raise Stop("the seven paths must all be different")
    shots_doc = read_json(root, a.shots)
    answers = read_json(root, a.answers)
    layout = read_json(root, a.layout) if os.path.exists(resolve(root, a.layout)) else None
    pattern = read_json(root, a.pattern)
    splits = isinstance(answers, dict) and any(isinstance(v, dict) and SPLIT in v for v in answers.values())
    words = timed_words(root, a.words) if splits and os.path.exists(resolve(root, a.words)) else None
    doc = build(shots_doc, answers, layout, pattern, words)
    write_json(root, a.out, doc)
    write_atomic(root, a.report, report(doc).encode("utf-8"))
    print("BREAKDOWN: %d shots, %d beats, %.1f s -> %s" % (len(doc["shots"]), len(doc["pattern"]["beat_table"]),
                                                          doc["video"]["duration_s"], rel(root, resolve(root, a.out))))
    return 0


if __name__ == "__main__":
    main(run)
