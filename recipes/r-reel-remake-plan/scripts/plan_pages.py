"""The storyboard pages of a plan: colours, line breaks, pieces and HTML. Standard library only.

lay_out() turns a checked plan and the paragraphs of our script into pages; page_html() writes one page. Every line is
broken here, with cautious letter widths, so the height is known before a browser runs and no text can run off a page.
Nothing is left out: a list that is too long goes on in a second card, a part that is too long goes on on the next page.
Used by draw_plan.py. It writes no file and starts no program.
"""
import html
import unicodedata

from plan_look import sketch
from plan_schema import PRESENTER_SHOTS, shoot_list
from rp_common import Stop

W, H = 1080, 1920
LEFT, TOP, BOTTOM = 72, 100, 1800
WIDTH = W - 2 * LEFT
SMALL, BODY = 28, 34
SHOTS = {"split_presenter_media": "Split screen: presenter and media", "fullframe_presenter": "Presenter, full screen",
         "media_only": "Media, full screen", "illustration_only": "Drawing, full screen", "text_card": "Text card",
         "title_card_over_media": "Title over media", "other": "Another layout"}
MEDIA = {"own_footage": "Film it yourself", "screen_capture": "Screen recording or page picture",
         "stock_licensed": "Stock clip with a licence", "graphic_card": "Card made by your bot",
         "illustration": "Drawing made by your bot", "effect_sample": "Effect clip made by your bot", "none": "No extra media"}
LETTERS = (("ijl'|", 0.36), (" .,;:!()[]I/-ft", 0.46), ("rsczJ", 0.56), ("w", 0.84), ("mMWO@%&QG", 1.02))


# ---- text ------------------------------------------------------------------------------------------

def char_width(c, bold):
    """The width of one letter as a share of the font size, from the widest common fonts, so real ones are narrower."""
    if unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0.0
    if unicodedata.east_asian_width(c) in "WF" or ord(c) > 0x1F000:
        return 1.35
    w = next((share for letters, share in LETTERS if c in letters), 0.80 if c.isupper() or not c.isascii() else 0.65)
    return w * (1.12 if bold else 1.0)


def width_of(text, size, bold=False):
    return sum(char_width(c, bold) for c in text) * size


def wrap(text, size, width, bold=False):
    """Lines no wider than `width`. A word longer than a line is broken; no letter is ever dropped."""
    lines, line = [], ""
    for word in text.split():
        if width_of((line + " " + word).strip(), size, bold) <= width:
            line = (line + " " + word).strip()
            continue
        if line:
            lines.append(line)
        line = ""
        for c in word:
            if line and width_of(line + c, size, bold) > width:
                lines.append(line)
                line = ""
            line += c
    return lines + [line] if line else lines


def seconds(value):
    return ("%.1f" % value).replace(".0", "")


def span(a, b):
    return "%s to %s s" % (seconds(a), seconds(b))


# ---- pieces of a page ------------------------------------------------------------------------------

class Piece:
    """One part of a page that is never split: a height, and HTML placed from its own top left corner."""

    def __init__(self, height=0, part=None, keep=0, visual=None):
        self.height, self.part, self.keep, self.visual, self.html = height, part, keep, visual, []

    def text(self, x, y, words, size=BODY, bold=False, colour="fg", right=False, extra=""):
        side = "right:%dpx" % (WIDTH - x) if right else "left:%dpx" % x
        self.html.append('<p style="%s;top:%dpx;font:%d %dpx/%dpx var(--font);color:var(--%s);%s">%s</p>'
                         % (side, y, 700 if bold else 400, size, round(size * 1.3), colour, extra, html.escape(words)))

    def box(self, x, y, w, h, colour, radius=0):
        self.html.append('<i style="left:%dpx;top:%dpx;width:%dpx;height:%dpx;background:var(--%s);border-radius:%dpx"></i>'
                         % (x, y, w, h, colour, radius))


def effect_name(effect):
    return effect[2:].replace("-", " ").capitalize()


def visual_name(ident):
    """`Visual 3` for V03. A web page can have a name of its own, and keeps it."""
    return "Visual %d" % int(ident[1:]) if ident.startswith("V") else ident


