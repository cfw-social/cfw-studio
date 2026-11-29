#!/usr/bin/env python3
"""Write the list of looks the bot must answer: one row per shot, with its frames, questions and labels.

  python3 make_looks.py [--shots work/shots.json] [--out work/looks.json]

Reads work/shots.json (from measure_shots.py). Writes work/looks.json, a plain list for the bot to
work through: for each shot the three frame paths, the questions, and the allowed labels for every
answer. The bot opens the frames with its own eyes and writes work/shot_answers.json. This script
looks at no picture and makes no judgement.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from breakdown_schema import (ANSWER_KEYS, FLAGS, JOBS, LABELS, MAX_SHOTS, TEXT_ROLES,  # noqa: E402
                              WORKS_BECAUSE)
from brb_common import Stop, main, read_json, rel, resolve, work_root, write_json  # noqa: E402

HOW_TO_ANSWER = (
    "Answer from the frames you opened. If you cannot tell, use unknown or n/a and confidence 0.3. "
    "Never type a word you read on a frame; only count the words. Confidence is from 0.0 to 0.9, "
    "one decimal: one look at three frames is never certain, so 1.0 is refused."
)

# Short rules for the labels that are easy to mix up. They go into looks.json and the step files say the same.
RULES = (
    "media_kind: browser_page when browser chrome (an address bar or tabs) is visible; app_screen for an app window "
    "with no browser chrome; document for a text page, a slide or a PDF.",
    "Text roles: title is the big headline; label is the small numbered line; keyword_caption is the one to three "
    "word spoken-word caption; media_text is text that is part of the media itself.",
    "made_with: screen_recording is a moving recording of a screen; screen_capture is a still screenshot or a "
    "captured page.",
    "shot_type: title_card_over_media is a big title sitting over a picture or clip.",
    "camera_move and flags: zoom_in_media and punch_in may both be set on one shot.",
    "A missed cut: when the first and last frame show different pictures, put missed_cut in flags, and fix the "
    "shot list by adding split_at_s (a time in seconds inside the shot, two decimals) to that shot's answer.",
    "Layout boxes: measure each box as a share of the frame. A box that runs off the frame is clipped at 1.0 and "
    "its h or w is made smaller to match.",
)

QUESTIONS = {
    "shot_type": "What is on screen: presenter with media, presenter full frame, media only, an illustration only, a text card, a title card over media, or other?",
    "made_with": "How was the picture made?",
    "confidence": "How sure are you of this shot's answers, 0.0 to 0.9?",
    "camera_move": "Does the picture move between the first and last frame (a punch-in, a pull-out, a pan, hand shake) or sit still?",
    "shot_size": "How close is the main subject?",
    "presenter_visible": "Is a person speaking to the camera visible? true or false.",
    "media_kind": "What kind of media sits in the media area?",
    "on_screen_text": "List each piece of text as {role, words, highlight}: role from the list, words = how many words (a number, 0 to 12), highlight = true when one word has a pill or colour. Count only. Never write the words.",
    "text_animates": "Does the text change or move between the first and last frame? true or false.",
    "narrative_job": "What job does this shot do in the story?",
    "transition_in": "How does the picture arrive from the shot before it?",
    "flags": "Zero to four flags that apply, or [\"none\"]. If the first and last frame show different pictures, use missed_cut.",
}

ALLOWED = {
    "shot_type": LABELS["shot_type"], "made_with": LABELS["made_with"], "camera_move": LABELS["camera_move"],
    "shot_size": LABELS["shot_size"], "media_kind": LABELS["media_kind"], "narrative_job": JOBS,
    "transition_in": LABELS["transition_in"], "flags": FLAGS,
    "confidence": "a number 0.0 to 0.9, one decimal",
    "presenter_visible": "true or false", "text_animates": "true or false",
    "on_screen_text": "a list of at most 4 of {role: one of %s, words: 0 to 12, highlight: true or false}" % ", ".join(TEXT_ROLES),
}


def run(argv):
    ap = argparse.ArgumentParser(prog="make_looks.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--shots", default="work/shots.json")
    ap.add_argument("--out", default="work/looks.json")
    ap.add_argument("--workdir")
    a = ap.parse_args(argv)
    root = work_root(a.workdir)
    doc = read_json(root, a.shots)
    shots = doc.get("shots") if isinstance(doc, dict) else None
    if not isinstance(shots, list) or not 1 <= len(shots) <= MAX_SHOTS or doc.get("shots_version") != 1:
        raise Stop("shots.json is not a shot list from measure_shots.py", 1)
    rows = []
    for s in shots:
        try:
            frames = [str(s["frames"][k]) for k in ("first", "mid", "last")]
            row = {"id": str(s["id"]), "start_s": s["start_s"], "end_s": s["end_s"], "len_s": s["len_s"],
                   "static": s["static"], "speech_words": s["speech_words"], "frames": frames}
        except (KeyError, TypeError):
            raise Stop("shots.json has a shot with no frames", 1)
        for f in frames:
            resolve(root, f, must_exist=True, kind="file")      # every frame must be there and inside the folder
        rows.append(row)
    looks = {"looks_version": 1, "how_to_answer": HOW_TO_ANSWER,
             "answer_files": {"shots": "work/shot_answers.json (one object per shot id, with exactly the answer fields)",
                              "layout": "work/layout_answers.json (optional)",
                              "pattern": "work/pattern_answers.json (beat_table, item_pattern, fullframe_moments, works_because)"},
             "answer_fields": list(ANSWER_KEYS), "optional_answer_fields": {
                 "split_at_s": "a time in seconds inside the shot, at least 0.25 s from each end; the shot becomes two",
                 "after_split": "answer fields that differ for the second half (only with split_at_s)"},
             "rules": list(RULES), "questions": QUESTIONS, "allowed": ALLOWED,
             "pattern_allowed": {"beat": "hook, item_1 to item_9, close", "job": list(JOBS),
                                 "works_because": list(WORKS_BECAUSE)},
             "shots": rows}
    write_json(root, a.out, looks)
    print("LOOKS: %d shots, %d frames to open -> %s" % (len(rows), 3 * len(rows), rel(root, resolve(root, a.out))))
    return 0


if __name__ == "__main__":
    main(run)
