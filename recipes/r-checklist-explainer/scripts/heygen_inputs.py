#!/usr/bin/env python3
"""Check the avatar step's inputs before anything is sent to the provider. Standard library only.

  python3 heygen_inputs.py
  python3 heygen_inputs.py --get avatar_id|voice_id|background

The narration is written to work/narration.txt. The avatar id and voice id must match
[A-Za-z0-9_-]{1,128}. This recipe ships neither id. The HeyGen background is the resolved
palette bg (navy-amber unless the brief carries a brand palette). Exit 0 ready, 1 unreadable,
3 needs_input.json was written.
"""
import glob
import json
import os
import re
import sys

from palette_resolve import resolve

ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def text_input(name):
    path = os.path.join("inputs", name, name + ".json")
    if os.path.isfile(path) and not os.path.islink(path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return str(data.get("text") or "").strip() if isinstance(data, dict) else ""
    folder = os.path.join("inputs", name)
    if not os.path.isdir(folder):
        return ""
    for entry in sorted(os.listdir(folder)):
        p = os.path.join(folder, entry)
        if p.endswith((".txt", ".md")) and os.path.isfile(p) and not os.path.islink(p):
            with open(p, encoding="utf-8") as fh:
                return fh.read().strip()
    return ""


def ask(input_id, reason):
    with open("needs_input.json", "w", encoding="utf-8") as fh:
        json.dump({"inputId": input_id, "reason": reason, "count": 1}, fh)
    print("asked for %s" % input_id)
    return 3


def get(key):
    try:
        with open("work/heygen.json", encoding="utf-8") as fh:
            print(json.load(fh)[key])
    except (OSError, ValueError, KeyError):
        sys.stderr.write("heygen_inputs.py: FAILED - work/heygen.json has no %s\n" % key)
        return 1
    return 0


def brand_id(brand, key, provider="heygen"):
    """An id saved for the brand. CFW's order holds it in brand.renderProfile."""
    profile = brand.get("renderProfile")
    for place in (profile if isinstance(profile, dict) else {}, brand):
        ids = place.get(provider)
        value = ids.get(key) if isinstance(ids, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def heygen_voice(brand, typed):
    """CFW can fill voice_id with the brand's ElevenLabs voice. HeyGen does not know that id."""
    return "" if typed == brand_id(brand, "voiceId", "elevenlabs") else typed


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--get"] and len(argv) == 2:
        return get(argv[1])
    if argv:
        sys.stderr.write("usage: heygen_inputs.py [--get KEY]\n")
        return 1
    try:
        brief = {}
        if os.path.isfile("brief.json"):
            with open("brief.json", encoding="utf-8") as fh:
                brief = json.load(fh)
        brand = brief.get("brand") if isinstance(brief, dict) and isinstance(brief.get("brand"), dict) else {}
        script = text_input("script")
        avatar = text_input("avatar_id") or brand_id(brand, "avatarId")
        voice = heygen_voice(brand, text_input("voice_id")) or brand_id(brand, "voiceId")
        colours = resolve(brief)
    except (OSError, ValueError) as exc:
        sys.stderr.write("heygen_inputs.py: FAILED - %s\n" % exc)
        return 1
    if not script:
        return ask("script", "Please provide the narration script for the avatar to read.")
    words = len(script.split())
    if not 50 <= words <= 150 or len(script) > 5000:
        return ask("script", "The script needs about 50 to 150 words for a 20 to 60 second reel.")
    if not avatar:
        return ask("avatar_id", "Please provide the HeyGen avatar id to use.")
    if not voice:
        return ask("voice_id", "Please provide the HeyGen voice id to use. An ElevenLabs voice id does not work here.")
    for name, value in (("avatar_id", avatar), ("voice_id", voice)):
        if not ID.fullmatch(value):
            return ask(name, "That id may use only letters, digits, hyphens and underscores, up to 128 characters.")
    os.makedirs("work", exist_ok=True)
    with open("work/narration.txt", "w", encoding="utf-8") as fh:
        fh.write(script + "\n")
    with open("work/heygen.json", "w", encoding="utf-8") as fh:
        json.dump({"avatar_id": avatar, "voice_id": voice, "background": colours["bg"]}, fh)
    print("inputs OK: %d words, background %s" % (words, colours["bg"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
