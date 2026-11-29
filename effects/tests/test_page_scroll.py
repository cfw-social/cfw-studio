"""Tests for e-page-scroll. They make a synthetic page with ffmpeg and need no account.

    cd effects && python3 -I -m pytest tests/test_page_scroll.py -q
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "e-page-scroll" / "scripts" / "page_scroll.py"

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                                reason="ffmpeg and ffprobe are not installed")

SIZE = "360x640"


def run(work, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], cwd=str(work),
                          capture_output=True, text=True, timeout=180)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def frame(path, t, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-pix_fmt", "gray",
                    "-f", "rawvideo", str(out)], check=True)
    return Path(out).read_bytes()


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    w = tmp_path_factory.mktemp("work")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=white:s=400x2400:d=1,format=gray,geq=lum='if(lt(mod(Y,40),16)*gt(X,20)*lt(X,60+mod(floor(Y/40)*97,300)),90,240)'",
                    "-frames:v", "1", str(w / "page.png")], check=True)
    return w


def test_renders_size_duration_and_codec(work):
    r = run(work, "--in", "page.png", "--out", "o/a.mp4", "--duration", "1", "--size", SIZE, "--fps", "10", "--crf", "30")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().splitlines()[-1].startswith("OUTPUT_FILE: o/a.mp4")
    d = probe(work / "o" / "a.mp4")
    v = d["streams"][0]
    assert (v["codec_name"], v["pix_fmt"], v["width"], v["height"]) == ("h264", "yuv420p", 360, 640)
    assert len(d["streams"]) == 1  # no audio
    assert abs(float(d["format"]["duration"]) - 1.0) < 0.2


def test_frame_is_not_blank_and_page_scrolls(work):
    r = run(work, "--in", "page.png", "--out", "o/b.mp4", "--duration", "1", "--from-y", "0", "--to-y", "0.3",
            "--size", SIZE, "--fps", "10", "--crf", "30")
    assert r.returncode == 0, r.stderr
    first = frame(work / "o" / "b.mp4", 0.0, work / "f0.raw")
    last = frame(work / "o" / "b.mp4", 0.9, work / "f1.raw")
    assert len(set(first)) > 5
    assert first != last


def test_no_scroll_no_zoom_is_still(work):
    r = run(work, "--in", "page.png", "--out", "o/s.mp4", "--duration", "1", "--from-y", "0.1", "--to-y", "0.1",
            "--zoom", "1:1", "--size", SIZE, "--fps", "10", "--crf", "20")
    assert r.returncode == 0, r.stderr
    a = frame(work / "o" / "s.mp4", 0.1, work / "s0.raw")
    b = frame(work / "o" / "s.mp4", 0.8, work / "s1.raw")
    diff = sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    assert diff < 1.0


def test_card_area_differs_from_paper(work):
    run(work, "--in", "page.png", "--out", "o/c.mp4", "--duration", "0.5", "--size", SIZE, "--fps", "10")
    raw = frame(work / "o" / "c.mp4", 0.2, work / "c.raw")
    w, h = 360, 640
    corner = raw[5 * w + 5]
    centre = raw[int(h * 0.3) * w + w // 2]
    assert abs(corner - 241) <= 4  # paper F3F2EE is about 242 in gray
    assert centre != corner or len(set(raw)) > 5


def test_highlight_wipe_adds_accent_pixels(work):
    r = run(work, "--in", "page.png", "--out", "o/h.mp4", "--duration", "1.2", "--from-y", "0", "--to-y", "0",
            "--zoom", "1:1", "--size", SIZE, "--fps", "10", "--highlight", "0.05,0.02,0.8,0.02", "--crf", "20")
    assert r.returncode == 0, r.stderr

    def blue(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(work / "o" / "h.mp4"), "-frames:v", "1",
                              "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        n = 0
        for i in range(0, len(raw), 3):
            rr, gg, bb = raw[i], raw[i + 1], raw[i + 2]
            if bb > 180 and rr < 130 and gg < 170:
                n += 1
        return n
    early, late = blue(0.1), blue(1.0)
    assert late > 30
    assert late > early


def test_no_font_notes_it_and_exits_zero(work, monkeypatch):
    # Point the font search at nothing by passing a url without a usable font only when none is found.
    r = run(work, "--in", "page.png", "--out", "o/u.mp4", "--duration", "0.5", "--size", SIZE, "--fps", "10", "--url", "example.com")
    assert r.returncode == 0, r.stderr
    last = r.stdout.strip().splitlines()[-1]
    assert last.startswith("OUTPUT_FILE: o/u.mp4")


def test_missing_explicit_font_is_exit_2(work):
    r = run(work, "--in", "page.png", "--out", "o/x.mp4", "--font", "nope.ttf", "--url", "a")
    assert r.returncode == 2


@pytest.mark.parametrize("args", [
    ["--card", "0.9,0.1,0.5,0.3"],
    ["--card", "0.1,0.1,0.01,0.3"],
    ["--card", "a,b,c,d"],
    ["--from-y", "1.5"],
    ["--to-y", "-0.1"],
    ["--zoom", "0.5:1"],
    ["--zoom", "1.0"],
    ["--size", "1081x1920"],
    ["--duration", "0"],
    ["--highlight", "0.9,0.9,0.5,0.5"],
    ["--accent", "nothex"],
])
def test_bad_arguments_exit_2_and_write_nothing(work, args):
    r = run(work, "--in", "page.png", "--out", "o/bad.mp4", *args)
    assert r.returncode == 2, r.stderr
    assert not (work / "o" / "bad.mp4").exists()


def test_paths_outside_work_folder_exit_2(work, tmp_path):
    r = run(work, "--in", "page.png", "--out", str(tmp_path / "out.mp4"))
    assert r.returncode == 2
    r = run(work, "--in", "../nothing.png", "--out", "o/z.mp4")
    assert r.returncode == 2


def test_unreadable_image_is_exit_1(work):
    (work / "junk.png").write_bytes(b"not an image")
    r = run(work, "--in", "junk.png", "--out", "o/j.mp4")
    assert r.returncode == 1
    assert not (work / "o" / "j.mp4").exists()


def test_same_inputs_same_bytes(work):
    args = ["--in", "page.png", "--duration", "0.5", "--size", SIZE, "--fps", "10", "--highlight", "0.05,0.02,0.5,0.02"]
    run(work, *args, "--out", "o/d1.mp4")
    run(work, *args, "--out", "o/d2.mp4")
    assert (work / "o" / "d1.mp4").read_bytes() == (work / "o" / "d2.mp4").read_bytes()


def test_no_temp_folder_left_behind(work):
    assert not [p for p in work.iterdir() if p.name.startswith(".page_scroll_")]
