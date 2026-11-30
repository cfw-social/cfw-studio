# Final checks

Run `b-qa-gate` on the polished reel. Deliver only when the mechanical checks pass.

## You receive

- `prior/polished.mp4`

## You must produce

- `saves/final_video.mp4`
- `saves/scorecard.json`

## How

```bash
mkdir -p work saves
RECIPE_DIR=${RECIPE_DIR:?set RECIPE_DIR to the absolute path of this recipe folder}
BLOCKS_DIR="$(cd "$RECIPE_DIR/../../blocks" && pwd)" || exit 1
cp prior/polished.mp4 saves/final_video.mp4
python3 "$BLOCKS_DIR/b-qa-gate/check.py" --kind reel \
  --spec "$RECIPE_DIR/acceptance.json" --input saves/final_video.mp4 --out saves/scorecard.json
```

Read `../../blocks/b-qa-gate/SKILL.md`. Exit 0 passes. Exit 4 means the measurements passed and the perceptual rows still need a look. Exit 1 means do not deliver. A check kind the block does not know is a failure.

The perceptual rows ask whether the ten beats are visible in order, the limelight word is readable, the neon word glows, and the end card shows the follow button with the supplied end-card text and CTA. Answer them from frames. Do not change the spec to skip one.