def visual_piece(v, part):
    x, lines = 128, []
    room = WIDTH - x - 28
    media = MEDIA[v["media_source"]]
    if v["effect"]:
        media += ": %s" % effect_name(v["effect"]) if v["media_source"] == "effect_sample" else ", with the effect %s" % effect_name(v["effect"])
    lines += [(t, "muted") for t in wrap(media, SMALL, room)]
    if v["label"]:
        lines.append(("Label: %s, then a name of %d word%s" % (v["label"]["ordinal"], v["label"]["name_words"],
                                                              "" if v["label"]["name_words"] == 1 else "s"), "muted"))
    for cue in v["caption_cues"]:
        said = " ".join(w.upper() if w == cue["pill"] else w for w in cue["words"])
        lines += [(t, "fg") for t in wrap("Words on screen at %s s: %s" % (seconds(cue["t"]), said), SMALL, room)]
    titles = wrap(SHOTS[v["shot_type"]], BODY, room, True)
    p = Piece(max(176, 72 + 44 * len(titles) + 38 * len(lines)) + 16, part, visual=v["id"])
    p.box(0, 0, WIDTH, p.height - 16, "card", 22)
    p.html.append(sketch(v))
    p.text(x, 14, visual_name(v["id"]), SMALL, True, "muted")
    p.text(WIDTH - 28, 14, span(v["start_s"], v["end_s"]), SMALL, False, "muted", right=True)
    y = 52
    for t in titles:
        p.text(x, y, t, BODY, True)
        y += 44
    for t, colour in lines:
        p.text(x, y, t, SMALL, False, colour)
        y += 38
    return p


def part_name(beat):
    return {"hook": "Hook", "close": "Close"}.get(beat) or "Item %s" % beat.split("_")[1]


def part_header(beat, start, end, keep=0):
    """The part's name and time. keep=0 is the name again, at the top of the next page."""
    name = part_name(beat) + ("" if keep else " (continued)")
    p = Piece(88, beat, keep)
    wide = round(width_of(name, 36, True)) + 40
    p.box(0, 0, wide, 64, "accent", 32)
    p.text(0, 9, name, 36, True, "onaccent", extra="width:%dpx;text-align:center" % wide)
    p.text(WIDTH, 14, span(start, end), SMALL, False, "muted", right=True)
    return p


def cards(title, rows):
    """Cards with a title and rows of (words, amount). A long list goes on in a second card."""
    out, drawn, y = [], [], 84

    def close():
        p = Piece(y + 36)
        p.box(0, 0, WIDTH, y + 12, "card", 22)
        p.text(28, 26, title + (" (continued)" if out else ""), 36, True)
        for a in drawn:
            p.text(*a)
        out.append(p)
    for words, amount in rows:
        lines = wrap(words, BODY, WIDTH - 56 - (290 if amount else 0))
        if drawn and y + 46 * len(lines) > 1100:
            close()
            drawn, y = [], 84
        for n, t in enumerate(lines):
            drawn.append((28, y, t))
            if n == 0 and amount:
                drawn.append((WIDTH - 28, y + 4, amount, SMALL, False, "muted", True))
            y += 46
        y += 10
    if drawn:
        close()
    return out


def amount(rows, one):
    return "%d %s%s, %s s" % (len(rows), one, "" if len(rows) == 1 else "s", seconds(sum(v["end_s"] - v["start_s"] for v in rows)))


