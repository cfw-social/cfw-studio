# Draw the plan as pages

Turn the finished plan into pictures a person can read on a phone. Read `_shared.md` first.

This step has no reference material either. It draws only our own words and the plan's labels.

## You receive

- `prior/remake_plan.json`, `prior/plan.md` (from step 2), `prior/script.md` and `prior/breakdown.json` (from step 1).
- `brief.json`: the brand's name and colours (`brand.palette`: `bg` or `background`, `fg` or `text`, `accent` or `primary`, six hex digits each). When the background or the text colour is missing, or the pair is hard to read, the pages use a plain dark set with the brand's accent.

## You must produce

- `saves/page_1.png` to `saves/page_N.png`: 2 to 12 pages, 1080x1920. Page 1 is the overview: the length, the parts, what the person films and what the bot makes. The next pages show each part: the words we say and one row for each visual.
- `saves/pages.json`: the list of pages, with each picture's size and hash and the visuals on it, and one hash of the plan and the script. Step 4 refuses pages that were drawn from an older plan or script.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
[ -f "$RS/draw_plan.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-page-capture/scripts/capture.py" ] || { echo "b-page-capture is missing under BLOCKS_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-qa-gate/check.py" ] || { echo "b-qa-gate is missing under BLOCKS_DIR"; exit 1; }
for f in remake_plan.json script.md breakdown.json; do
  [ -s "prior/$f" ] || { echo "prior/$f is missing or empty; run the earlier steps first"; exit 1; }
done
```

### 1. Draw the pages

```bash
python3 "$RS/draw_plan.py" --blocks-dir "$BLOCKS_DIR" --effects-dir "$RECIPE_DIR/../../effects"
```

It checks the plan again, lays out the pages and lets `b-page-capture` take one picture of each. The pages are served on this computer only (`127.0.0.1`), for as long as the pictures take. Nothing is saved before every page was drawn and checked. Exit 1 says why: a plan that needs more than 12 pages has too many short visuals, so join some in step 2. Exit 3 means Chrome or a block is missing: tell the person.

### 2. Measure every page

```bash
N=$(python3 -c "import json; print(json.load(open('saves/pages.json'))['count'])")
mkdir -p work/qa
for ((i = 1; i <= N; i++)); do
  rc=0
  python3 "$BLOCKS_DIR/b-qa-gate/check.py" --kind image --spec "$RECIPE_DIR/acceptance.json" \
    --input "saves/page_$i.png" --out "work/qa/page_$i.json" || rc=$?
  case "$rc" in
    0|4) ;;                              # passed (4: the looks are owed, below)
    *) echo "page $i failed the gate (exit $rc); see work/qa/page_$i.json"; exit 1 ;;
  esac
done
```

### 3. Look at every page

Open every `saves/page_N.png` with your own vision tool, next to `prior/plan.md`. Answer each `LOOK` row of `work/qa/page_N.json` in `work/qa/answers_N.json`, one file for each page. Answer "no" when you did not really look or are not sure.

```json
{ "all_words_readable": { "answer": "yes", "note": "" },
  "nothing_cut_off":    { "answer": "yes", "note": "" },
  "matches_the_plan":   { "answer": "yes", "note": "19 visuals, same times as plan.md" },
  "only_our_words":     { "answer": "yes", "note": "" } }
```

```bash
N=$(python3 -c "import json; print(json.load(open('saves/pages.json'))['count'])")
for ((i = 1; i <= N; i++)); do
  python3 "$BLOCKS_DIR/b-qa-gate/check.py" --finalize "work/qa/page_$i.json" \
    --answers "work/qa/answers_$i.json" --out "work/qa/final_$i.json" || { echo "page $i did not pass the looks"; exit 1; }
done
```

A "no" means the plan is wrong (fix it in step 2) or the drawing is (fix `scripts/plan_pages.py` in your own copy of this recipe). Then draw, measure and look again. Never edit a page, a scorecard or a limit by hand.

Done when `draw_plan.py` printed `PAGES`, and every page has a `work/qa/final_N.json` that says PASS.
