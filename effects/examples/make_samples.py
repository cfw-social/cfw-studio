"""Render a short sample of every effect on the synthetic mannequin clip (safe to commit: no real people).
Writes examples/samples/<effect>.mp4 (360x640) and examples/samples/_grid.mp4.
Usage: python examples/make_samples.py [--palette PRESET|JSON] [--out-dir REL] [effect ...]
--out-dir is relative to effects/. The default palette is neutral-mono and the default folder is examples/samples.
A named effect list skips the overview grid."""
import json, math, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); EFFECTS = os.path.dirname(HERE); sys.path.insert(0, EFFECTS)
import fx

CLIP = os.path.join(HERE, "assets", "synthetic_mannequin.mp4"); OUT = os.path.join(HERE, "samples")
palette = "neutral-mono"
argv = sys.argv[1:]
while argv and argv[0].startswith("--"):
    flag = argv.pop(0)
    if flag == "--palette":
        raw = argv.pop(0)
        palette = json.loads(raw) if raw.startswith("{") else raw
    elif flag == "--out-dir":
        rel = argv.pop(0)
        OUT = rel if os.path.isabs(rel) else os.path.join(EFFECTS, rel)
    else:
        raise SystemExit("unknown option %s" % flag)
if not os.path.exists(CLIP): subprocess.run([sys.executable, os.path.join(HERE, "make_synthetic_clip.py")], check=True)
P = {  # sample params per effect (an effect that is not listed uses its defaults)
    "backdrop_words": {"words": [{"text": "FOCUS", "at": 0.1}, {"text": "REPEAT", "at": 1.2, "color": "secondary"}], "y": 0.45},
    "glass_card": {"title": "One tip", "body": "Keep one idea per card."},
    "countdown_behind": {"start_value": 3, "end_value": 0, "y": 0.3},
    "stamp": {"text": "DONE", "at": 0.5},
    "giant_captions": {"text": "SAY IT BIG"},
    "chat_window": {"title": "Group chat", "messages": [{"text": "check this out", "at": 0.5, "mine": True}, {"text": "nice!", "at": 1.4}]},
    "tier_list": {"items": [{"label": "idea one", "tier": 1}, {"label": "idea two", "tier": 2}], "drop_at": 0.8},
    "profile_wall": {"count_to": 12500, "count_label": "views"},
    "receipt_scroll": {"title": "TODAY", "items": [["warm-up", "5 min"], ["drills", "10 min"], ["cool-down", "3 min"]], "total": ["TOTAL", "18 min"], "speed": 900},
    "colour_collage": {"blocks": [{"text": "PLAN", "color": "accent", "pos": [0.32, 0.2], "angle": -6}, {"text": "DO", "color": "hot", "pos": [0.68, 0.35], "angle": 5}, {"text": "REVIEW", "color": "bg", "pos": [0.42, 0.8], "angle": -3}]},
    "key_rain": {"letters": "SAMPLE", "count": 18, "spawn": 1.0},
    "digital_zoom": {"steps": [[0, 1.0], [0.8, 1.8], [1.6, 2.6]]},
    "pullback": {"at": 0.2, "dur": 0.7, "caption": "your caption here"},
    "redact": {"rects": [[0.6, 0.12, 0.35, 0.12]], "mode": "pixelate"},
    "label": {"text": "LABEL", "index": 1},
    "editor_timeline": {"headline": "Cut in code", "headline_accent": "code"},
    "progress_list": {"items": ["/plan", "/record", "/cut", "/caption", "/post"], "steps": [0.2, 0.8, 1.4, 2.0], "title": "Steps", "subtitle": "one at a time"},
    "clone_wall": {"word": "24", "word_y": 0.62},
    "app_card": {"owner": "my-team", "name": "launch-plan", "button": "Open", "tagline": "Everything for the launch in one place.", "zoom_at": 1.4},
    "comment_sheet": {"comments": [{"user": "sam", "text": "Love this!"}], "comment": "Thank you!", "type_at": 0.5, "type_dur": 0.9},
    "studio_split": {"tabs": ["Clips", "Sound", "Captions"], "click_at": 1.2},
    "follow_button": {"tap_at": 1.2},
    "command_window": {"name": "punch", "type_at": 0.3, "type_dur": 1.0, "done": ["glass-cards"], "ui_scale": 1.3},
    "shot_index": {"footer": "More to come", "footer_chip_at": 1.6},
}
SKIP = {"grid_collage"}
names = argv or [n for n in fx.list_effects() if n not in SKIP]
seg = {"backend": "chroma", "chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key", "temporal_sigma": 0.8}
os.makedirs(OUT, exist_ok=True); tmpd = tempfile.mkdtemp()
for n in names:
    r = {"out": os.path.join(tmpd, n + ".mp4"), "size": [1080, 1920], "fps": 30, "palette": palette, "seg": seg,
         "segments": [{"src": CLIP, "in": 0.5, "dur": 2.5, "effects": [{"name": n, "params": P.get(n, {})}]}]}
    fx.run_recipe(r, log=lambda *a, **k: None)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", r["out"], "-vf", "scale=360:640", "-c:v", "libx264", "-crf", "30",
                    "-preset", "slow", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", os.path.join(OUT, n + ".mp4")], check=True)
    print("sample", n)
if not argv:
    cols = 5 if len(names) <= 30 else math.ceil(math.sqrt(len(names))); rows = -(-len(names) // cols)   # 5 columns up to 30 samples, then a square grid (8 x 8 for 59) so every tile keeps 9:16
    allc = [{"src": os.path.join(OUT, n + ".mp4"), "dur": 2.5} for n in names]
    r = {"out": os.path.join(tmpd, "_grid.mp4"), "size": [1080, 1920], "fps": 30, "palette": "neutral-mono", "seg": seg,
         "segments": [{"src": CLIP, "dur": 3.0, "effects": [{"name": "grid_collage", "params": {"clips": allc, "cols": cols, "rows": rows, "title": "fx samples", "labels": names}}]}]}
    fx.run_recipe(r, log=lambda *a, **k: None)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", r["out"], "-vf", "scale=540:960", "-c:v", "libx264", "-crf", "28", "-pix_fmt", "yuv420p",
                    "-an", "-movflags", "+faststart", os.path.join(OUT, "_grid.mp4")], check=True)
    print("sample grid")
