# Narrate the script

Make the narration video: the brand's avatar reading our script (one paid HeyGen render), or the person's own clip. Then write the narration's words with their times. Read `_shared.md` first.

## You receive

- `prior/breakdown.json`, `prior/script.md`, `prior/shape.json` and `prior/remake_plan.json` from steps 1 and 2.
- `inputs/presenter/presenter.md`: `yes` or `no` (absent: `yes`). `inputs/presenter_clip/`: optionally one video of the person's own, speaking our script, with their voice. When it is there, HeyGen is not used and nothing is paid.
- `inputs/avatar_id/avatar_id.md` and `inputs/voice_id/voice_id.md`: the brand's own HeyGen ids, needed only when there is no clip. The template ships none; never invent or reuse one.
- `brief.json`: the brand's palette when known. The bot may set `BG` to a six-digit hex colour for the avatar's solid background. Default `#14181F`.
- The brand's HeyGen key, supplied with the order's private input (see "Provider key" in `_shared.md`), when there is no clip.
- Environment set by the bot: `WHISPER_VERSION`, `WHISPER_MODEL` (a path to the model file) and optionally `WHISPER_MODEL_DIR`, `WHISPER_BIN`, as in step 1.
- Optionally `saves/render_record.json` from an earlier attempt in this folder (see below).

## You must produce

- `saves/narration.mp4`: the narration at 1080x1920, 30 fps, about -14 LUFS, AAC stereo 48 kHz, a key frame every second.
- `saves/narration_words.json`: our narration's words with start and end times (`b-audio`'s format).
- `saves/render_record.json`: HeyGen's render record (a video id and status, no key), so a rerun never pays twice. Only when HeyGen was used.

When `presenter` is `no`, the narration's picture is not shown in the reel; only its voice is. The same file is still saved.

## People and likeness

The script text is uploaded to HeyGen; its retention policy was not checked. HeyGen renders the brand's avatar and voice. Use only an avatar and voice of a person who agreed, supplied by the brand. A clip the person supplies must be of themselves, or of someone who agreed. This recipe builds no likeness from the reference reel or from anyone else.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
HG="$BLOCKS_DIR/b-heygen/scripts/render.py"
[ -f "$HG" ] || { echo "the b-heygen render.py is missing under BLOCKS_DIR"; exit 1; }
[ -f "$RS/make_base_reel.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-audio/scripts/transcribe.py" ] || { echo "b-audio is missing under BLOCKS_DIR"; exit 1; }
for f in prior/breakdown.json prior/script.md prior/shape.json; do
  [ -s "$f" ] || { echo "$f is missing or empty"; exit 1; }
done
command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1 || { echo "ffmpeg and ffprobe are needed"; exit 1; }
python3 "$RS/check_script_shape.py" --breakdown prior/breakdown.json --script prior/script.md --narration-out work/narration.txt --tolerance-from prior/shape.json
BG="${BG:-#14181F}"
CLIP="$(find inputs/presenter_clip -maxdepth 1 -type f 2>/dev/null | head -n 1)"
```

`--tolerance-from prior/shape.json` reads the word window step 1 recorded (15 percent in a normal run; wider only when the order has a presenter clip). No number is typed here. The shape check runs again so a changed script is checked again, and it writes `work/narration.txt`: the paragraphs joined into one line of plain text.

### 1. The person's own clip (no HeyGen)

Skip this and go to 2 when `CLIP` is empty.

```bash
if [ -n "$CLIP" ]; then
  python3 "$RS/make_base_reel.py" --avatar "$CLIP" --out saves/narration.mp4 --pad-color "$BG"
