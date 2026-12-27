# Generate the avatar video

Make the talking-head video with `b-heygen`. The narration, avatar id and voice id are parameters. This step has not been run against a real account.

**What leaves this machine.** The narration, the avatar id and the voice id go to the provider with the brand's key. The video is downloaded from the provider. One paid render per run. A rerun with the same output path resumes the render record.

## You receive

- `inputs/script/`: 50 to 150 words of plain prose.
- `inputs/avatar_id/` and `inputs/voice_id/`. Absent: the ids saved for the brand, `avatarId` and `voiceId` in `brief.json.brand.renderProfile.heygen` (or `brand.heygen`). The brand's ElevenLabs voice id in `inputs/voice_id/` counts as absent: HeyGen does not know it. This recipe ships no id. Never invent one.
- `brief.json`: optional `brand.palette`. The avatar background is that palette's background, otherwise navy-amber.

## You must produce

- `saves/talking_head.mp4`: the provider file, 9:16, with the avatar's voice. Not trimmed.
- `saves/avatar_render.json`: `video_id` and `status`. No key.

## How

```bash
mkdir -p work saves
RECIPE_DIR=${RECIPE_DIR:?set RECIPE_DIR to the absolute path of this recipe folder}
case "$RECIPE_DIR" in /*) ;; *) echo "RECIPE_DIR must be an absolute path"; exit 1 ;; esac
BLOCKS_DIR="$(cd "$RECIPE_DIR/../../blocks" && pwd)" || exit 1
python3 "$RECIPE_DIR/scripts/heygen_inputs.py"; RC=$?
[ "$RC" -eq 0 ] || { [ "$RC" -eq 3 ] && exit 0; exit 1; }
AVATAR_ID=$(python3 "$RECIPE_DIR/scripts/heygen_inputs.py" --get avatar_id)
VOICE_ID=$(python3 "$RECIPE_DIR/scripts/heygen_inputs.py" --get voice_id)
BACKGROUND=$(python3 "$RECIPE_DIR/scripts/heygen_inputs.py" --get background)
```

`heygen_inputs.py` checks the ids and writes `work/narration.txt` and `work/heygen.json`. A missing input writes `needs_input.json` and exits 3. Nothing is sent.

Fill the key without echo. Do not export it, print it or pass it as an argument:

```bash
read -rs BRAND_KEY
```

Then the one render command. The background value is the resolved palette colour from `work/heygen.json`, not a colour typed here:

```bash
HEYGEN_API_KEY="${BRAND_KEY:?HeyGen is not connected for this brand: no key}" \
  python3 "$BLOCKS_DIR/b-heygen/scripts/render.py" --script work/narration.txt \
  --avatar-id="$AVATAR_ID" --voice-id="$VOICE_ID" --out work/avatar.mp4 \
  --aspect-ratio 9:16 --resolution 1080p --background "$BACKGROUND"
```

| Exit | Meaning | Do |
|---|---|---|
| 0 | the video was written | copy it to `saves/talking_head.mp4` and the render record to `saves/avatar_render.json` |
| 3 | no key; nothing was sent | tell the person the provider is not connected; stop |
| 1 | the provider refused or the render failed | report the printed line and stop. Do not submit it again |
| 2 | bad usage | fix the call |

Read `../../blocks/b-heygen/SKILL.md` before the first run. The key reaches that script only as the environment variable of this one command, or on standard input with `--key-stdin` and `printf '%s\n' "$BRAND_KEY"`.
