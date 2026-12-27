# Captions

Kinetic captions over the effected reel, through `b-reel-premium` and `b-hyperframes`. The accent and the caption ink come from `prior/palette.json` (`accent` and `fg`). The spoken words come from `prior/words.json`.

## You receive

- `prior/effects.mp4`, `prior/words.json`, `prior/palette.json`, `prior/beat_list.json`.
- The CTA text, if any, is `beat_list.json`'s `cta` field. It was read from `inputs/cta` in the plan step. Use it as the last caption phrase when it is present. Do not invent one.

## You must produce

- `saves/captions.mov`: transparent caption layer.
- `saves/polished.mp4`: the reel with captions and the grade.

## How

Read `../../blocks/b-reel-premium/SKILL.md` and `../../blocks/b-hyperframes/SKILL.md`.

Apply the Facts rule in `steps/_shared.md` to every line written here. Before you go on, check that every number, name, result, story or promise in the text can be pointed to in the footage, the brief, the brand's confirmed notes or a source page the brief names; if not, leave it out.

Write `work/premium/plan.json` yourself from `prior/words.json`. Set `brand.accent` and `brand.fg` to the `accent` and `fg` strings in `prior/palette.json`. Set `grade` to `clean-bright`. Group the spoken words in time order. The plan's caption words are copied from the transcript file by you into the JSON file. They are not placed in a shell command.

Then, from the workdir, with `BLOCK` = `"$BLOCKS_DIR/b-reel-premium"` and `HF` = `"$BLOCKS_DIR/b-hyperframes"`:

```bash
python3 "$HF/scripts/hf_install.py"
python3 "$HF/scripts/fetch_gsap.py" --outdir vendor
python3 "$BLOCK/scripts/check_plan.py" --plan work/premium/plan.json --reel prior/effects.mp4
python3 "$BLOCK/scripts/build_comp.py" --plan work/premium/plan.json --reel prior/effects.mp4 --cap-top 1180 --outdir work/premium/comp
python3 "$HF/scripts/hf_render.py" --comp work/premium/comp --out work/premium/captions.mov --format mov --quiet
python3 "$BLOCK/scripts/mux.py" --reel prior/effects.mp4 --captions-mov work/premium/captions.mov --plan work/premium/plan.json --out saves/polished.mp4
```

`--cap-top 1180` is the full-frame band from the block's README. The follow button sits as the last effect already burned into `effects.mp4`; keep caption words off that button by ending the caption groups before the last beat's start (`beat_list.json`).

Copy `work/premium/captions.mov` to `saves/captions.mov`.
