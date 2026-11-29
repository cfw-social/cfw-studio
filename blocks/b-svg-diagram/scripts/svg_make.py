#!/usr/bin/env python3
"""Lay out a flowchart or a bar chart from a JSON spec and write a standalone SVG.

    python3 ../../blocks/b-svg-diagram/scripts/svg_make.py --spec spec.json --out diagram.svg

Standard library only. Nothing from the spec is run or put in a command; text is escaped.
Exit 0 written, 2 bad spec or unsafe path. The caller then runs svg_check.py on the result.
Structural, illustrative and icon pictures are drawn by hand (see SKILL.md); this script
covers the two kinds that can be laid out by rule.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import svg_kit as kit  # noqa: E402

MARGIN = 20
ROW_H = 44          # box height with a subtitle
ROW_H_PLAIN = 36
GAP = 56            # vertical gap between layers
MAX_NODES = 24
MAX_BARS = 24


class SpecError(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise SpecError(msg)


def text_of(obj, key, limit, required=True):
    v = obj.get(key, "")
    need(isinstance(v, str), f"{key} must be text")
    need(not required or v.strip(), f"{key} is required")
    need(len(v) <= limit, f"{key} is longer than {limit} characters")
    need("\n" not in v, f"{key} must be one line")
    return v.strip()


def ramp_of(obj, default):
    r = obj.get("ramp", default)
    need(r in kit.RAMPS, f"ramp must be one of {', '.join(kit.RAMPS)}")
    return r


def legend_svg(legend, ramps_used, y):
    """One line: swatch then text, repeated. legend maps ramp name to meaning."""
    need(isinstance(legend, dict) and legend, "legend must be an object of ramp: meaning")
    parts, x = [], MARGIN
    for ramp, meaning in legend.items():
        need(ramp in kit.RAMPS, f"legend ramp {ramp!r} unknown")
        need(isinstance(meaning, str) and meaning.strip() and len(meaning) <= 40, "legend text is 1 to 40 characters")
        parts.append(f'<g class="c-{ramp}"><rect class="shape" x="{x}" y="{y - 10}" width="12" height="12" rx="2"/></g>')
        parts.append(f'<text class="ts" x="{x + 18}" y="{y}">{kit.esc(meaning)}</text>')
        x += 18 + int(kit.text_width(meaning, 12)) + 28
    need(x - 28 <= kit.WIDTH - MARGIN, "legend does not fit on one line; shorten it")
    return '<g class="legend">' + "".join(parts) + "</g>", y + 4


def flowchart(spec):
    nodes = spec.get("nodes")
    edges = spec.get("edges", [])
    need(isinstance(nodes, list) and 1 <= len(nodes) <= MAX_NODES, f"nodes: 1 to {MAX_NODES}")
    need(isinstance(edges, list), "edges must be a list")
    by_id = {}
    for n in nodes:
        need(isinstance(n, dict), "each node is an object")
        nid = text_of(n, "id", 24)
        need(nid.replace("-", "").replace("_", "").isalnum(), f"node id {nid!r}: letters, digits, - and _ only")
        need(nid not in by_id, f"duplicate node id {nid}")
        by_id[nid] = {"id": nid, "label": text_of(n, "label", 40),
                      "sub": text_of(n, "sub", 48, required=False), "ramp": ramp_of(n, kit.NEUTRAL)}
    # layers: longest path from the sources; a cycle or a self-loop is refused
    out = {k: [] for k in by_id}
    indeg = {k: 0 for k in by_id}
    elist = []
    for e in edges:
        need(isinstance(e, dict), "each edge is an object")
        a, b = text_of(e, "from", 24), text_of(e, "to", 24)
        need(a in by_id and b in by_id, f"edge {a}->{b} names an unknown node")
        need(a != b, "an edge cannot loop to its own node")
        elist.append({"from": a, "to": b, "label": text_of(e, "label", 20, required=False)})
        out[a].append(b)
        indeg[b] += 1
    layer, queue, seen = {k: 0 for k in by_id}, [k for k in by_id if indeg[k] == 0], 0
    deg = dict(indeg)
    while queue:
        k = queue.pop(0)
        seen += 1
        for b in out[k]:
            layer[b] = max(layer[b], layer[k] + 1)
            deg[b] -= 1
            if deg[b] == 0:
                queue.append(b)
    need(seen == len(by_id), "the edges contain a cycle; a flowchart here must run one way")
    for e in elist:
        need(layer[e["to"]] == layer[e["from"]] + 1,
             f"edge {e['from']}->{e['to']} skips a layer; add an intermediate step so no arrow crosses a box")
    rows = {}
    for k in by_id:
        rows.setdefault(layer[k], []).append(k)
    widest_row = max(len(v) for v in rows.values())
    labels = []
    for n in by_id.values():
        labels.append((n["label"], "th"))
        if n["sub"]:
            labels.append((n["sub"], "sub"))
    bw = kit.box_width(labels, minimum=120)
    avail = kit.WIDTH - 2 * MARGIN
    need(widest_row * bw + (widest_row - 1) * 24 <= avail,
         f"{widest_row} boxes of {bw}px do not fit one row; shorten labels or split the row")
    has_sub = any(n["sub"] for n in by_id.values())
    bh = ROW_H if has_sub else ROW_H_PLAIN
    pos, y = {}, MARGIN
    for li in sorted(rows):
        ids = rows[li]
        step = avail / len(ids)
        for i, k in enumerate(ids):
            cx = MARGIN + step * (i + 0.5)
            pos[k] = (round(cx - bw / 2), y)
        y += bh + GAP
    lowest = y - GAP
    body, ramps_used = [], {n["ramp"] for n in by_id.values()}
    for n in by_id.values():
        x, ty = pos[n["id"]]
        cx = x + bw / 2
        g = [f'<g class="c-{n["ramp"]}">', f'<rect class="shape" x="{x}" y="{ty}" width="{bw}" height="{bh}" rx="6"/>']
        if n["sub"]:
            g.append(f'<text class="th" x="{cx:g}" y="{ty + 18}" text-anchor="middle">{kit.esc(n["label"])}</text>')
            g.append(f'<text class="sub" x="{cx:g}" y="{ty + 34}" text-anchor="middle">{kit.esc(n["sub"])}</text>')
        else:
            g.append(f'<text class="th" x="{cx:g}" y="{ty + bh / 2 + 5:g}" text-anchor="middle">{kit.esc(n["label"])}</text>')
        g.append("</g>")
        body.append("".join(g))
    for e in elist:
        ax, ay = pos[e["from"]]
        bx, by = pos[e["to"]]
        x1, y1 = ax + bw / 2, ay + bh
        x2, y2 = bx + bw / 2, by
        mid = y1 + GAP / 2
        d = f"M{x1:g} {y1:g}V{y2:g}" if abs(x1 - x2) < 0.5 else f"M{x1:g} {y1:g}V{mid:g}H{x2:g}V{y2:g}"
        body.append(f'<path class="conn" d="{d}" marker-end="url(#arrow)"/>')
        if e["label"]:
            lx = x2 + 6 if abs(x1 - x2) >= 0.5 else x1 + 6
            body.append(f'<text class="ts" x="{lx:g}" y="{mid + 14:g}">{kit.esc(e["label"])}</text>')
    if spec.get("legend"):
        ly = lowest + 36
        leg, low = legend_svg(spec["legend"], ramps_used, ly)
        body.append(leg)
        lowest = low
    return body, lowest, ramps_used


def bar_chart(spec):
    series = spec.get("series")
    need(isinstance(series, list) and 1 <= len(series) <= MAX_BARS, f"series: 1 to {MAX_BARS}")
    unit = text_of(spec, "unit", 12, required=False)
    items, ramps_used = [], set()
    for s in series:
        need(isinstance(s, dict), "each series entry is an object")
        v = s.get("value")
        need(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 and v == v and abs(v) < 1e12,
             "value must be a number from 0 up")
        r = ramp_of(s, "teal")
        ramps_used.add(r)
        items.append({"label": text_of(s, "label", 32), "value": float(v), "ramp": r})
    label_w = int(max(kit.text_width(i["label"], 14, 500) for i in items)) + 8
    vals = [f"{i['value']:g}{(' ' + unit) if unit else ''}" for i in items]
    val_w = int(max(kit.text_width(v, 12) for v in vals)) + 10
    x0 = MARGIN + label_w + 12
    plot = kit.WIDTH - MARGIN - val_w - x0
    need(plot >= 120, "labels are too long for a chart row; shorten them")
    top = max(i["value"] for i in items) or 1.0
    body, y = [], MARGIN
    for i, v in zip(items, vals):
        w = max(1.0, round(plot * i["value"] / top, 1))
        body.append(f'<g class="c-{i["ramp"]}"><rect class="shape" x="{x0}" y="{y}" width="{w:g}" height="20" rx="3"/></g>')
        body.append(f'<text class="th" x="{MARGIN}" y="{y + 15}">{kit.esc(i["label"])}</text>')
        body.append(f'<text class="ts" x="{x0 + w + 6:g}" y="{y + 15}">{kit.esc(v)}</text>')
        y += 32
    lowest = y - 12
    body.append(f'<line class="axis" x1="{x0}" y1="{MARGIN - 6}" x2="{x0}" y2="{lowest + 4}"/>')
    lowest += 4
    if spec.get("legend"):
        leg, low = legend_svg(spec["legend"], ramps_used, lowest + 32)
        body.append(leg)
        lowest = low
    return body, lowest, ramps_used


def build(spec):
    need(isinstance(spec, dict), "spec must be a JSON object")
    kind = spec.get("kind")
    title = text_of(spec, "title", 80)
    desc = text_of(spec, "desc", 200)
    if kind == "flowchart":
        body, lowest, ramps = flowchart(spec)
    elif kind == "chart":
        need(spec.get("chart", "bar") == "bar", "only chart: bar is laid out by this script")
        body, lowest, ramps = bar_chart(spec)
    else:
        raise SpecError("kind must be flowchart or chart here; draw structural, illustrative and icon pictures by hand")
    return kit.wrap_svg(title, desc, "\n".join(body), lowest, ramps), {
        "kind": kind, "title": title, "ramps": sorted(ramps), "height": kit.viewbox_height(lowest)}


def inside_cwd(path):
    real, cwd = os.path.realpath(path), os.path.realpath(os.getcwd())
    return real == cwd or real.startswith(cwd + os.sep)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lay out a flowchart or bar chart as SVG.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--meta")
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 2
    for p in (a.spec, a.out, a.meta):
        if p and (not inside_cwd(p) or os.path.islink(p)):
            print(f"unsafe path (inside the current folder, not a link): {p}", file=sys.stderr)
            return 2
    try:
        with open(a.spec, encoding="utf-8") as fh:
            if os.path.getsize(a.spec) > 64 * 1024:
                raise SpecError("spec larger than 64 KB")
            spec = json.load(fh)
        svg, meta = build(spec)
    except (OSError, ValueError, SpecError) as e:
        print(f"bad spec: {e}", file=sys.stderr)
        return 2
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(svg)
    if a.meta:
        with open(a.meta, "w") as fh:
            json.dump(meta, fh, indent=2)
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
