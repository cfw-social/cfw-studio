"""Shared helpers for the b-reel-breakdown tests: small ffmpeg-made media, hand-made fixtures, a work folder."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(BLOCK))
BLOCKS = os.path.join(REPO, "blocks")
SCRIPTS = os.path.join(BLOCK, "scripts")
sys.path.insert(0, SCRIPTS)

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

# A made-up transcript for the reference. No real person said it; the tests only need known words.
REF_TEXT = ("Did you know your garden hose is lying to you? Here is why. "
            "First, the tap pressure is not what the label says. "
            "Second, every kink in the line steals half the flow. "
            "Third, the nozzle you bought wears out in a single season. "
            "So check the washer before you blame the tap. "
            "Follow along for more garden tricks every week.")

SCRIPT_WORDS = 43


def timed(text, start=0.3, gap=0.33, dur=0.25, pause=0.5):
    """Word entries in b-audio's format, one every `gap` seconds, with a longer pause after a sentence."""
    out, t = [], start
    for w in text.split():
        out.append({"text": w, "start": round(t, 3), "end": round(t + dur, 3)})
        t += gap + (pause if w.rstrip("'\")").endswith((".", "?", "!")) else 0)
    return out


def ff(*args):
    os.makedirs(os.path.dirname(args[-1]), exist_ok=True)
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + p.stderr[-300:])


def make_cut_video(path, shots=(5, 5, 5, 5), size="90x160", audio=True, tone_db=-20):
    """Solid colour shots joined with hard cuts, with an optional sine tone. Cuts fall at the running sums."""
    colours = ["red", "blue", "green", "yellow", "purple", "orange"]
    cmd, labels = [], ""
    for i, d in enumerate(shots):
        cmd += ["-f", "lavfi", "-i", "color=c=%s:s=%s:d=%s:r=30" % (colours[i % len(colours)], size, d)]
        labels += "[%d]" % i
    cmd += ["-f", "lavfi", "-i", "sine=f=300:d=%s:r=48000" % sum(shots)]
    cmd += ["-filter_complex", "%sconcat=n=%d:v=1:a=0[v]" % (labels, len(shots)), "-map", "[v]"]
    if audio:
        cmd += ["-map", "%d:a" % len(shots), "-af", "volume=%ddB" % tone_db, "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", path]
    ff(*cmd)


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def script_cmd(name, *args):
    return [sys.executable, "-I", os.path.join(SCRIPTS, name), *args]


# ---- hand-made fixtures (no media needed) ----------------------------------------------------------------

def shot_row(i, shot_type="media_only", job="add_information", **over):
    row = {"id": "S%02d" % i, "start_s": (i - 1) * 5.0, "end_s": i * 5.0, "len_s": 5.0, "shot_type": shot_type,
           "made_with": "motion_graphics", "confidence": 0.7, "camera_move": "static", "shot_size": "n/a",
           "presenter_visible": shot_type in ("split_presenter_media", "fullframe_presenter"),
           "media_kind": "none" if shot_type == "fullframe_presenter" else "app_screen",
           "on_screen_text": [{"role": "keyword_caption", "words": 2, "highlight": True}], "text_animates": True,
           "narrative_job": job, "transition_in": "hard_cut", "motion_mean": 1.2, "static": True,
           "speech_words": 8, "speech_share": 0.8, "flags": ["none"]}
    row.update(over)
    return row


def valid_breakdown():
    """A hand-made breakdown: 30 s, six shots, four beats (hook, two items, close)."""
    types = ["split_presenter_media", "split_presenter_media", "media_only", "split_presenter_media", "media_only",
             "fullframe_presenter"]
    jobs = ["grab_attention", "add_information", "show_evidence", "add_information", "show_evidence", "call_to_action"]
    return {
        "breakdown_version": 1,
        "video": {"duration_s": 30.0, "width": 1080, "height": 1920, "fps": 30.0, "orientation": "portrait",
                  "shot_count": 6, "cut_count": 5, "cuts_per_10s": 1.67, "mean_shot_s": 5.0, "word_count": SCRIPT_WORDS,
                  "wpm": 90.0, "speech_span_share": 0.93},
        "shots": [shot_row(i + 1, types[i], jobs[i]) for i in range(6)],
        "layout": {"presenter_card": {"x": 0.1, "y": 0.6, "w": 0.8, "h": 0.3},
                   "media_card_split": {"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.4},
                   "caption_center_y": {"split": 0.55, "media_only": 0.8, "fullframe": 0.7},
                   "background": "paper", "font_style": "heavy_sans", "palette": ["#F5F0E6", "#2B6BFF"]},
        "pattern": {
            "beat_table": [
                {"beat": "hook", "shots": ["S01"], "start_s": 0.0, "end_s": 5.0, "job": "grab_attention"},
                {"beat": "item_1", "shots": ["S02", "S03"], "start_s": 5.0, "end_s": 15.0, "job": "add_information"},
                {"beat": "item_2", "shots": ["S04", "S05"], "start_s": 15.0, "end_s": 25.0, "job": "add_information"},
                {"beat": "close", "shots": ["S06"], "start_s": 25.0, "end_s": 30.0, "job": "call_to_action"}],
            "item_pattern": ["split_presenter_media", "media_only"], "visuals_per_10s": 2.0,
            "fullframe_moments": ["S06"], "works_because": ["numbered_items", "proof_screens"]},
    }


def deep(obj):
    return copy.deepcopy(obj)


class WorkDir(unittest.TestCase):
    """A fresh work folder (real path) and a sibling folder that scripts must never write to."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="breakdown-")
        self.addCleanup(self._tmp.cleanup)
        base = os.path.realpath(self._tmp.name)
        self.work = os.path.join(base, "work")
        self.outside = os.path.join(base, "outside")
        os.makedirs(self.work)
        os.makedirs(self.outside)

    def p(self, *parts):
        return os.path.join(self.work, *parts)

    def run_script(self, name, *args, cwd=None):
        r = subprocess.run(script_cmd(name, *args), cwd=cwd or self.work, capture_output=True, text=True, timeout=600)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r

    def need_ffmpeg(self):
        if not FFMPEG:
            self.skipTest("ffmpeg and ffprobe are not installed")

    def put_json(self, rel_path, obj):
        write(self.p(rel_path), json.dumps(obj))
