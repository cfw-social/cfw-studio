# Check the image

Run `b-qa-gate` on the image, look at it, answer its look questions, and save the final file. An image that fails goes back to the making step. It is not delivered. `manifest.json` says how many times you may go back and check again: `maxCheckRetries`, 1 here.

## You receive

- `prior/image.png`: the image from the first step.
- `inputs/topic/topic.md` and `brief.json`: what the image was asked to say. The look `says_what_was_asked` needs both.
- `$RECIPE_DIR/acceptance.json`: what a good image must pass.
- `$BLOCKS_DIR/b-qa-gate/check.py`. Read `$BLOCKS_DIR/b-qa-gate/SKILL.md` first. It explains each exit code.

## You must produce

- `saves/final.png`: the image that passed.
- `saves/qa_report.json`: `{ "verdict": "PASS", "scores": { "<look id>": "PASS" }, "notes": [] }`.

## How

Run from the work folder, with paths as separate arguments. Never build the command from order text or brand text.

### 1. Run `b-qa-gate`

```bash
mkdir -p work saves
rc=0
python3 "$BLOCKS_DIR/b-qa-gate/check.py" --kind image --spec "$RECIPE_DIR/acceptance.json" \
  --input prior/image.png --out work/scorecard.json || rc=$?
case "$rc" in
  0|4) ;;                              # passed (4: looks are owed, next section)
  *) echo "the image failed the gate (exit $rc); see work/scorecard.json" >&2; exit 1;;
esac
```

Exit 1 blocks: fix the image in the making step. Exit 2 means the command was wrong and nothing was checked. Do not edit the spec or lower a number to pass.

A FAIL row named `tools` means a tool is missing on this computer. That is a blocker, not a fault in the image.

### 2. Look, answer, finalize

Open `prior/image.png` with your own vision tool. For each `LOOK` row in `work/scorecard.json`, answer `yes` or `no` with a short note in `work/answers.json`:

```json
{ "no_text_clipping": { "answer": "yes", "note": "all text is inside the card" },
  "says_what_was_asked": { "answer": "yes", "note": "it states the topic and nothing more" } }
```

Every `LOOK` row needs an answer. Answer `no` if you did not really look or are unsure. Then record the answers:

```bash
python3 "$BLOCKS_DIR/b-qa-gate/check.py" --finalize work/scorecard.json \
  --answers work/answers.json --out work/final-scorecard.json || exit 1
```

A missing answer or a `no` makes the image fail. A scorecard is a record, not proof. Never edit one by hand.

### 3. Write the saves

```bash
python3 - <<'PY'
import json, shutil
sc = json.load(open('work/final-scorecard.json'))
looks = [c for c in sc["checks"] if c["type"] == "perceptual"]
qa = {"verdict": sc["verdict"],
      "scores": {c["id"]: c["status"] for c in looks},
      "notes": [c["note"] for c in looks if c.get("note")]}
assert qa["verdict"] == "PASS" and all(v == "PASS" for v in qa["scores"].values()), "the image did not pass"
shutil.copy("prior/image.png", "saves/final.png")
json.dump(qa, open('saves/qa_report.json', 'w'), indent=1)
PY
```

## If you cannot proceed

This step has no `canAsk`. Never write `needs_input.json` here. An image that fails `b-qa-gate` or a look is a failure: exit non-zero with one plain line that names the defect, so the making step can fix it.

## Checks

- `qa_pass`: `saves/qa_report.json` has `verdict` `PASS` and every score is `PASS`.
