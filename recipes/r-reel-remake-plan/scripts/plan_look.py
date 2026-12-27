"""How a storyboard page looks: its colours, from the brand, and the tiny drawing beside each visual. Standard library only."""
import re

DEFAULT_COLOURS = ("#0F172A", "#F1F5F9", "#F97316")


def rgb(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, share):
    """`share` of colour b laid over colour a."""
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * share) for x, y in zip(rgb(a), rgb(b)))


def contrast(a, b):
    def light(colour):
        part = [v / 255 / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb(colour)]
        return 0.2126 * part[0] + 0.7152 * part[1] + 0.0722 * part[2]
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def colours(brand):
    """The page's colours from the brand's palette. No background or text colour, or a pair that is hard to read, gives the plain dark set."""
    given = brand.get("palette") if isinstance(brand.get("palette"), dict) else {}

    def pick(*keys):
        for k in keys:
            v = given.get(k)
            if isinstance(v, str) and re.fullmatch(r"#?[0-9A-Fa-f]{6}", v):
                return "#" + v.lstrip("#").upper()
        return None
    bg, fg, accent = pick("bg", "background"), pick("fg", "text"), pick("accent", "primary")
    readable = None not in (bg, fg) and contrast(bg, fg) >= 4.5
    while readable and sum(v * share for v, share in zip(rgb(bg), (0.299, 0.587, 0.114))) < 22:
        bg = mix(bg, fg, 0.02)                            # b-qa-gate takes a page that is almost black for a failed one
    if not readable or contrast(bg, fg) < 4.5:
        bg, fg, accent = DEFAULT_COLOURS[0], DEFAULT_COLOURS[1], accent or DEFAULT_COLOURS[2]
    if accent is None or contrast(accent, bg) < 1.6:
        accent = fg                                       # no accent, or one nobody can see on this background
    card = mix(bg, fg, 0.07)
    if contrast(fg, card) < 4.5:
        card = bg
    muted = mix(bg, fg, 0.72)
    if contrast(muted, card) < 4.5:
        muted = fg
    line = mix(bg, fg, 0.2)
    bar, track = next(p for p in ((accent, line), (accent, bg), (fg, line), (fg, bg)) if contrast(*p) >= 3)    # the last pair is 4.5 or more
    on_accent = max(("#000000", "#FFFFFF"), key=lambda c: contrast(c, accent))
    return {"bg": bg, "fg": fg, "accent": accent, "card": card, "muted": muted, "line": line, "bar": bar, "track": track,
            "soft": mix(card, accent, 0.3), "onaccent": on_accent}


def sketch(v):
    """A tiny drawing of the frame: who or what is where. Shapes only, no text."""
    def person(cx, cy, s):
        return ('<circle cx="%g" cy="%g" r="%g" fill="var(--fg)"/><path d="M%g %g a%g %g 0 0 1 %g 0 z" fill="var(--fg)"/>'
                % (cx, cy - s * 0.55, s * 0.42, cx - s, cy + s, s, s * 0.95, 2 * s))

    def media(y, h):
        mid = y + h / 2
        kind = v["media_source"]
        out = '<rect x="7" y="%g" width="67" height="%g" rx="6" fill="var(--soft)"/>' % (y, h)
        if kind == "screen_capture":
            out += '<rect x="7" y="%g" width="67" height="9" rx="4" fill="var(--accent)"/>' % y
            out += "".join('<rect x="16" y="%g" width="%g" height="4" rx="2" fill="var(--fg)"/>' % (mid - 6 + 10 * n, w) for n, w in enumerate((48, 36, 42)))
        elif kind == "graphic_card":
            out += "".join('<rect x="%g" y="%g" width="%g" height="7" rx="3" fill="var(--fg)"/>' % (40.5 - w / 2, mid - 11 + 14 * n, w) for n, w in enumerate((46, 30)))
        elif kind == "effect_sample":
            out += '<path d="M40.5 %g l5 13 13 5 -13 5 -5 13 -5 -13 -13 -5 13 -5 z" fill="var(--accent)"/>' % (mid - 18)
        elif kind == "illustration":
            out += '<circle cx="54" cy="%g" r="7" fill="var(--accent)"/><path d="M12 %g l18 -26 14 17 8 -9 16 18 z" fill="var(--fg)"/>' % (mid - 14, mid + 17)
        elif kind == "stock_licensed":
            out += '<path d="M32 %g v28 l22 -14 z" fill="var(--accent)"/>' % (mid - 14)
        elif kind == "own_footage":
            out += person(40.5, mid, 17)
        return out
    shot = v["shot_type"]
    if shot == "split_presenter_media":
        body = media(7, 62) + '<rect x="7" y="75" width="67" height="62" rx="6" fill="var(--line)"/>' + person(40.5, 113, 20)
    elif shot == "fullframe_presenter":
        body = '<rect x="7" y="7" width="67" height="130" rx="6" fill="var(--line)"/>' + person(40.5, 100, 28)
    elif shot == "title_card_over_media":
        body = media(7, 130) + '<rect x="14" y="26" width="53" height="14" rx="4" fill="var(--fg)"/>'
    else:
        body = media(7, 130)
    return ('<svg style="left:20px;top:16px" width="81" height="144" viewBox="0 0 81 144"><rect x="1" y="1" width="79" height="142" '
            'rx="11" fill="var(--bg)" stroke="var(--line)" stroke-width="2"/>%s</svg>' % body)
