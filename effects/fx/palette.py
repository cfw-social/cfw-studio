"""Palette loading. A palette is a JSON object of named colours plus role aliases.

Precedence when an effect draws:
  1. The palette passed in the call (preset name, path, JSON, or dict).
  2. A brand palette in that value: ``{bg, fg, accent}`` or ``{primary, secondary, accent}``
     (also ``background`` / ``text`` / ``highlight``). Mapped onto fx roles.
  3. The navy-amber default for every role still missing. ``DEFAULT_PRESET`` is ``navy-amber``.

A swatch named like a role (``ink``, ``muted``, ``bg``...) fills that role unless the same object sets the role itself,
by ``roles``, a brand key or a top-level role key. A top-level ``text`` or ``ink`` is a brand foreground key, not a role key, and a light
``bg`` with no ``fg`` sets text and ink to navy even over a swatch of that name. Explicit ``roles`` in the same object win over a brand key of the same name. Preset names
(``navy-amber``, ``neutral-mono``) load ``presets/<name>.json`` and then fill any missing role
from navy-amber.

Brand shapes:
  {bg, fg, accent}              bg -> background, panel; fg -> text (and paper when it is light,
                                ink when it is dark); accent -> accent, punch, glow, highlight.
  {primary, secondary, accent}  accent -> accent, punch, glow, highlight. secondary -> secondary
                                and note. primary is the brand colour: it fills accent/punch/glow
                                only when accent is absent. It is not the text colour.
  captions_v2                   {primary, punch, outline} still maps primary to text, because that
                                primary is the caption fill, not a brand colour. This shape has
                                punch or outline and no bg/fg/accent/secondary.

Effects ask for colours by role, swatch name, ``#hex``, or ``(r, g, b)``.
"""
import json, os

PRESETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
DEFAULT_PRESET = os.environ.get("FX_PALETTE", "navy-amber")

_SKIP = {"name", "swatches", "roles", "description"}
_BG_KEYS = ("bg", "background", "canvas", "surface")
_FG_KEYS = ("fg", "text", "foreground", "ink")
_ACCENT_KEYS = ("accent", "highlight")
_CAPTION_KEYS = ("punch", "outline")

def list_presets():
    return sorted(f[:-5] for f in os.listdir(PRESETS) if f.endswith(".json")) if os.path.isdir(PRESETS) else []

# Built-in fallback (identical to presets/navy-amber.json) so the package works without the presets folder.
DEFAULT_PALETTE = {
    "name": "navy-amber",
    "swatches": {"navy": "#0C1842", "periwinkle": "#6962EE", "offwhite": "#FDFDFC",
                 "amber": "#FDA107", "redorange": "#F44C2D",
                 "mist": "#9A96AD", "hairline": "#D9D3C7", "cream": "#E4DDD0", "confirm": "#1F9D6A",
                 "lift": "#24356E"},
    "roles": {"bg": "navy", "outline": "navy", "text": "offwhite", "paper": "offwhite",
              "accent": "amber", "punch": "amber", "glow": "amber", "highlight": "accent",
              "secondary": "periwinkle", "note": "periwinkle", "hot": "redorange", "split": "redorange",
              "ink": "navy", "muted": "mist", "line": "hairline", "chrome": "cream", "panel": "bg", "field": "lift", "ok": "confirm",
              "track1": "secondary", "track2": "accent", "track3": "hot", "track4": "muted"},
}

def _norm_hex(v):
    """Return #RRGGBB uppercase, or None when v is not a hex colour."""
    if not isinstance(v, str):
        return None
    h = v.strip().lstrip("#")
    if len(h) == 3 and all(c in "0123456789abcdefABCDEF" for c in h):
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
        return None
    return "#" + h.upper()

def _hex(h):
    h = h.strip().lstrip("#")
    if len(h) == 3: h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def _luma(h):
    r, g, b = _hex(h)
    return 0.299 * r + 0.587 * g + 0.114 * b

def _first(flat, keys):
    for k in keys:
        if k in flat:
            return flat[k]
    return None

