# Final checks

Check every save of the earlier steps. Read `_shared.md` first.

This step has no reference material either. It reads the earlier saves from `prior/`.

## You receive

- `prior/breakdown.json`, `prior/breakdown_report.md`, `prior/script.md`, `prior/overlap.json`, `prior/shape.json`, `prior/cleanup.json` (from step 1), `prior/remake_plan.json`, `prior/plan.md`, `prior/scene_plan.json`, `prior/captures.json` (from step 2), and `prior/pages.json` with `prior/page_1.png` to `prior/page_N.png` (from step 3). N is `count` in `prior/pages.json`.

## You must produce

- `saves/verify.json`: the final check, with one row per check.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
[ -f "$RS/verify_outputs.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-broll-sync/scripts/validate-scene-plan.js" ] || { echo "b-broll-sync is missing under BLOCKS_DIR"; exit 1; }
for f in breakdown.json remake_plan.json script.md scene_plan.json overlap.json shape.json cleanup.json captures.json pages.json page_1.png; do
  [ -s "prior/$f" ] || { echo "prior/$f is missing or empty; run the earlier steps first"; exit 1; }
done
```

### Verify every save

```bash
python3 "$RS/verify_outputs.py" --out saves/verify.json --blocks-dir "$BLOCKS_DIR" --effects-dir "$RECIPE_DIR/../../effects"
```

It checks that every save exists and is not empty, that both schemas pass (the plan against the breakdown and the script), that the script still has the reference's shape (the word window is read from `prior/shape.json`, and a window above 15 percent is a FAIL), that the overlap receipt's limit is exactly 6, that the capture receipt is one this recipe wrote (a failed capture is printed as a warning, never a FAIL), that the pages are the pictures step 3 drew from this very plan and script and show every beat and every visual once, that `prior/` holds no other `page_N.png`, that the overlap and clean-up receipts say PASS, and that nothing of the reference remains here. It builds the script's words again from `prior/script.md` and, when node is installed, runs `b-broll-sync`'s `validate-scene-plan.js` on `prior/scene_plan.json`. A refusal from the validator is a FAIL. Without node, it prints a note and writes `skipped` in `verify.json`: that check never passes in silence.

When step 3 was run again, start this step in a fresh folder, or take every older `page_N.png` out of `prior/` before you copy the new pages in. A page that `prior/pages.json` does not list is a FAIL.

Also check by hand: every number, name, result, story or promise in the script and in the plan's text can be pointed to in the brief, the brand's confirmed notes or a source page the brief names.

The reference video the person supplied stays in `inputs/`. It is theirs: these steps never change, move or reuse it.

### Hand it in

The result is `prior/page_1.png` to `prior/page_N.png`, in that order, where N is `count` in `prior/pages.json`. Send only those, with no captions: a plan has none. In the message, say in one or two sentences what the person films and what the bot makes (the shoot list and the build list in `prior/plan.md`). Say that this is a plan and not a post, and that no video was made. When the order was not a test order, add that they should not approve it for posting. If node was missing, say the scene plan was not checked.

Done when `verify_outputs.py` printed PASS and the pages are handed in.
