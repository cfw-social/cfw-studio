# Final checks and delivery

Check every save, run the quality gate on the reel, answer the looks and deliver the final file. Read `_shared.md` first.

This step has no reference material either. It reads the earlier saves from `prior/`.

## You receive

- Every earlier save in `prior/`: `breakdown.json`, `breakdown_report.md`, `script.md`, `overlap.json`, `shape.json`, `cleanup.json`, `remake_plan.json`, `plan.md`, `captures.json`, `narration.mp4`, `narration_words.json`, `reel.mp4`, `comp_receipt.json` (and `render_record.json` when HeyGen was used).

## You must produce

- `saves/verify.json`: the check of every save, one row per check.
- `saves/final.mp4`: the finished reel. Written only for a finalized PASS of the gate, for exactly the checked file.
- `saves/qa_report.json`: the final scorecard.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
QG="$BLOCKS_DIR/b-qa-gate/check.py"
for f in "$RS/verify_outputs.py" "$RS/make_spec.py" "$RS/verify_final.py" "$QG"; do
  [ -f "$f" ] || { echo "missing under the recipe or blocks folder: $f"; exit 1; }
done
for f in prior/breakdown.json prior/remake_plan.json prior/script.md prior/reel.mp4 prior/narration.mp4; do
  [ -s "$f" ] || { echo "$f is missing or empty; run the earlier steps first"; exit 1; }
done
command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1 || { echo "ffmpeg and ffprobe are needed"; exit 1; }
```

### 1. Verify every save

```bash
python3 "$RS/verify_outputs.py" --out saves/verify.json --effects-dir "$RECIPE_DIR/../../effects"
```

It checks that every save exists and is not empty, that both schemas pass (the plan against the breakdown and the script, and this recipe's rules), that the script still has the reference's shape (the word window is read from `prior/shape.json`; a window above 15 percent is accepted only when that receipt says the order had a presenter clip), that the overlap and clean-up receipts say PASS and the overlap limit is exactly 6 (the window and the limit it found are written into `verify.json`), that the capture receipt is one this recipe wrote (a failed capture is printed as a warning, never a FAIL), that the narration and the reel have a picture and a sound track at 1080x1920, that the reel is as long as the narration give or take one second, and that nothing of the reference remains. It must print PASS.

Also check by hand: every number, name, result, story or promise in the script, the captions and the cards can be pointed to in the footage, the brief, the brand's confirmed notes or a source page the brief names.

### 2. Run the quality gate

`make_spec.py` writes a version of `acceptance.json` for this order, with the duration window set to the narration's length, plus or minus one second. The gate then measures the reel.

```bash
python3 "$RS/make_spec.py" --narration prior/narration.mp4 --spec "$RECIPE_DIR/acceptance.json" --out work/acceptance.order.json
RC=0
python3 "$QG" --kind reel --spec work/acceptance.order.json --input prior/reel.mp4 --out work/scorecard.json || RC=$?
[ "$RC" -eq 0 ] || [ "$RC" -eq 4 ] || { echo "the quality gate failed; read the FAIL lines above"; exit 1; }
```

Exit 4 means every measured check passed and some looks are owed. Exit 1 is a real failure: fix the reel (a wrong length usually means a new build or a new narration), never the spec.

### 3. Answer the looks and record them

Open each frame listed under `frames` in `work/scorecard.json` and the reel itself, and answer every LOOK row with your own vision tool. Answer "no" if you did not really look or are unsure. The rows are: the presenter is visible in every split visual (a reel with no presenter answers "yes" only when no presenter card or presenter shot is there at all); the page cards are readable (the part of the page shown is sharp and says what the caption says); the captions never cover the face; nothing of the reference is in the picture or the words; the cover frame is clean. Write `work/answers.json`:

```json
{ "<check id>": { "answer": "yes", "note": "short reason" } }
```

```bash
python3 "$QG" --finalize work/scorecard.json --answers work/answers.json --out work/final-scorecard.json
```

Exit 1 is a final FAIL (a "no", or an answer missing) and stops the step. Fix the reel (step 4) and run this step again. Nothing is saved yet: the reel and the report are written only in the next command, and only for a finalized PASS.

### 4. Deliver

```bash
python3 "$RS/verify_final.py" --scorecard work/final-scorecard.json --input prior/reel.mp4 \
  --spec "$RECIPE_DIR/acceptance.json" --final saves/final.mp4 --report saves/qa_report.json
```

`verify_final.py` is the only thing that writes `saves/final.mp4` and `saves/qa_report.json`. It exits non-zero unless the scorecard is finalized, its verdict is PASS, every check in `acceptance.json` has a PASS row, and the checked file's sha-256 and size still match `prior/reel.mp4`. A failed check, a missing answer or a swapped file stops here with nothing saved.

The reference video the person supplied stays in `inputs/`. It is theirs: these steps never change, move or reuse it.

Done when `verify_outputs.py` printed `VERIFY: PASS` and `verify_final.py` printed `DELIVERY: PASS`.
