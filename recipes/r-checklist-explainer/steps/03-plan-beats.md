# Plan the beats

Split the avatar's duration across the ten effects, in the fixed order. Copy is read from input files.

## You receive

- `prior/duration.json` with `{"duration": N}`.
- `prior` does not include the narration. Copy `work/narration.txt` forward if you are in a fresh workdir, or leave the file from step 0 when the folder is shared.
- Optional text, as `inputs/<id>/<id>.txt` or `.md`: `checklist` (one item per line), `word`, `end_card`, `cta`, `comment` and `app` (the owner on the first line, the project name on the second). `checklist.json`, `cta.json` and `app.json` work too, in the shapes `steps/_shared.md` gives.

## You must produce

- `saves/beat_list.json`. `effects` is the ten names in order. The last beat is `follow_button`. `limelight` has `bg_blur` and a word. `backdrop_words` has `"glow": "glow"`.

## How

```bash
mkdir -p work saves
RECIPE_DIR=${RECIPE_DIR:?set RECIPE_DIR to the absolute path of this recipe folder}
DUR=$(python3 -c 'import json; print(json.load(open("prior/duration.json"))["duration"])')
python3 "$RECIPE_DIR/scripts/plan_beats.py" --duration "$DUR" --out saves/beat_list.json
```

The duration is a number from the probe file. The script reads the copy files itself. If it exits 1 because there is no limelight word, write `needs_input.json` for `word` and stop. Do not invent a word.

Apply the Facts rule in `steps/_shared.md` to every line written here. The checklist items, word and end card come from the order's input files, never from you.

The order, which the script will not change, is:

1. `e-progress-list` (`progress_list`)
2. `e-glass-widgets` (`glass_widgets`)
3. `e-comment-sheet` (`comment_sheet`)
4. `e-app-card` (`app_card`)
5. `e-studio-split` (`studio_split`)
6. `e-clone-wall` (`clone_wall`) — needs a person matte
7. `e-limelight` (`limelight`) — a word and `bg_blur`
8. `e-editor-timeline` (`editor_timeline`)
9. `e-backdrop-words` (`backdrop_words`) — neon `glow` role
10. `e-follow-button` (`follow_button`) — the end card