def overview(plan, brand_name):
    vis, out = plan["visuals"], []
    for t in wrap(brand_name, SMALL, WIDTH, True)[:2]:
        p = Piece(44)
        p.text(0, 0, t, SMALL, True, "muted")
        out.append(p)
    p = Piece(132)
    p.text(0, 0, "Plan for our reel", 84, True)
    out.append(p)
    p = Piece(186)
    third = (WIDTH - 40) // 3
    facts = ((seconds(plan["duration_s"]) + " s", "long"), (str(len(vis)), "visual" if len(vis) == 1 else "visuals"),
             (plan["presenter"].capitalize(), "presenter"))
    for n, (big, small) in enumerate(facts):
        x = n * (third + 20)
        p.box(x, 0, third, 154, "card", 22)
        p.text(x + 28, 22, big, 56, True)
        p.text(x + 28, 98, small, SMALL, False, "muted")
    out.append(p)
    parts = parts_of(plan)
    p = Piece(26 + 60 + 54 * len(parts) + 22 + 24)
    p.box(0, 0, WIDTH, p.height - 24, "card", 22)
    p.text(28, 26, "The parts", 36, True)
    bar_x, bar_w = 200, WIDTH - 200 - 250
    for n, (beat, rows) in enumerate(parts):
        y = 26 + 62 + 54 * n
        a, b = rows[0]["start_s"], rows[-1]["end_s"]
        p.text(28, y, part_name(beat), SMALL)
        p.box(bar_x, y + 8, bar_w, 22, "line", 11)
        p.box(bar_x + round(bar_w * a / plan["duration_s"]), y + 8, max(14, round(bar_w * (b - a) / plan["duration_s"])), 22, "accent", 11)
        p.text(WIDTH - 28, y, span(a, b), SMALL, False, "muted", right=True)
    out.append(p)
    cards_of = [v for v in vis if v["media_source"] == "graphic_card" or v["media_source"] == "none" and v["shot_type"] not in PRESENTER_SHOTS]
    makes = (("Cards", cards_of), ("Drawings", [v for v in vis if v["media_source"] == "illustration"]),
             ("Effect clips", [v for v in vis if v["media_source"] == "effect_sample"]))
    out += cards("You film or find", [(words, amount(rows, "clip")) for words, rows in shoot_list(vis) if rows])
    names = sorted({effect_name(v["effect"]) for v in vis if v["effect"]})
    out += cards("Your bot makes", [(words, amount(rows, "piece")) for words, rows in makes if rows]
                 + ([("Effects to use: " + ", ".join(names), "")] if names else []))
    return out + cards("Web pages to show", [("%s: %s" % (visual_name(p["id"]), p["url"]), "") for p in plan.get("pages") or []])


def parts_of(plan):
    out = []
    for v in plan["visuals"]:
        if not out or out[-1][0] != v["mirrors_beat"]:
            out.append((v["mirrors_beat"], []))
        out[-1][1].append(v)
    return out


def part_pieces(plan, paragraphs):
    out = []
    for (beat, rows), words in zip(parts_of(plan), paragraphs):
        lines = wrap(words, BODY, WIDTH - 34)
        out.append(part_header(beat, rows[0]["start_s"], rows[-1]["end_s"], keep=min(len(lines), 8) + 1))
        for n, t in enumerate(lines):
            last = n == len(lines) - 1
            p = Piece(46 + (26 if last else 0), beat)
            p.box(0, 0, 6, 46, "accent")
            p.text(34, 1, t, BODY)
            out.append(p)
        out += [visual_piece(v, beat) for v in rows]
    return out


def lay_out(plan, paragraphs, brand_name):
    """Pages, each a list of (top, piece). A part that runs over starts the next page with its name again."""
    ends = {b: (r[0]["start_s"], r[-1]["end_s"]) for b, r in parts_of(plan)}
    pages = [[]]
    y = TOP

    def turn(part=None):
        nonlocal y
        pages.append([])
        y = TOP
        if part:
            put(part_header(part, ends[part][0], ends[part][1]))

    def put(piece):
        nonlocal y
        pages[-1].append((y, piece))
        y += piece.height

    for piece in overview(plan, brand_name):
        if y + piece.height > BOTTOM:
            turn()
        put(piece)
    turn()
    todo = part_pieces(plan, paragraphs)
    for n, piece in enumerate(todo):
        first = piece.keep > 0
        need = piece.height + sum(p.height for p in todo[n + 1:n + 1 + piece.keep] if p.part == piece.part)
        if pages[-1] and y + need > BOTTOM:
            turn(None if first else piece.part)
        elif first and pages[-1]:
            y += 34
        put(piece)
    if any(top + piece.height > BOTTOM + 24 for page in pages for top, piece in page):
        raise Stop("one part of the plan is too tall for a page", 1)
    return pages


def page_html(pieces, number, count, paint):
    body = "".join('<div style="top:%dpx">%s</div>' % (top, "".join(p.html)) for top, p in pieces)
    foot = Piece()
    foot.text(0, 0, "Plan only. Not a post.", SMALL, True, "muted")
    foot.text(WIDTH, 0, "Page %d of %d" % (number, count), SMALL, False, "muted", right=True)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Reel plan</title>'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            "<style>:root{%s;--font:system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif}"
            "html,body{margin:0;width:%dpx;height:%dpx;background:var(--bg);overflow:hidden}"
            "div{position:absolute;left:%dpx;width:%dpx}p,i,svg{position:absolute;margin:0;display:block}p{white-space:pre}</style></head>"
            '<body>%s<div style="top:1836px">%s</div></body></html>'
            % (";".join("--%s:%s" % kv for kv in paint.items()), W, H, LEFT, WIDTH, body, "".join(foot.html))).encode("utf-8")
