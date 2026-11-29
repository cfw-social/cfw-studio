#!/usr/bin/env python3
"""Check one SVG against the b-svg-diagram house rules. Standard library only.

    python3 ../../blocks/b-svg-diagram/scripts/svg_check.py FILE.svg [--json OUT.json] [--png OUT.png]

Exit 0 pass (warnings allowed), 1 rules failed, 2 bad usage or unsafe path,
3 a PNG preview was asked for and rsvg-convert is not installed.
FILE, --json and --png must resolve inside the current folder.
"""
import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import svg_kit as kit  # noqa: E402

MAX_BYTES = 512 * 1024
FORBIDDEN_TAGS = {"lineargradient", "radialgradient", "filter", "mask", "pattern", "image",
                  "foreignobject", "script", "animate", "animatetransform", "animatemotion",
                  "set", "fedropshadow", "feblend", "fegaussianblur", "iframe", "style_import"}
SHAPES = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"}
SKIP_CONTAINERS = {"defs", "marker", "clippath", "symbol", "title", "desc", "style", "metadata"}
COLOUR_ATTRS = ("fill", "stroke", "color", "stop-color")
OK_COLOUR_WORDS = {"none", "currentcolor", "inherit", ""}
NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")


def local(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


# ---------- CSS (one <style>, light rules plus one dark media block) ----------

def parse_css(text):
    rules = []                                    # (tokens, props, dark, order)
    order = 0
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    pos, dark = 0, False
    pat = re.compile(r"\s*([^{}]+)\{([^{}]*)\}|\s*(\})")
    while pos < len(text):
        if re.match(r"\s*@media[^{]*prefers-color-scheme\s*:\s*dark[^{]*\{", text[pos:]):
            pos += re.match(r"\s*@media[^{]*\{", text[pos:]).end()
            dark = True
            continue
        m = pat.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(3):
            dark = False
            continue
        props = {}
        for decl in m.group(2).split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props[k.strip().lower()] = v.strip()
        for sel in m.group(1).split(","):
            tokens = sel.split()
            if tokens:
                rules.append((tokens, props, dark, order))
                order += 1
    return rules


def _token_match(tok, node):
    tag, classes = node
    m = re.match(r"^([a-zA-Z]*)((?:\.[\w-]+)*)$", tok)
    if not m:
        return False
    if m.group(1) and m.group(1).lower() != tag:
        return False
    need = [c for c in m.group(2).split(".") if c]
    return all(c in classes for c in need)


def selector_matches(tokens, chain):
    """chain is a list of (tag, classes) from root to the element; last token matches the element."""
    if not _token_match(tokens[-1], chain[-1]):
        return False
    i = len(tokens) - 2
    for node in reversed(chain[:-1]):
        if i < 0:
            break
        if _token_match(tokens[i], node):
            i -= 1
    return i < 0


def resolve(rules, chain, prop, dark, attrs=None):
    best, key = None, (-1, -1)
    for tokens, props, is_dark, order in rules:
        if prop not in props or (is_dark and not dark):
            continue
        if selector_matches(tokens, chain):
            k = (len(tokens) + (0.5 if is_dark else 0), order)
            if k >= key:
                best, key = props[prop], k
    if best is None and attrs is not None and prop in attrs:
        best = attrs[prop]
    return best


def hex_rgb(s):
    s = (s or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return None
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# ---------- geometry ----------

def f(v, default=0.0):
    try:
        return float(NUM.match(str(v).strip()).group(0))
    except (AttributeError, ValueError, TypeError):
        return default


def path_points(d):
    """Return (points, segments, closed). Curves add their control points to the bounds only."""
    toks = re.findall(r"[MmLlHhVvZzCcSsQqTtAa]|" + NUM.pattern, d or "")
    pts, segs, i = [], [], 0
    cx = cy = sx = sy = 0.0
    cmd, closed = None, False
    n = len(toks)

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < n:
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                closed = True
                if (cx, cy) != (sx, sy):
                    segs.append(((cx, cy), (sx, sy)))
                cx, cy = sx, sy
                continue
        if cmd is None:
            break
        rel = cmd.islower()
        c = cmd.upper()
        try:
            if c in "ML":
                x, y = num(), num()
                if rel:
                    x, y = cx + x, cy + y
                if c == "L":
                    segs.append(((cx, cy), (x, y)))
                if c == "M":
                    sx, sy = x, y
                    cmd = "l" if rel else "L"
                cx, cy = x, y
                pts.append((cx, cy))
            elif c == "H":
                x = num()
                x = cx + x if rel else x
                segs.append(((cx, cy), (x, cy)))
                cx = x
                pts.append((cx, cy))
            elif c == "V":
                y = num()
                y = cy + y if rel else y
                segs.append(((cx, cy), (cx, y)))
                cy = y
                pts.append((cx, cy))
            elif c in "CSQT":
                count = {"C": 3, "S": 2, "Q": 2, "T": 1}[c]
                coords = [(num(), num()) for _ in range(count)]
                for (x, y) in coords:
                    px, py = (cx + x, cy + y) if rel else (x, y)
                    pts.append((px, py))
                cx, cy = pts[-1]
            elif c == "A":
                rx, ry, _rot, _la, _sw = num(), num(), num(), num(), num()
                x, y = num(), num()
                x, y = (cx + x, cy + y) if rel else (x, y)
                cx, cy = x, y
                pts.append((cx, cy))
        except (IndexError, ValueError):
            break
    return pts, segs, closed


def bbox_of(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def seg_hits_box(p, q, box):
    """Liang-Barsky: does segment p-q touch the closed box (x0,y0,x1,y1)?"""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if pp == 0:
            if qq < 0:
                return False
        else:
            t = qq / pp
            if pp < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return t0 <= t1


def boxes_overlap(a, b, gap=0.0):
    return not (a[2] <= b[0] + gap or b[2] <= a[0] + gap or a[3] <= b[1] + gap or b[3] <= a[1] + gap)


def contains(outer, inner, slack=0.0):
    return (outer[0] - slack <= inner[0] and outer[1] - slack <= inner[1]
            and inner[2] <= outer[2] + slack and inner[3] <= outer[3] + slack)


# ---------- the checker ----------

class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, rule, where, msg, fix):
        self.errors.append({"rule": rule, "where": where, "message": msg, "fix": fix})

    def warn(self, rule, where, msg):
        self.warnings.append({"rule": rule, "where": where, "message": msg})


def where_of(el, n):
    return el.get("id") or f"<{local(el.tag)}> #{n}"


def sentence_case_warning(text):
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    caps = [w for w in words[1:] if w[0].isupper() and not (len(w) > 1 and w.isupper())]
    return len(words) >= 3 and len(caps) >= 2


def check(raw):
    rep = Report()
    meta = {"viewBox": None, "height": None, "ramps": [], "text_count": 0, "shape_count": 0}
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        rep.err("xml", "file", "DOCTYPE or ENTITY found", "Remove it. Standalone SVG needs neither.")
        return rep, meta
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        rep.err("xml", "file", f"not well-formed XML: {e}", "Fix the markup: close tags, escape & as &amp;.")
        return rep, meta
    if local(root.tag) != "svg" or not str(root.tag).startswith("{http://www.w3.org/2000/svg}"):
        rep.err("xml", "root", "root is not <svg xmlns=\"http://www.w3.org/2000/svg\">",
                "Use the standard SVG namespace on the root element.")
        return rep, meta

    vb = (root.get("viewBox") or "").split()
    H = None
    if len(vb) == 4 and vb[0] == "0" and vb[1] == "0" and f(vb[2], -1) == kit.WIDTH and f(vb[3], 0) > 0:
        H = f(vb[3])
        meta["viewBox"] = " ".join(vb)
        meta["height"] = H
    else:
        rep.err("viewbox", "root", f"viewBox must be \"0 0 {kit.WIDTH} H\", got {root.get('viewBox')!r}",
                f"Set viewBox=\"0 0 {kit.WIDTH} <lowest element + {kit.PAD_BOTTOM}>\".")
    if H is not None and root.get("width") and root.get("height"):
        if abs(f(root.get("width")) / kit.WIDTH - f(root.get("height")) / H) > 0.01:
            rep.err("viewbox", "root", "width/height ratio does not match the viewBox",
                    "Make width and height the viewBox size times one scale.")

    kids = [local(c.tag) for c in root.iter()]
    if "title" not in kids:
        rep.err("a11y", "root", "no <title>", "Add <title> with a short name, and <desc> with one sentence.")
    if "desc" not in kids:
        rep.err("a11y", "root", "no <desc>", "Add <desc> with one sentence saying what the picture shows.")

    css_text = "\n".join((e.text or "") for e in root.iter() if local(e.tag) == "style")
    rules = parse_css(css_text)
    has_dark = any(r[2] for r in rules)

    texts, shapes, ramps = [], [], set()
    counter = [0]

    def walk(el, chain, tx, ty):
        tag = local(el.tag)
        counter[0] += 1
        n = counter[0]
        classes = (el.get("class") or "").split()
        node = (tag, classes)
        here = chain + [node]
        w = where_of(el, n)
        if tag in FORBIDDEN_TAGS:
            rep.err("forbidden", w, f"<{tag}> is not allowed", "Use flat fills and thin strokes only. No gradients, filters, shadows, masks, images or scripts.")
        for a in el.attrib:
            la = local(a)
            if la in ("filter", "mask", "clip-path") or la.startswith("on"):
                rep.err("forbidden", w, f"attribute {la} is not allowed", "Remove it.")
            if la == "href" and not str(el.get(a)).startswith("#"):
                rep.err("forbidden", w, "external href", "Only same-file #references are allowed.")
        if "url(" in (el.get("style") or "") and "#" not in (el.get("style") or ""):
            rep.err("forbidden", w, "external url() in style", "Remove it.")
        if el.get("style"):
            rep.err("inline-style", w, "inline style attribute", "Move styling into a class in the <style> block.")
        for c in classes:
            if c.startswith("c-"):
                name = c[2:]
                if name in kit.RAMPS:
                    ramps.add(name)
                else:
                    rep.err("ramp", w, f"unknown colour ramp class {c}", "Use one of: " + ", ".join("c-" + r for r in kit.RAMPS))
        for ca in COLOUR_ATTRS:
            v = (el.get(ca) or "").strip().lower()
            if v not in OK_COLOUR_WORDS:
                rep.err("inline-colour", w, f'{ca}="{el.get(ca)}" is a literal colour',
                        "Colours come from classes (c-teal etc.) so dark mode works. Use fill=\"none\" only.")
        if el.get("opacity") or el.get("fill-opacity") or el.get("stroke-opacity"):
            rep.warn("opacity", w, "opacity is not flat colour; use a ramp instead")
        t = el.get("transform")
        ntx, nty = tx, ty
        if t:
            m = re.fullmatch(r"\s*translate\(\s*([-\d.]+)[ ,]*([-\d.]*)\s*\)\s*", t)
            if m:
                ntx, nty = tx + f(m.group(1)), ty + f(m.group(2) or 0)
            else:
                rep.err("transform", w, f"unsupported transform {t!r}", "Use absolute coordinates; only translate() is allowed on groups.")
        if tag in SKIP_CONTAINERS:
            return
        if tag in SHAPES:
            rec = shape_record(el, here, ntx, nty, w, rules)
            if rec:
                shapes.append(rec)
        elif tag == "text":
            texts.extend(text_records(el, here, ntx, nty, w, rules, rep))
        for child in el:
            if tag == "text":
                continue
            walk(child, here, ntx, nty)

    def shape_record(el, here, tx, ty, w, rules):
        tag = local(el.tag)
        classes = el.get("class") or ""
        if not classes.strip():
            rep.err("unclassed", w, f"<{tag}> has no class", "Give every shape a class (shape, conn, leader, axis) so colours come from the style block.")
        if tag == "rect":
            x, y, ww, hh = f(el.get("x")) + tx, f(el.get("y")) + ty, f(el.get("width")), f(el.get("height"))
            bb, segs, closed = (x, y, x + ww, y + hh), [], True
        elif tag == "circle":
            cx, cy, r = f(el.get("cx")) + tx, f(el.get("cy")) + ty, f(el.get("r"))
            bb, segs, closed = (cx - r, cy - r, cx + r, cy + r), [], True
        elif tag == "ellipse":
            cx, cy = f(el.get("cx")) + tx, f(el.get("cy")) + ty
            rx, ry = f(el.get("rx")), f(el.get("ry"))
            bb, segs, closed = (cx - rx, cy - ry, cx + rx, cy + ry), [], True
        elif tag == "line":
            p = (f(el.get("x1")) + tx, f(el.get("y1")) + ty)
            q = (f(el.get("x2")) + tx, f(el.get("y2")) + ty)
            bb, segs, closed = bbox_of([p, q]), [(p, q)], False
        elif tag in ("polyline", "polygon"):
            nums = [float(v) for v in NUM.findall(el.get("points") or "")]
            pts = [(nums[i] + tx, nums[i + 1] + ty) for i in range(0, len(nums) - 1, 2)]
            if not pts:
                return None
            segs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if tag == "polygon" else [])
            bb, closed = bbox_of(pts), tag == "polygon"
        else:
            pts, segs, closed = path_points(el.get("d"))
            pts = [(a + tx, b + ty) for a, b in pts]
            segs = [((a[0] + tx, a[1] + ty), (b[0] + tx, b[1] + ty)) for a, b in segs]
            if not pts:
                return None
            bb = bbox_of(pts)
        fill_light = resolve(rules, here, "fill", False, el.attrib)
        sw = resolve(rules, here, "stroke-width", False, el.attrib)
        if sw is not None and f(sw) > 1.5:
            rep.err("stroke", w, f"stroke-width {sw} is too thick", "Strokes are 0.5px for shapes and at most 1px for connectors and axes.")
        if el.get("stroke-width") and f(el.get("stroke-width")) > 1.5:
            rep.err("stroke", w, f"stroke-width {el.get('stroke-width')} is too thick", "Use 0.5 to 1.")
        is_conn = bool(set(classes.split()) & {"conn"}) or el.get("marker-end") or el.get("marker-start")
        if tag in ("line", "polyline", "path") and (is_conn or set(classes.split()) & {"leader", "axis"}):
            fl = (fill_light or "").strip().lower()
            if fl != "none":
                rep.err("connector-fill", w, "connector path is filled", "Connectors need fill=\"none\" (class conn, leader or axis sets it).")
        elif tag in ("path", "polyline") and not closed and (fill_light or "").strip().lower() != "none" and "shape" not in classes.split() and "arrowhead" not in classes.split():
            rep.err("connector-fill", w, "open path without fill=\"none\"", "Set fill=\"none\" on open lines, or give closed shapes the shape class.")
        return {"tag": tag, "w": w, "bb": bb, "segs": segs, "conn": bool(is_conn),
                "classes": classes.split(), "chain": here, "closed": closed,
                "stroke_only": tag in ("line", "polyline", "path") and not closed}

    def text_records(el, here, tx, ty, w, rules, rep):
        out = []
        classes = (el.get("class") or "").split()
        if not classes:
            rep.err("text-class", w, "text has no class", "Give every text a class: th (14px), ts or sub (12px).")
        size = resolve(rules, here, "font-size", False, el.attrib)
        size_px = f(size, 0)
        if size_px not in (12.0, 14.0):
            rep.err("text-size", w, f"font-size {size!r} not 12px or 14px", "Labels 14px (class th), subtitles and notes 12px (ts, sub).")
        weight = resolve(rules, here, "font-weight", False, el.attrib)
        weight = f(weight, 400)
        anchor = el.get("text-anchor") or resolve(rules, here, "text-anchor", False, el.attrib) or "start"
        parts = []
        spans = [c for c in el if local(c.tag) == "tspan"]
        if spans and any(c.get("x") is not None and c.get("y") is not None for c in spans):
            for c in spans:
                parts.append(("".join(c.itertext()), f(c.get("x", el.get("x"))), f(c.get("y", el.get("y")))))
        else:
            parts.append(("".join(el.itertext()), f(el.get("x")), f(el.get("y"))))
        for text, x, y in parts:
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                rep.warn("text-empty", w, "empty text element")
                continue
            x, y = x + tx, y + ty
            width = kit.text_width(text, size_px or 12, weight)
            x0 = x if anchor == "start" else (x - width / 2 if anchor == "middle" else x - width)
            bb = (x0, y - (size_px or 12) * 0.78, x0 + width, y + (size_px or 12) * 0.22)
            if sentence_case_warning(text):
                rep.warn("sentence-case", w, f"{text!r} looks like Title Case; use sentence case")
            out.append({"w": w, "text": text, "bb": bb, "chain": here, "size": size_px, "legend": False})
        return out

    walk(root, [], 0.0, 0.0)
    meta["text_count"] = len(texts)
    meta["shape_count"] = len(shapes)

    # ramps and legend
    colour = sorted(r for r in ramps if r != kit.NEUTRAL)
    meta["ramps"] = sorted(ramps)
    if len(colour) > kit.MAX_RAMPS:
        rep.err("ramp-count", "file", f"{len(colour)} colour ramps used ({', '.join(colour)})",
                f"Use at most {kit.MAX_RAMPS} ramps besides gray, each with one meaning.")
    legend_texts = [t for t in texts if any("legend" in n[1] for n in t["chain"])]
    if len(colour) >= 2:
        if not legend_texts:
            rep.err("legend", "file", "two or more colour ramps but no legend", "Add <g class=\"legend\"> with one line of text saying what each colour means.")
        else:
            ys = {round(t["bb"][3], 0) for t in legend_texts}
            if len(ys) > 1:
                rep.err("legend", "legend", "legend is not one line", "Put all legend entries on one baseline.")

    if not has_dark and (rules and any("fill" in r[1] or "stroke" in r[1] for r in rules)):
        rep.err("dark-mode", "style", "no @media (prefers-color-scheme: dark) block", "Add dark colours for every class in the style block.")

    # full-canvas background rect
    for s in shapes:
        if s["tag"] == "rect" and H and s["bb"][0] <= 0.5 and s["bb"][1] <= 0.5 and s["bb"][2] >= kit.WIDTH - 0.5 and s["bb"][3] >= H - 0.5:
            rep.err("dark-mode", s["w"], "full-canvas background rect", "Remove it. The picture must sit on a transparent canvas.")

    # bounds
    if H:
        for s in shapes:
            x0, y0, x1, y1 = s["bb"]
            if x0 < -0.01 or y0 < -0.01 or x1 > kit.WIDTH + 0.01 or y1 > H + 0.01:
                rep.err("bounds", s["w"], f"outside the viewBox ({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})", "Move it inside, or change the height.")
        for t in texts:
            x0, y0, x1, y1 = t["bb"]
            if x0 < 0 or y0 < 0 or x1 > kit.WIDTH or y1 > H:
                rep.err("bounds", t["w"], f"text {t['text']!r} outside the viewBox", "Move it, shorten it, or put it in the margin.")
        lows = [s["bb"][3] for s in shapes] + [t["bb"][3] for t in texts]
        if lows:
            pad = H - max(lows)
            lo, hi = kit.PAD_BOTTOM_RANGE
            if not lo <= pad <= hi:
                rep.err("height", "root", f"{pad:.0f}px below the lowest element; want {lo} to {hi}",
                        f"Set the viewBox height to {kit.viewbox_height(max(lows))}.")

    # text vs boxes, lines and other text
    boxes = [s for s in shapes if s["tag"] == "rect" and (s["bb"][2] - s["bb"][0]) >= 10 and (s["bb"][3] - s["bb"][1]) >= 10]
    for t in texts:
        tb = t["bb"]
        cxy = ((tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2)
        host = None
        for b in boxes:
            bb = b["bb"]
            if bb[0] <= cxy[0] <= bb[2] and bb[1] <= cxy[1] <= bb[3]:
                if host is None or (bb[2] - bb[0]) * (bb[3] - bb[1]) < (host["bb"][2] - host["bb"][0]) * (host["bb"][3] - host["bb"][1]):
                    host = b
        t["host"] = host
        if host and not contains(host["bb"], tb, -4.0 + 0.0):
            rep.err("text-fit", t["w"], f"text {t['text']!r} does not fit its box with 4px padding",
                    "Widen the box: width = longest label + 32px (svg_kit.box_width).")
        for b in boxes:
            if b is host:
                continue
            if boxes_overlap(b["bb"], tb) and not contains(b["bb"], tb):
                rep.err("text-crossed", t["w"], f"text {t['text']!r} is crossed by the edge of {b['w']}", "Move the text into clear margin or inside the box.")
        for s in shapes:
            if s["stroke_only"]:
                for p, q in s["segs"]:
                    if seg_hits_box(p, q, (tb[0] - 1, tb[1] - 1, tb[2] + 1, tb[3] + 1)):
                        rep.err("text-crossed", t["w"], f"text {t['text']!r} is crossed by line {s['w']}", "Reroute the line or move the text into clear margin.")
                        break
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if boxes_overlap(texts[i]["bb"], texts[j]["bb"], gap=0.5):
                rep.err("text-overlap", texts[i]["w"], f"text {texts[i]['text']!r} overlaps {texts[j]['text']!r}", "Move one label, or shorten it.")

    # connectors must not cross boxes they do not start or end on
    for s in shapes:
        if not s["conn"]:
            continue
        for b in boxes:
            x0, y0, x1, y1 = b["bb"]
            inner = (x0 + 2, y0 + 2, x1 - 2, y1 - 2)
            if inner[2] <= inner[0] or inner[3] <= inner[1]:
                continue
            if any(seg_hits_box(p, q, inner) for p, q in s["segs"]):
                rep.err("connector-cross", s["w"], f"connector crosses box {b['w']}", "Route the arrow around the box, through the gap between rows.")
                break

    # contrast, light and dark
    for t in texts:
        for dark in (False, True):
            fill = resolve(rules, t["chain"], "fill", dark)
            fg = hex_rgb(fill) if fill else (0, 0, 0)
            if fill and fg is None:
                continue
            bg_hex = kit.CANVAS["dark" if dark else "light"]
            if t.get("host"):
                hf = resolve(rules, t["host"]["chain"], "fill", dark)
                if hex_rgb(hf):
                    bg_hex = hf
            ratio = contrast(fg, hex_rgb(bg_hex))
            if ratio < 4.5:
                rep.err("contrast", t["w"], f"{'dark' if dark else 'light'} mode contrast {ratio:.1f} for {t['text']!r}",
                        "Pick a darker title colour on light fills and a lighter one on dark fills (ramp classes do this). Needs 4.5 or more.")
    return rep, meta


def inside_cwd(path):
    real = os.path.realpath(path)
    cwd = os.path.realpath(os.getcwd())
    return real == cwd or real.startswith(cwd + os.sep)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check an SVG against the b-svg-diagram rules.")
    ap.add_argument("file")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--png", dest="png_out")
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 2
    for p in (a.file, a.json_out, a.png_out):
        if p and (not inside_cwd(p) or os.path.islink(p)):
            print(f"unsafe path (must be inside the current folder, not a link): {p}", file=sys.stderr)
            return 2
    if not os.path.isfile(a.file) or os.path.getsize(a.file) > MAX_BYTES:
        print("file missing or larger than 512 KB", file=sys.stderr)
        return 2
    with open(a.file, "rb") as fh:
        raw = fh.read()
    rep, meta = check(raw)
    result = {"ok": not rep.errors, "errors": rep.errors, "warnings": rep.warnings, "meta": meta}
    if a.json_out:
        with open(a.json_out, "w") as fh:
            json.dump(result, fh, indent=2)
    print("PASS" if result["ok"] else "FAIL", a.file)
    for e in rep.errors:
        print(f"  ERROR {e['rule']} @ {e['where']}: {e['message']} -> {e['fix']}")
    for w in rep.warnings:
        print(f"  warn  {w['rule']} @ {w['where']}: {w['message']}")
    if not result["ok"]:
        return 1
    if a.png_out:
        rc = kit.render_png(a.file, a.png_out)
        if rc == 3:
            print("rsvg-convert not found; no PNG preview written", file=sys.stderr)
            return 3
        if rc:
            return 1
        print("preview", a.png_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
