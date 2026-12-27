"""Shared helpers for the r-reel-remake-plan tests: small ffmpeg-made media, hand-made fixtures, a work folder."""
import copy
import hashlib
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


def png(width=1080, height=1920, shade=60):
    """A real grey picture: the left half in `shade`, the right half light."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    row = b"\0" + bytes([shade]) * (width // 2) + bytes([210]) * (width - width // 2)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height, 1)) + chunk(b"IEND", b""))


# Stands in for b-page-capture: it reads each page like a browser would, keeps the HTML in seen/ beside itself, and
# writes a picture. mode.txt beside it says what goes wrong.
FAKE_CAPTURE = '''
import json, os, sys, urllib.request
sys.path.insert(0, %r)
from helpers import png, write
here = os.path.dirname(os.path.abspath(__file__))
a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
mode = open(os.path.join(here, "mode.txt")).read() if os.path.exists(os.path.join(here, "mode.txt")) else "ok"
if mode == "no chrome":
    print("error: Chrome or Chromium was not found", file=sys.stderr)
    sys.exit(3)
pages = json.load(open(a["--pages"]))
write(os.path.join(here, "seen", "calls.json"), json.dumps({"args": sys.argv[1:], "pages": pages}))
for n, page in enumerate(pages, 1):
    if mode == "fails" and n == len(pages):
        print("error: page %%s failed\\x1b[31m" %% page["id"], file=sys.stderr)
        sys.exit(1)
    body = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(page["url"], timeout=20).read()
    write(os.path.join(here, "seen", page["id"] + ".html"), body, "wb")
    size = (540, 960) if mode == "small" else (int(a["--width"]), int(a["--height"]))
    write(os.path.join(a["--outdir"], page["id"] + ".png"), png(*size, shade=60 if mode == "same" else 40 + n), "wb")
''' % HERE


def fake_capture_block(folder, mode="ok"):
    """A blocks folder whose b-page-capture is the stand-in. Returns its scripts folder."""
    scripts = os.path.join(folder, "b-page-capture", "scripts")
    write(os.path.join(scripts, "capture.py"), FAKE_CAPTURE)
    write(os.path.join(scripts, "mode.txt"), mode)
    return scripts


def drawn_pages(folder, plan, script=SCRIPT):
    """page_1.png, page_2.png and pages.json as step 3 saves them: the overview, then every part and visual."""
    from draw_plan import drawn_from
    rows = []
    for n, vis in enumerate(([], plan["visuals"]), 1):
        data = png(shade=40 + n)
        write(os.path.join(folder, "page_%d.png" % n), data, "wb")
        rows.append({"n": n, "file": "page_%d.png" % n, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                     "beats": list(dict.fromkeys(v["mirrors_beat"] for v in vis)), "visuals": [v["id"] for v in vis]})
    doc = {"pages_version": 1, "count": len(rows), "width": 1080, "height": 1920, "drawn_from": drawn_from(plan, script), "pages": rows}
    write(os.path.join(folder, "pages.json"), json.dumps(doc))
    return doc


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
         "media_source": "graphic_card", "effect": None, "label": None, "caption_cues": []}
    v.update(over)
    return v


def valid_plan():
    """A hand-made plan for valid_breakdown() and SCRIPT: six visuals, 30 s."""
    return {
        "plan_version": 1, "mirrors": {"breakdown_shot_count": 6, "breakdown_duration_s": 30.0},
        "duration_s": 30.0, "presenter": "yes",
        "visuals": [
            visual(1, "hook", 0.0, 5.0, shot_type="split_presenter_media", media_source="own_footage",
                   caption_cues=[{"t": 1.0, "words": ["free", "effects"], "pill": "free"}]),
            visual(2, "item_1", 5.0, 10.0, shot_type="split_presenter_media", media_source="screen_capture",
                   label={"ordinal": "One", "name_words": 2},
                   caption_cues=[{"t": 6.0, "words": ["stamp"], "pill": None}]),
            visual(3, "item_1", 10.0, 15.0, effect="e-stamp", media_source="effect_sample"),
            visual(4, "item_2", 15.0, 20.0, shot_type="split_presenter_media", media_source="screen_capture",
                   label={"ordinal": "Two", "name_words": 2},
                   caption_cues=[{"t": 16.0, "words": ["giant", "captions"], "pill": "captions"}]),
            visual(5, "item_2", 20.0, 25.0, effect="e-giant-captions", media_source="effect_sample"),
            visual(6, "close", 25.0, 30.0, shot_type="fullframe_presenter", media_source="own_footage",
                   caption_cues=[{"t": 26.0, "words": ["link", "in", "bio"], "pill": "link"}]),
        ]}


def deep(obj):
    return copy.deepcopy(obj)


class WorkDir(unittest.TestCase):
    """A fresh work folder (real path) and a sibling folder that scripts must never write to."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="remake-")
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
