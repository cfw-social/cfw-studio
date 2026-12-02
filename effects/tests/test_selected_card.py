"""Tests for e-selected-card. They make a synthetic clip with ffmpeg and need no account.

    cd effects && python3 -I -m pytest tests/test_selected_card.py -q
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "e-selected-card" / "scripts" / "selected_card.py"

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                                reason="ffmpeg and ffprobe are not installed")

W, H = 360, 640
BW, BH = 1080, 1920


def run(work, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], cwd=str(work),
                          capture_output=True, text=True, timeout=180)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def rgb(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-pix_fmt", "rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return raw


def px(raw, x, y):
    i = (y * W + x) * 3
    return raw[i], raw[i + 1], raw[i + 2]


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    w = tmp_path_factory.mktemp("work")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=200x200:r=10:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(w / "in.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x808080:s=200x200:r=10:d=0.5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(w / "flat.mp4")], check=True)
    return w


BOX = "0.1,0.5,0.8,0.4"


def test_size_duration_audio_and_codec(work):
    r = run(work, "--in", "in.mp4", "--out", "o/a.mp4", "--size", "360x640", "--box", BOX, "--crf", "30")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().splitlines()[-1] == "OUTPUT_FILE: o/a.mp4"
    d = probe(work / "o" / "a.mp4")
    v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
    assert (v["codec_name"], v["pix_fmt"], v["width"], v["height"]) == ("h264", "yuv420p", W, H)
    assert any(s["codec_type"] == "audio" for s in d["streams"])
    assert abs(float(d["format"]["duration"]) - 1.0) < 0.2


def big(raw, x, y):
    i = (y * BW + x) * 3
    return raw[i], raw[i + 1], raw[i + 2]


def render_big(work, name, *extra):
    r = run(work, "--in", "flat.mp4", "--out", "o/%s.mp4" % name, "--size", "1080x1920", "--box", BOX, "--crf", "8",
            "--accent", "FF0000", "--paper", "FFFFFF", *extra)
    assert r.returncode == 0, r.stderr
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.2", "-i", str(work / "o" / ("%s.mp4" % name)), "-frames:v", "1",
                           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout


def test_border_and_paper(work):
    raw = render_big(work, "b")
    assert min(big(raw, 5, 5)) > 240  # paper is white
    x0, y0, cw = 108, 960, 864  # card top-left and width at 1080x1920
    mid = big(raw, x0 + cw // 4, y0 + 1)  # on the top border, away from handles
    assert mid[0] > 200 and mid[1] < 80
    inside = big(raw, x0 + cw // 4, y0 + 30)  # clip (flat grey)
    assert abs(inside[0] - 128) < 12 and abs(inside[1] - 128) < 12


def reds(raw):
    return sum(1 for i in range(0, len(raw), 3) if raw[i] > 200 and raw[i + 1] < 80 and raw[i + 2] < 80)


def whites_inside_card(raw):
    n = 0
    for y in range(960 + 4, 960 + 744 - 4):
        for x in (108 + 4, 108 + 864 - 4, 108 + 432):
            if min(big(raw, x, y)) > 240:
                n += 1
    return n


def test_handles_are_white_squares_with_accent_stroke(work):
    raw = render_big(work, "h8", "--handles", "8")
    # the top-left handle is centred on the card corner (108, 960): white inside, red stroke around
    assert min(big(raw, 108 + 2, 960 + 2)) > 240
    assert big(raw, 108 - 6, 960)[0] > 200 and big(raw, 108 - 6, 960)[1] < 80
    assert min(big(raw, 108 - 4, 960)) > 240  # white inside the handle, outside the card


def test_handle_count_changes_with_option(work):
    counts = {n: reds(render_big(work, "n" + n, "--handles", n)) for n in ("8", "4", "0")}
    assert counts["8"] > counts["4"] > counts["0"]


def test_default_avatar_card_has_no_handles(work):
    plain = reds(render_big(work, "def"))
    zero = reds(render_big(work, "zero", "--handles", "0"))
    eight = reds(render_big(work, "eight", "--handles", "8"))
    assert plain == zero
    assert eight > plain


def test_slide_up_entrance_moves_card(work):
    r = run(work, "--in", "in.mp4", "--out", "o/e.mp4", "--size", "360x640", "--box", BOX, "--crf", "10",
            "--paper", "FFFFFF", "--enter", "slide-up:0.5")
    assert r.returncode == 0, r.stderr

    def card_rows(t):
        raw = rgb(work / "o" / "e.mp4", t)
        ys = [y for y in range(H) if px(raw, 180, y) not in ((255, 255, 255),) and sum(px(raw, 180, y)) < 740]
        return ys[0] if ys else None
    early, late = card_rows(0.1), card_rows(0.9)
    assert late is not None
    assert early is None or early > late


def test_transparent_mov(work):
    r = run(work, "--in", "in.mp4", "--out", "o/t.mov", "--size", "360x640", "--box", BOX, "--paper", "none")
    assert r.returncode == 0, r.stderr
    v = [s for s in probe(work / "o" / "t.mov")["streams"] if s["codec_type"] == "video"][0]
    assert v["codec_name"] == "prores"
    assert "a" in v["pix_fmt"]  # yuva444p10le


def test_transparent_needs_mov(work):
    r = run(work, "--in", "in.mp4", "--out", "o/t.mp4", "--paper", "none")
    assert r.returncode == 2
    assert not (work / "o" / "t.mp4").exists()


def test_contain_and_position_render(work):
    for extra in (["--fit", "contain"], ["--position", "50%,0%"], ["--position", "0%,100%"]):
        r = run(work, "--in", "in.mp4", "--out", "o/f.mp4", "--size", "360x640", "--box", BOX, *extra)
        assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("args", [
    ["--box", "0.5,0.5,0.8,0.8"],
    ["--box", "0.1,0.1,0.01,0.3"],
    ["--box", "x"],
    ["--handles", "5"],
    ["--enter", "slide-down:1"],
    ["--enter", "slide-up:9"],
    ["--position", "150%,0%"],
    ["--position", "left"],
    ["--accent", "red"],
    ["--paper", "nope"],
    ["--size", "361x640"],
])
def test_bad_arguments_exit_2_and_write_nothing(work, args):
    r = run(work, "--in", "in.mp4", "--out", "o/bad.mp4", *args)
    assert r.returncode == 2, r.stderr
    assert not (work / "o" / "bad.mp4").exists()


def test_paths_outside_work_folder_exit_2(work, tmp_path):
    assert run(work, "--in", "in.mp4", "--out", str(tmp_path / "x.mp4")).returncode == 2
    assert run(work, "--in", "../in.mp4", "--out", "o/y.mp4").returncode == 2
    assert run(work, "--in", "in.mp4", "--out", "in.mp4").returncode == 2


def test_unreadable_clip_is_exit_1(work):
    (work / "junk.mp4").write_bytes(b"not a video")
    r = run(work, "--in", "junk.mp4", "--out", "o/j.mp4")
    assert r.returncode == 1


def test_same_inputs_same_bytes(work):
    args = ["--in", "in.mp4", "--size", "360x640", "--box", BOX, "--enter", "slide-up:0.3"]
    run(work, *args, "--out", "o/d1.mp4")
    run(work, *args, "--out", "o/d2.mp4")
    assert (work / "o" / "d1.mp4").read_bytes() == (work / "o" / "d2.mp4").read_bytes()