def _convert(src):
    """Return (role overrides, source keys consumed). Empty when src is not a flat palette."""
    if not isinstance(src, dict):
        return {}, set()
    flat = {}
    for k, v in src.items():
        if k in _SKIP:
            continue
        h = _norm_hex(v)
        if h:
            flat[k] = h
    if not flat:
        return {}, set()
    brandish = any(k in flat for k in _BG_KEYS + _FG_KEYS + _ACCENT_KEYS + ("secondary",))
    if "primary" in flat and any(k in flat for k in _CAPTION_KEYS) and not brandish:
        roles = {"text": flat["primary"]}
        consumed = {"primary"}
        for k, v in flat.items():
            if k == "primary":
                continue
            if k in DEFAULT_PALETTE["roles"]:
                roles[k] = v
                consumed.add(k)
        return roles, consumed
    roles = {}
    consumed = set()
    bg = _first(flat, _BG_KEYS)
    fg = _first(flat, _FG_KEYS)
    accent = _first(flat, _ACCENT_KEYS)
    primary = flat.get("primary")
    secondary = flat.get("secondary")
    for k in _BG_KEYS + _FG_KEYS + _ACCENT_KEYS + ("primary", "secondary"):
        if k in flat:
            consumed.add(k)
    if bg:
        roles["bg"] = bg
        roles["panel"] = bg
        if _luma(bg) < 160:
            roles["outline"] = bg
        elif not fg:
            # A light canvas with the default off-white text would disappear. Use navy ink.
            ink = DEFAULT_PALETTE["swatches"]["navy"]
            roles["text"] = ink
            roles["ink"] = ink
    if fg:
        roles["text"] = fg
        if _luma(fg) >= 160:
            roles["paper"] = fg
        elif _luma(fg) <= 80:
            roles["ink"] = fg
    if secondary:
        roles["secondary"] = secondary
        roles["note"] = secondary
    chosen = accent or primary
    if chosen:
        roles["accent"] = chosen
        roles["punch"] = chosen
        roles["glow"] = chosen
        roles["highlight"] = chosen
    return roles, consumed

def brand_to_roles(src):
    """Map a brand or caption palette onto fx role overrides.

    Missing roles are not filled here. ``load_palette`` merges the result onto navy-amber.
    Returns {} for a preset-style object that only has ``swatches`` / ``roles``.
    """
    roles, _consumed = _convert(src)
    return roles

def load_palette(src=None):
    """src: None (default preset) | preset name (presets/<name>.json) | path to JSON | dict | JSON string.
    Returns normalised dict {name, swatches, roles}."""
    pal = {"name": DEFAULT_PALETTE["name"], "swatches": dict(DEFAULT_PALETTE["swatches"]), "roles": dict(DEFAULT_PALETTE["roles"])}
    if src is None:
        src = DEFAULT_PRESET
        if not os.path.exists(os.path.join(PRESETS, src + ".json")): return pal
    if isinstance(src, str):
        preset = os.path.join(PRESETS, src + ".json")
        if os.path.exists(preset): src = json.load(open(preset))
        elif os.path.exists(src): src = json.load(open(src))
        else: src = json.loads(src)
    if not isinstance(src, dict):
        raise TypeError("palette must be a preset name, path, JSON object, or dict")
    if "name" in src: pal["name"] = src["name"]
    for k, v in (src.get("swatches") or {}).items():
        pal["swatches"][k] = v
        if k in pal["roles"] and _norm_hex(v): pal["roles"][k] = _norm_hex(v)   # a swatch named like a role fills it; the steps below still win
    inferred, consumed = _convert(src)
    for k, v in inferred.items(): pal["roles"][k] = v
    explicit = src.get("roles") or {}
    for k, v in explicit.items(): pal["roles"][k] = v
    for k, v in src.items():
        if k in _SKIP or k in consumed or not isinstance(v, str): continue
        h = _norm_hex(v)
        if not h: continue
        if k in pal["roles"] and k not in explicit:
            pal["roles"][k] = h
        elif k not in pal["roles"]:
            pal["swatches"][k] = h
    return pal

def color(pal, key, alpha=None):
    """Resolve role / swatch / '#hex' / (r,g,b) to an RGB (or RGBA) tuple of ints."""
    if isinstance(key, (tuple, list)): rgb = tuple(int(x) for x in key[:3])
    else:
        k = key
        seen = []
        for _ in range(6):
            if isinstance(k, str) and k.startswith("#"): break
            if k in seen: break
            seen.append(k)
            role = pal["roles"].get(k)
            if role is not None and role != k:
                k = role
            elif k in pal["swatches"]:
                k = pal["swatches"][k]
            else:
                break
        if not (isinstance(k, str) and k.startswith("#")): raise KeyError(f"unknown colour {key!r}")
        rgb = _hex(k)
    return rgb + (int(alpha),) if alpha is not None else rgb

def role_hex(pal, key):
    """Resolve a role to ``#RRGGBB`` uppercase."""
    return "#%02X%02X%02X" % color(pal, key)

def colorf(pal, key):
    import numpy as np
    return np.array(color(pal, key), np.float32) / 255.0
