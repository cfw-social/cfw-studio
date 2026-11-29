"""Shared helpers for the r-reel-remake tests: small ffmpeg-made media, hand-made fixtures, a work folder."""
import copy
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(RECIPE))
BLOCKS = os.path.join(REPO, "blocks")
EFFECTS = os.path.join(REPO, "effects")
SCRIPTS = os.path.join(RECIPE, "scripts")
STEPS = os.path.join(RECIPE, "steps")
sys.path.insert(0, SCRIPTS)

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
NODE = bool(shutil.which("node"))

# A made-up transcript for the reference. No real person said it; the tests only need known words.
REF_TEXT = ("Did you know your garden hose is lying to you? Here is why. "
            "First, the tap pressure is not what the label says. "
            "Second, every kink in the line steals half the flow. "
            "Third, the nozzle you bought wears out in a single season. "
            "So check the washer before you blame the tap. "
            "Follow along for more garden tricks every week.")

# Our own script: four paragraphs, one per beat of the fixture breakdown.
SCRIPT = ("Five free effects make your reel look pro today.\n\n"
          "First the stamp lands on every title you ever make with it.\n\n"
          "Second the giant captions fill the screen and keep viewers watching to the end.\n\n"
          "Get them all with the link in bio.")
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


def make_png(path, width=640, height=2500, rgb=(236, 236, 236)):
    """A plain PNG made with the standard library: a stand-in for a page capture."""
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def make_avatar_video(path, seconds=20, size="270x480", silent=False):
    """A stand-in for HeyGen's output: a moving test pattern with a tone (or silence)."""
    src = "anullsrc=r=48000:cl=stereo" if silent else "sine=f=220:r=48000"
    ff("-f", "lavfi", "-i", "testsrc2=s=%s:d=%s:r=30" % (size, seconds), "-f", "lavfi", "-i", src,
       "-t", str(seconds), "-af", "volume=-24dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
       "-movflags", "+faststart", path)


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


def visual(i, beat, start, end, **over):
    v = {"id": "V%02d" % i, "start_s": start, "end_s": end, "mirrors_beat": beat, "shot_type": "media_only",
         "media_source": "screen_capture", "effect": None, "label": None, "caption_cues": []}
    v.update(over)
    return v


def valid_plan():
    """A hand-made plan for valid_breakdown() and SCRIPT that this recipe can build: six visuals, 30 s, four pages."""
    return {
        "plan_version": 1, "mirrors": {"breakdown_shot_count": 6, "breakdown_duration_s": 30.0},
        "duration_s": 30.0, "presenter": "yes",
        "pages": [{"id": "V01", "url": "https://example.com/one"}, {"id": "V02", "url": "https://example.com/two"},
                  {"id": "V04", "url": "https://example.com/four"}, {"id": "V05", "url": "https://example.com/five"}],
        "visuals": [
            visual(1, "hook", 0.0, 5.0, shot_type="split_presenter_media", effect="e-page-scroll",
                   caption_cues=[{"t": 1.0, "words": ["free", "effects"], "pill": "free"}]),
            visual(2, "item_1", 5.0, 10.0, label={"ordinal": "One", "name_words": 2},
                   caption_cues=[{"t": 6.0, "words": ["stamp"], "pill": None}]),
            visual(3, "item_1", 10.0, 15.0, shot_type="fullframe_presenter", media_source="own_footage"),
            visual(4, "item_2", 15.0, 20.0, shot_type="split_presenter_media",
                   caption_cues=[{"t": 16.0, "words": ["giant", "captions"], "pill": "captions"}]),
            visual(5, "item_2", 20.0, 25.0, label={"ordinal": "Two", "name_words": 2}),
            visual(6, "close", 25.0, 30.0, shot_type="fullframe_presenter", media_source="own_footage",
                   caption_cues=[{"t": 26.0, "words": ["link", "in", "bio"], "pill": "link"}]),
        ]}


def deep(obj):
    return copy.deepcopy(obj)


class WorkDir(unittest.TestCase):
    """A fresh work folder (real path) and a sibling folder that scripts must never write to."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="rremake-")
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

    def need_node(self):
        if not NODE:
            self.skipTest("node is not installed")

    def put_json(self, rel_path, obj):
        write(self.p(rel_path), json.dumps(obj))
