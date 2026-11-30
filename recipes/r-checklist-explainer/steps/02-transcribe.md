# Transcribe

Word timings for captions, through `b-audio`. The model file is one the person named. This step does not download one.

## You receive

- `prior/talking_head.mp4`
- The person names the whisper.cpp tool version and the model file path.

## You must produce

- `saves/words.json`: `[{"text","start","end"}]`.

## How

```bash
mkdir -p work saves
RECIPE_DIR=${RECIPE_DIR:?set RECIPE_DIR to the absolute path of this recipe folder}
BLOCKS_DIR="$(cd "$RECIPE_DIR/../../blocks" && pwd)" || exit 1
python3 "$BLOCKS_DIR/b-audio/scripts/transcribe.py" prior/talking_head.mp4 \
  --out saves/words.json --tool whisper-cpp --tool-version "$STT_VERSION" \
  --model "$STT_MODEL"
```

`$STT_VERSION` and `$STT_MODEL` are the machine's own values, set by the person. If the model sits outside the work folder, add `--allow-model-dir` with the directory they named. Read `../../blocks/b-audio/SKILL.md`. Exit 3 means the tool or the model is missing: tell the person. Do not switch tools. An empty word list is a failure.
