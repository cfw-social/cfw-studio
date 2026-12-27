# Plan our version

Write a visual-by-visual plan for our own reel that follows the reference's breakdown, then check it. Read `_shared.md` first.

This step has no reference material. It works from step 1's saves alone.

## You receive

- `prior/breakdown.json`: the only description of the reference you use here.
- `prior/script.md`: our script, written and checked in step 1.
- `inputs/topic/topic.md`: what our reel is about. `inputs/cta/cta.md`: the closing line, when given. `inputs/presenter/presenter.md`: `yes` or `no`, whether our version has a presenter on camera (when the file is absent, `yes`).
- `brief.json`: the brand's name and voice.

There is no `ref/` folder and no transcript. You never need them.

## You must produce

- `saves/remake_plan.json`, `saves/plan.md`, `saves/scene_plan.json`: written by `check_plan.py` once every check passes.
- `saves/captures.json` (and `saves/captures/*.png`): the receipt of the optional page capture, written by `capture_pages.py`. It is always written; with no pages it says `none`.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
[ -f "$RS/check_plan.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-broll-sync/scripts/validate-scene-plan.js" ] || { echo "b-broll-sync is missing under BLOCKS_DIR"; exit 1; }
[ -d "$RECIPE_DIR/../../effects" ] || { echo "the effects folder is missing next to the recipes folder"; exit 1; }
[ -s prior/breakdown.json ] || { echo "prior/breakdown.json is missing; run step 1 first"; exit 1; }
[ -s prior/script.md ] || { echo "prior/script.md is missing; run step 1 first"; exit 1; }
```

### 1. Write the plan

Apply the Facts rule in `steps/_shared.md` to every line written here. This covers the caption words and any card text.

Write `work/remake_plan.json` with your file-writing tool. Read the beat table, the item pattern and the shot labels in `prior/breakdown.json`. One visual for each reference shot type in each beat, timed to the reference's beats.

```json
{
  "plan_version": 1,
  "mirrors": {"breakdown_shot_count": 6, "breakdown_duration_s": 30.0},
  "duration_s": 30.0,
  "presenter": "yes",
  "pages": [{"id": "V02", "url": "https://example.com/tool"}],
  "visuals": [
    {"id": "V01", "start_s": 0.0, "end_s": 5.0, "mirrors_beat": "hook", "shot_type": "split_presenter_media",
     "media_source": "own_footage", "effect": null, "label": null,
     "caption_cues": [{"t": 1.0, "words": ["free", "effects"], "pill": "free"}]},
    {"id": "V02", "start_s": 5.0, "end_s": 10.0, "mirrors_beat": "item_1", "shot_type": "media_only",
     "media_source": "effect_sample", "effect": "e-stamp", "label": {"ordinal": "One", "name_words": 2},
     "caption_cues": []}
  ]
}
```

Rules:

- `mirrors` is copied from `prior/breakdown.json` (`video.shot_count`, `video.duration_s`) and must match.
- `duration_s` is within 15 percent of the reference's length. `presenter` is the input's value: `check_plan.py` compares it with `inputs/presenter/presenter.md`.
- The visuals cover 0 to `duration_s` with no gap and no overlap (0.02 s slack). The beat labels of the visuals are exactly the beat labels of the breakdown, in the same order, each beat in one run. For every beat, our length (first visual start to last visual end) is within 25 percent of the reference beat's length (40 percent for `hook` and `close`). When the reference item had 3 or more shots, our item has at least 2 visuals.
- `shot_type` uses the same labels as the breakdown. With `presenter` `no`, use neither `split_presenter_media` nor `fullframe_presenter`: put a card, a drawing or a screen in their place. `media_source` is one of `own_footage` (only when `presenter` is `yes`), `screen_capture`, `graphic_card`, `effect_sample`, `illustration`, `stock_licensed`, `none`. Choose what the brand can really supply.
- `effect` is `null` or the id of a folder under `$RECIPE_DIR/../../effects/` (list it with `ls "$RECIPE_DIR/../../effects"`). Each effect folder holds `SKILL.md`, `PREVIEW.md` and `effect.yaml`: read those to see what it does. Use one where a graphic shot calls for it.
- `label` is `null` or `{"ordinal": "One" to "Ten", "name_words": 1 to 4}`: the number badge and how many words the item's name has. Do not write the item's name.
- `caption_cues` has up to four cues per visual: `t` inside the visual, 1 to 3 caption `words` drawn from **our own script** (`prior/script.md`), and `pill` (one of those words, or `null`) for the stressed word.
- `pages` is optional: public web pages the plan wants as pictures (a page card, a proof screen). Each is `{"id", "url"}`: `id` is a visual id of this plan (`V02`) or a short slug (lower case letters, digits and hyphens, up to 41 characters), `url` is a plain `https://` address (no login part, no spaces, up to 300 characters), at most 12 pages. Name only pages you opened and checked are real. Leave the list out, or empty, when no visual needs a page.
- No other key. There is no free-text field: a `notes` key is refused.

### 2. Check the plan

```bash
python3 "$RS/check_plan.py" --blocks-dir "$BLOCKS_DIR" --effects-dir "$RECIPE_DIR/../../effects"
```

It lists everything that fails, so fix all of it before the next run: the plan against the breakdown (beats, lengths, duration, effect ids), its `presenter` against the person's answer, and every caption word against `prior/script.md`. The script's shape and its overlap with the reference were already checked in step 1, where the transcript still existed. After three failed rounds, stop and tell the person; do not weaken a check.

It builds the readable plan and the scene plan in `work/` first. The scene plan follows the scene plan format of `$BLOCKS_DIR/b-broll-sync/SCENE-PLAN.md`: one scene per visual, a `graphic` scene with a headline made from the caption words (or `ITEM <ordinal>`), an `avatar` scene for own footage, and your `media_source` carried in an extra key. A graphic scene shorter than 1 s is merged into the scene before it. If node is installed, `b-broll-sync`'s `validate-scene-plan.js` checks it; without node a note says so. Only when everything passes does it write the three saves, so a failed run leaves `saves/` with nothing new.

### 3. Capture the pages (optional)

```bash
python3 "$RS/capture_pages.py" --blocks-dir "$BLOCKS_DIR"
```

When the plan names pages, this runs the block `b-page-capture` (`$BLOCKS_DIR/b-page-capture/scripts/capture.py`) once for every page, in headless Chrome, and saves a tall picture of each page in `saves/captures/` (the block takes lower case ids only, so the picture of page `V02` is `v02.png`; the receipt keeps `V02` and the real file name). The receipt `saves/captures.json` says which pages were captured. **A capture that fails is a warning, not a failure of the step**: the receipt says `partial` or `failed` and names the reason, and the step is still done. Tell the person which pages did not come out. The script exits 3 only when the block itself is missing, and 1 when the plan's `pages` list is not valid. With no pages it captures nothing, opens no browser and writes the receipt with status `none`. A page capture is a copy of a public page: use it as media only as the page's own terms allow.

Done when `check_plan.py` printed `CHECK PLAN: PASS`, `saves/remake_plan.json`, `saves/plan.md` and `saves/scene_plan.json` exist, and `capture_pages.py` printed a `CAPTURE:` line (any status) and wrote `saves/captures.json`.
