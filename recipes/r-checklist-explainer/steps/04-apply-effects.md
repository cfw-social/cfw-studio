# Apply the effects

Resolve the palette, build one fx recipe, and run it on the avatar video. The voice wav is laid back under the pictures.

## You receive

- `prior/talking_head.mp4`, `prior/voice_track.wav`, `prior/beat_list.json`.
- `brief.json` for the palette.
- Optional `inputs/matte/` holding one video, white where the person is, same timing as the avatar.

## You must produce

- `saves/effects.mp4`: 1080×1920, the ten effects on the avatar, voice present.
- `saves/palette.json`: the resolved palette.

## How

```bash
mkdir -p work saves
RECIPE_DIR=${RECIPE_DIR:?set RECIPE_DIR to the absolute path of this recipe folder}
EFFECTS_DIR="$(cd "$RECIPE_DIR/../../effects" && pwd)" || exit 1
python3 "$RECIPE_DIR/scripts/palette_resolve.py" --brief brief.json --out saves/palette.json
cp saves/palette.json work/palette.json
MATTE_ARGS=()
if [ -d inputs/matte ]; then
  python3 -c 'import os, shutil, sys
folder="inputs/matte"
for name in sorted(os.listdir(folder)):
    src=os.path.join(folder, name)
    if os.path.isfile(src) and not os.path.islink(src) and name.lower().endswith((".mp4",".mov")):
        shutil.copyfile(src, "work/matte.mp4"); sys.exit(0)
sys.exit(1)' && MATTE_ARGS=(--matte work/matte.mp4)
fi
python3 "$RECIPE_DIR/scripts/build_fx_recipe.py" \
  --src prior/talking_head.mp4 --voice prior/voice_track.wav \
  --beats prior/beat_list.json --palette work/palette.json \
  --out work/fx_recipe.json "${MATTE_ARGS[@]}"
PYTHONPATH="$EFFECTS_DIR" python3 -m fx recipe work/fx_recipe.json
cp work/effects.mp4 saves/effects.mp4
```

`clone_wall`, `limelight` and `backdrop_words` need a person matte. When `inputs/matte` is present, the recipe uses it and skips segmentation. When it is absent, `python -m fx recipe` builds the matte with the ensemble backend. That needs the segmentation weights from `effects/scripts/download_models.sh`, which are not in the repository. If those weights are not installed, stop and ask for `matte` rather than guessing a colour key.

`limelight` is the effect. The old fx name `spotlight` still runs it, and this template does not use that name. The reel recipes `r-reels-spotlight` and `r-reels-spotlight-heygen` are unrelated and keep their names.

Colours in `work/fx_recipe.json` are the resolved palette object. Effect params name roles (`glow`, and the glass and list colours the effects already default to). `glass_widgets` receives `ui_scale` from the beat plan (default 1.0). Do not put a hex colour or a line of copy on the command line.