fi
```

### 2. Fill the key variable, then narrate (one paid render, never repeated)

Only when there is no clip. The key never appears in command text. The bot's tool supplies it on standard input of this shell, one line from the order's private input. It is read silently into an unexported shell variable, then used only as a prefix on the one render command below. Do not echo it, do not export it, do not turn on shell tracing, do not write it to a file.

```bash
IFS= read -rs ORDER_KEY
```

The same shell must run this block and the next one. A shell variable that is not exported is not inherited by the programs the shell starts, which is what you want.

`b-heygen` creates the video once, polls until it is done, and downloads it. The ids are checked by the block (letters, digits, `-`, `_`).

```bash
if [ -z "$CLIP" ]; then
  for f in inputs/avatar_id/avatar_id.md inputs/voice_id/voice_id.md; do
    [ -s "$f" ] || { echo "$f is missing: HeyGen needs the avatar and voice ids when there is no clip"; exit 1; }
  done
  AVATAR_ID="$(tr -d '[:space:]' < inputs/avatar_id/avatar_id.md)"
  VOICE_ID="$(tr -d '[:space:]' < inputs/voice_id/voice_id.md)"
  # a record from an earlier attempt is put back first, so a rerun resumes that render instead of paying again
  [ ! -s saves/render_record.json ] || [ -e work/avatar.mp4.render.json ] || cp saves/render_record.json work/avatar.mp4.render.json
  RC=0
  HEYGEN_API_KEY="${ORDER_KEY:-}" python3 "$HG" --script work/narration.txt --avatar-id "$AVATAR_ID" --voice-id "$VOICE_ID" \
    --out work/avatar.mp4 --aspect-ratio 9:16 --resolution 1080p --background "$BG" > work/heygen.log 2>&1 || RC=$?
  # keep the render record right away, whether the call worked or not
  [ ! -s work/avatar.mp4.render.json ] || cp work/avatar.mp4.render.json saves/render_record.json
  tail -2 work/heygen.log
  [ "$RC" -eq 0 ] || exit 1
  python3 "$RS/make_base_reel.py" --avatar work/avatar.mp4 --out saves/narration.mp4 --pad-color "$BG"
fi
```

Exit 3 from the render means no key: tell the person HeyGen is not connected, and stop. Exit 1 on a failed render or a timeout: report it and stop. A rerun with the same `--out` resumes the first render and is not charged again; keep `saves/render_record.json` with the order. Delete it only when the person wants a new, separately charged render (for example with `--speed` changed because the narration came out too long or too short).

### 3. The narration's words

Caption timing comes from our own narration, never from the reference. The script's longer words go to `b-audio` as a short word list (`--hint-file`, at most 30 words) so names and product words are spelled right. Keep it a word list: a hint made of whole sentences stopped whisper.cpp after four words.

```bash
ASR=(--tool whisper-cpp --tool-version "${WHISPER_VERSION:?set WHISPER_VERSION}" --model "${WHISPER_MODEL:?set WHISPER_MODEL to the path of the model file}")
[ -z "${WHISPER_BIN:-}" ] || ASR+=(--tool-bin "$WHISPER_BIN")
[ -z "${WHISPER_MODEL_DIR:-}" ] || ASR+=(--allow-model-dir "$WHISPER_MODEL_DIR")
python3 "$RS/check_script_shape.py" --breakdown prior/breakdown.json --script prior/script.md --hint-out work/hint.txt --tolerance-from prior/shape.json
python3 "$BLOCKS_DIR/b-audio/scripts/transcribe.py" saves/narration.mp4 --out saves/narration_words.json --hint-file work/hint.txt "${ASR[@]}"
ffprobe -v error -protocol_whitelist file -show_entries format=duration -of csv=p=0 saves/narration.mp4
```

**Check the times.** Open `saves/narration_words.json` and look at the `start` of the last twenty words. whisper.cpp 1.8.4 with a hint list once gave the last 14 words one and the same start time (the sample run), which makes every caption cue and beat start after that point wrong. When more than five words in a row share a start time, run `transcribe.py` again without `--hint-file`: the times come out right, and a name in the hint list may be misheard (a label name may still be one of our script's words, see step 4). `verify_outputs.py` refuses a words file with such a run.

The printed length matters: the reel will be this long, and the plan's length is only a guide. If it is more than 30 percent away from the plan's `duration_s`, say so now; the usual fix is a new narration at a different `--speed` (a new paid render, so ask first).

Done when `saves/narration.mp4` and `saves/narration_words.json` exist. Check that the narration has a picture and a sound track and is not silent; `make_base_reel.py` refuses a silent one.
