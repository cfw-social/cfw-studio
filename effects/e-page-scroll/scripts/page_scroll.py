#!/usr/bin/env python3
"""page_scroll.py - a tall page image scrolls inside a browser-window card, over a paper background.

Python standard library plus ffmpeg and ffprobe only. No PIL, no numpy, no network. The programs are
run with argument lists (never a shell string). Output is H.264 yuv420p with no audio, and the same
inputs give the same bytes on the same ffmpeg.

How the picture is built
  1  paper background, one frame
  2  a window card at the fractional box: soft shadow, rounded corners, a title bar with three
     dots and, when a font is available, a URL pill with the URL text
  3  the page image is scaled to the card width (times a supersample factor), padded with paper at
     the bottom if it is short, and cropped to the card's view. The crop's y moves from
     from-y to to-y (fractions of the image height) with an ease-in-out curve
  4  zoompan scales the view from zoom[0] to zoom[1], anchored at the top centre, so the
     image fraction at the card's top edge is exactly the scroll position
  5  an optional accent highlight box (fractions of the image) is painted on the page before the
     scroll, and wiped in from left to right over the first 0.6 s

Usage
  page_scroll.py --in page.png --out clip.mp4 --card X,Y,W,H [options]

Exit codes
  0 done (a missing font is not an error: no URL text is drawn and the output line says so)
  1 the image could not be read or ffmpeg failed
  2 bad arguments, a bad box or fractions, or a path outside the work folder (nothing written)
  3 ffmpeg or ffprobe is not installed
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

MAX_PIXELS = 90_000_000
FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
)


class Usage(Exception):
    pass


class Failed(Exception):
    pass


class MissingTool(Exception):
    pass


def f(x):
    return "%.6f" % x


def even(x):
    return max(2, int(round(x / 2.0)) * 2)


def hexcolour(name, value):
    m = re.fullmatch(r"#?([0-9A-Fa-f]{6})", value.strip())
    if not m:
        raise Usage("%s must be six hex digits like 4C7FEA" % name)
    return "0x" + m.group(1).upper()


def fractions(name, value, n):
    parts = value.split(",")
    if len(parts) != n:
        raise Usage("%s needs %d comma-separated numbers" % (name, n))
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise Usage("%s must be numbers" % name)
    if any(math.isnan(v) or math.isinf(v) for v in nums):
        raise Usage("%s must be finite numbers" % name)
    return nums


def box(name, value):
    x, y, w, h = fractions(name, value, 4)
    if not (0 <= x < 1 and 0 <= y < 1 and 0.05 <= w <= 1 and 0.05 <= h <= 1 and x + w <= 1.0001 and y + h <= 1.0001):
        raise Usage("%s must be x,y,w,h fractions of the frame with w and h from 0.05 and the box inside the frame" % name)
    return x, y, w, h


def inside_work(path, what):
    work = os.path.realpath(os.getcwd())
    real = os.path.realpath(path)
    if real != work and not real.startswith(work + os.sep):
        raise Usage("%s %r must be inside the work folder (the current folder)" % (what, path))
    return real


def probe_image(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise MissingTool("ffprobe is not installed")
    r = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "json", path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        st = json.loads(r.stdout)["streams"][0]
        w, h = int(st["width"]), int(st["height"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise Failed("ffprobe could not read the input as an image")
    if not (8 <= w <= 16384 and 8 <= h <= 65535):
        raise Failed("the image size is outside what this tool accepts")
    return w, h


def find_font(explicit):
    """Return (font path or None, note)."""
    if explicit:
        if not re.fullmatch(r"[A-Za-z0-9 _./\\:()-]+", explicit) or "'" in explicit:
            raise Usage("--font has characters this tool does not accept in a path")
        if not os.path.isfile(explicit):
            raise Usage("--font %r is not a file" % explicit)
        return explicit, None
    for c in FONT_CANDIDATES:
        if os.path.isfile(c):
            return c, None
    return None, "no font found, no URL text drawn (pass --font FILE.ttf)"


def has_drawtext(ffmpeg):
    r = subprocess.run([ffmpeg, "-hide_banner", "-filters"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return " drawtext " in r.stdout


def rr_alpha(w, h, r):
    """geq alpha expression: an anti-aliased rounded rectangle of size w x h and corner radius r."""
    return ("255*clip(%s+0.5-hypot(max(max(%s-(X+0.5),(X+0.5)-(%d-%s)),0),max(max(%s-(Y+0.5),(Y+0.5)-(%d-%s)),0)),0,1)"
            % (f(r), f(r), w, f(r), f(r), h, f(r)))


def build_args():
    p = argparse.ArgumentParser(description="A tall page image scrolls inside a window card on paper.")
    p.add_argument("--in", dest="input", required=True, help="the page image (png or jpg), inside the work folder")
    p.add_argument("--out", required=True, help="output .mp4 inside the work folder")
    p.add_argument("--duration", type=float, default=4.0, help="seconds, 0.2 to 60 (default 4)")
    p.add_argument("--from-y", type=float, default=0.0, help="start scroll, fraction of image height (default 0)")
    p.add_argument("--to-y", type=float, default=0.05, help="end scroll, fraction of image height (default 0.05)")
    p.add_argument("--zoom", default="1.0:1.08", help="START:END scale, each 1 to 2 (default 1.0:1.08)")
    p.add_argument("--size", default="1080x1920", help="WxH of the video (default 1080x1920)")
    p.add_argument("--card", default="0.087,0.133,0.826,0.375", help="x,y,w,h of the window card as fractions of the frame")
    p.add_argument("--fps", type=int, default=30, help="frames per second, 5 to 60 (default 30)")
    p.add_argument("--url", default=None, help="text for the URL pill (needs a font)")
    p.add_argument("--accent", default="4C7FEA", help="accent colour, six hex digits")
    p.add_argument("--paper", default="F3F2EE", help="paper colour, six hex digits")
    p.add_argument("--font", default=None, help="a .ttf or .ttc file for the URL text")
    p.add_argument("--highlight", default=None, help="x,y,w,h as fractions of the image; wiped in over 0.6 s")
    p.add_argument("--crf", type=int, default=20, help="x264 quality, 0 to 51 (default 20)")
    return p


def check(a):
    if not 0.2 <= a.duration <= 60:
        raise Usage("--duration must be from 0.2 to 60")
    for n, v in (("--from-y", a.from_y), ("--to-y", a.to_y)):
        if math.isnan(v) or not 0 <= v <= 0.99:
            raise Usage("%s must be a fraction from 0 to 0.99" % n)
    zs = a.zoom.split(":")
    if len(zs) != 2:
        raise Usage("--zoom must look like 1.0:1.08")
    try:
        z0, z1 = float(zs[0]), float(zs[1])
    except ValueError:
        raise Usage("--zoom must look like 1.0:1.08")
    if not (1 <= z0 <= 2 and 1 <= z1 <= 2):
        raise Usage("--zoom values must each be from 1 to 2")
    m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", a.size.strip().lower())
    if not m:
        raise Usage("--size must look like 1080x1920")
    W, H = int(m.group(1)), int(m.group(2))
    if not (64 <= W <= 4096 and 64 <= H <= 4096) or W % 2 or H % 2:
        raise Usage("--size sides must be even numbers from 64 to 4096")
    card = box("--card", a.card)
    if not 5 <= a.fps <= 60:
        raise Usage("--fps must be from 5 to 60")
    if not 0 <= a.crf <= 51:
        raise Usage("--crf must be from 0 to 51")
    hl = None
    if a.highlight:
        hl = fractions("--highlight", a.highlight, 4)
        x, y, w, h = hl
        if not (0 <= x < 1 and 0 <= y < 1 and 0.005 <= w <= 1 and 0.005 <= h <= 1 and x + w <= 1.0001 and y + h <= 1.0001):
            raise Usage("--highlight must be x,y,w,h fractions of the image, inside it")
    if a.url is not None and (len(a.url) > 80 or any(ord(c) < 32 for c in a.url)):
        raise Usage("--url must be 80 characters or fewer with no control characters")
    return dict(z=(z0, z1), W=W, H=H, card=card, hl=hl,
                accent=hexcolour("--accent", a.accent), paper=hexcolour("--paper", a.paper))


def run(cmd, what):
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        tail = " ".join(r.stderr.strip().splitlines()[-2:])[:300]
        raise Failed("ffmpeg could not make the %s: %s" % (what, tail or "no message"))


def geometry(c):
    W, H = c["W"], c["H"]
    x, y, w, h = c["card"]
    cx, cy, cw, ch = even(x * W), even(y * H), even(w * W), even(h * H)
    tb = even(W * 0.052)
    if ch <= tb + 8 or cw < 64:
        raise Usage("--card is too small for a title bar")
    return cx, cy, cw, ch, tb, even(W * 0.014)


def make_scene(ffmpeg, tmp, c, geo, font, url, drawtext_ok):
    """One PNG: paper, shadow, the window card with its title bar. The page view is laid over it later."""
    W, H = c["W"], c["H"]
    cx, cy, cw, ch, tb, R = geo
    m = even(W * 0.03)
    dd = even(tb * 0.26)
    gap = int(dd * 1.7)
    dx0 = int(tb * 0.42)
    dy0 = (tb - dd) // 2
    ph = even(tb * 0.58)
    px = dx0 + 3 * gap + int(tb * 0.25)
    pw = max(8, cw - px - int(tb * 0.5))
    pill_a = rr_alpha(pw, ph, ph / 2.0)
    dot_a = rr_alpha(dd, dd, dd / 2.0)
    g = []
    g.append("color=c=%s:s=%dx%d:d=1,format=rgba[bg]" % (c["paper"], W, H))
    g.append("color=c=0xFFFFFF:s=%dx%d:d=1,format=rgba,"
             "drawbox=x=0:y=0:w=%d:h=%d:color=0xE8E8ED:t=fill,"
             "drawbox=x=0:y=%d:w=%d:h=1:color=0xD0D0D6:t=fill[base]" % (cw, ch, cw, tb, tb - 1, cw))
    chain = "base"
    for i, col in enumerate(("0xFF5F57", "0xFEBC2E", "0x28C840")):
        g.append("color=c=%s:s=%dx%d:d=1,format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='%s'[dot%d]"
                 % (col, dd, dd, dot_a, i))
        g.append("[%s][dot%d]overlay=x=%d:y=%d:format=auto[d%d]" % (chain, i, dx0 + i * gap, dy0, i))
        chain = "d%d" % i
    g.append("color=c=0xFFFFFF:s=%dx%d:d=1,format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='%s'[pill]"
             % (pw, ph, pill_a))
    g.append("[%s][pill]overlay=x=%d:y=%d:format=auto[withpill]" % (chain, px, (tb - ph) // 2))
    last = "withpill"
    if font and url and drawtext_ok:
        textfile = os.path.join(tmp, "url.txt")
        with open(textfile, "w", encoding="utf-8") as fh:
            fh.write(url)
        fs = max(8, int(ph * 0.52))
        g.append("[withpill]drawtext=fontfile='%s':textfile='%s':fontsize=%d:fontcolor=0x555560:x=%d:y=%d+(%d-text_h)/2[withtext]"
                 % (font.replace("\\", "/").replace(":", "\\:"), textfile.replace("\\", "/").replace(":", "\\:"),
                    fs, px + int(ph * 0.5), (tb - ph) // 2, ph))
        last = "withtext"
    g.append("[%s]format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='%s',split[card][shsrc]" % (last, rr_alpha(cw, ch, R)))
    g.append("[shsrc]lutrgb=r=0:g=0:b=0,colorchannelmixer=aa=0.30,pad=%d:%d:%d:%d:color=black@0,gblur=sigma=%d[shadow]"
             % (cw + 2 * m, ch + 2 * m, m, m, max(2, m // 3)))
    g.append("[bg][shadow]overlay=x=%d:y=%d:format=auto[bgs]" % (cx - m, cy - m + max(2, m // 3)))
    g.append("[bgs][card]overlay=x=%d:y=%d:format=auto,format=rgb24[out]" % (cx, cy))
    out = os.path.join(tmp, "scene.png")
    run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex", ";".join(g),
         "-map", "[out]", "-frames:v", "1", out], "window card")
    # mask for the page view: opaque inside the card's lower corners' rounding
    vh = ch - tb
    corner = ("255*clip(%s+0.5-hypot(max(max(%s-(X+0.5),(X+0.5)-(%d-%s)),0),max((Y+0.5)-(%d-%s),0)),0,1)"
              % (f(R), f(R), cw, f(R), vh, f(R)))
    mask = os.path.join(tmp, "mask.png")
    run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "color=c=black:s=%dx%d:d=1,format=gray,geq=lum='%s'" % (cw, vh, corner),
         "-frames:v", "1", mask], "view mask")
    return out, mask


def main(argv):
    a = build_args().parse_args(argv)
    c = check(a)
    src = inside_work(a.input, "--in")
    if not os.path.isfile(src):
        raise Usage("--in %r is not a file" % a.input)
    out = inside_work(a.out, "--out")
    if out == src or os.path.isdir(out) or not out.lower().endswith(".mp4"):
        raise Usage("--out must be a new .mp4 file name, not the input")
    geo = geometry(c)
    cx, cy, cw, ch, tb, R = geo
    vh = ch - tb
    iw, ih = probe_image(src)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MissingTool("ffmpeg is not installed")
    font, note = find_font(a.font)
    drawtext_ok = has_drawtext(ffmpeg)
    if font and a.url and not drawtext_ok:
        font, note = None, "this ffmpeg has no drawtext filter, no URL text drawn"
    if not a.url:
        note = None  # nothing to draw, nothing to report

    z0, z1 = c["z"]
    zmax = max(z0, z1)
    ss = 2
    sw = even(cw * ss * zmax)
    sh = int(round(ih * sw / float(iw)))
    if sw * sh > MAX_PIXELS:
        ss = 1
        sw = even(cw * ss * zmax)
        sh = int(round(ih * sw / float(iw)))
        if sw * sh > MAX_PIXELS:
            raise Usage("the page image is too tall for this tool at this size")
    vhs = even(vh * sw / float(cw))
    n = max(2, int(round(a.duration * a.fps)))
    y0 = int(round(a.from_y * sh))
    y1 = int(round(a.to_y * sh))
    ease = "(st(0,n/%d)*ld(0)*ld(0)*(3-2*ld(0)))" % (n - 1)
    ycrop = "%d+(%d)*%s" % (y0, y1 - y0, ease)
    zexpr = "%s+(%s)*(st(1,on/%d)*ld(1)*ld(1)*(3-2*ld(1)))" % (f(z0), f(z1 - z0), n - 1)
    padh = max(sh, max(y0, y1) + vhs)

    tmpdir = tempfile.mkdtemp(prefix=".page_scroll_", dir=os.getcwd())
    try:
        scene, mask = make_scene(ffmpeg, tmpdir, c, geo, font, a.url, drawtext_ok)
        g = []
        g.append("[0:v]scale=%d:%d:flags=lanczos,pad=%d:%d:0:0:color=%s[pg]" % (sw, sh, sw, padh, c["paper"]))
        page = "pg"
        if c["hl"]:
            hx, hy, hw, hh = c["hl"]
            bx, by = int(round(hx * sw)), int(round(hy * sh))
            bw, bh = max(8, int(round(hw * sw))), max(8, int(round(hh * sh)))
            th = max(2, int(round(4 * sw / float(cw))))
            wipe = "min(1,T/0.6)"
            g.append("color=c=%s@0:s=%dx%d:r=%d:d=%s,format=rgba,"
                     "drawbox=x=0:y=0:w=iw:h=ih:color=%s@0.14:t=fill:replace=1,drawbox=x=0:y=0:w=iw:h=ih:color=%s@0.95:t=%d:replace=1,"
                     "format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(lt(X+1,W*%s),alpha(X,Y),0)'[hl]"
                     % (c["accent"], bw, bh, a.fps, f(a.duration + 0.5), c["accent"], c["accent"], th, wipe))
            g.append("[pg][hl]overlay=x=%d:y=%d:format=auto[pgh]" % (bx, by))
            page = "pgh"
        g.append("[%s]crop=%d:%d:0:'%s'[strip]" % (page, sw, vhs, ycrop))
        g.append("[strip]zoompan=z='%s':x='iw/2-iw/zoom/2':y='0':d=1:s=%dx%d:fps=%d[view]" % (zexpr, cw, vh, a.fps))
        g.append("[2:v]format=gray[m]")
        g.append("[view]format=yuv420p[v420];[v420][m]alphamerge[viewm]")
        g.append("[1:v][viewm]overlay=x=%d:y=%d:format=auto,format=yuv420p[out]" % (cx, cy + tb))
        cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-protocol_whitelist", "file",
               "-loop", "1", "-framerate", str(a.fps), "-t", f(a.duration + 0.5), "-i", src,
               "-loop", "1", "-framerate", str(a.fps), "-t", f(a.duration + 0.5), "-i", scene,
               "-loop", "1", "-framerate", str(a.fps), "-t", f(a.duration + 0.5), "-i", mask,
               "-filter_complex", ";".join(g), "-map", "[out]", "-frames:v", str(n),
               "-r", str(a.fps), "-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium", "-pix_fmt", "yuv420p",
               "-threads", "1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-map_metadata", "-1",
               "-movflags", "+faststart", "-an", out]
        os.makedirs(os.path.dirname(out), exist_ok=True)
        sys.stderr.write("page_scroll: %dx%d image -> %dx%d card, y %.3f..%.3f, zoom %.2f:%.2f, %d frames\n"
                         % (iw, ih, cw, ch, a.from_y, a.to_y, z0, z1, n))
        try:
            run(cmd, "clip")
        except Failed:
            if os.path.isfile(out):
                os.remove(out)
            raise
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    print("OUTPUT_FILE: " + a.out + (" (%s)" % note if note else ""))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Usage as e:
        sys.stderr.write("page_scroll.py: %s\n" % e)
        sys.exit(2)
    except MissingTool as e:
        sys.stderr.write("page_scroll.py: %s\n" % e)
        sys.exit(3)
    except Failed as e:
        sys.stderr.write("page_scroll.py: %s\n" % e)
        sys.exit(1)
