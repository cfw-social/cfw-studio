# Plan our version, then capture its pages

Write a visual-by-visual plan for our own reel that follows the reference's breakdown, check it, then take a picture of every web page the plan shows. Read `_shared.md` first.

This step has no reference material. It works from step 1's saves alone.

## You receive

- `prior/breakdown.json`: the only description of the reference you use here.
- `prior/script.md`: our script, written and checked in step 1.
- `inputs/topic/topic.md`: what our reel is about. `inputs/cta/cta.md`: the closing line, when given. `inputs/presenter/presenter.md`: `yes` or `no`, whether our version has a presenter on camera (when the file is absent, `yes`). `inputs/pages/pages.md`: web addresses the person already knows and wants used, when given.
- `brief.json`: the brand's name and voice.

## You must produce

- `saves/remake_plan.json` and `saves/plan.md`: written by `check_plan.py` once every check passes.
- `saves/captures.json` and `saves/captures/*.png`: the receipt and the pictures, written by `capture_pages.py`. The receipt is always written; with no pages it says `none`.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
[ -f "$RS/check_plan.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -d "$RECIPE_DIR/../../effects" ] || { echo "the effects folder is missing next to the recipes folder"; exit 1; }
[ -s prior/breakdown.json ] || { echo "prior/breakdown.json is missing; run step 1 first"; exit 1; }
[ -s prior/script.md ] || { echo "prior/script.md is missing; run step 1 first"; exit 1; }
```

### 1. Find and open the pages

Decide which visuals show a web page (a page card). The reel is about our own topic, so the pages are ours too: pages the person named in `inputs/pages/pages.md`, or pages you find that really show what the script says. **Open every page yourself, with your browser tool, before you name it.** Check that it loads, that it is public (no login), that it shows what the script says at that moment, and that it is not an error page. A page you did not open is not named. If you find no page for a visual, change that visual to `fullframe_presenter` or drop the beat's page card; never invent an address.

### 2. Write the plan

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
    {"id": "V01", "start_s": 0.0, "end_s": 5.0, "mirrors_beat": "hook", "shot_type": "fullframe_presenter",
     "media_source": "own_footage", "effect": null, "label": null,
     "caption_cues": [{"t": 1.0, "words": ["free", "tools"], "pill": "free"}]},
    {"id": "V02", "start_s": 5.0, "end_s": 10.0, "mirrors_beat": "item_1", "shot_type": "split_presenter_media",
     "media_source": "screen_capture", "effect": "e-page-scroll", "label": null,
     "caption_cues": []}
  ]
}
```

The rules of the plan recipe all hold: `mirrors` copied from the breakdown, `duration_s` within 15 percent of the reference, the visuals cover 0 to `duration_s` with no gap, the beats in the reference's order and lengths, `caption_cues` of one to three words from **our own script** with a `pill`, `label` `null` or `{"ordinal": "One" to "Ten", "name_words": 1 to 4}`, no other key and no free-text field. `effect` is `null` or a folder under `$RECIPE_DIR/../../effects/`; `e-page-scroll` is the effect a page card follows.

This recipe builds the reel itself, so it adds rules (`check_plan.py` enforces them, naming the visual):

| `shot_type` | What is built | Needs |
|---|---|---|
| `fullframe_presenter` | the presenter fills the frame, captions in white | `presenter` yes |
| `split_presenter_media` | a page card above the presenter card | `presenter` yes, and a page with the visual's id |
| `media_only` | a page card alone; a `label` adds a "No. N" pill and the item's name | a page with the visual's id |
| `illustration_only` | a 5 by 5 grid of names | step 4 writes the names (they must be words of the narration) |

No other `shot_type` is built (`text_card`, `title_card_over_media`, `other` are refused). A label goes on a `media_only` visual. `pages` is a list of `{"id", "url"}`, at most 12: the `id` is the id of the page-card visual (`V02`), the `url` is a plain `https://` address (no login part, no spaces, up to 300 characters). Every page named like a visual must belong to a page card, and every page card needs its page.

### 3. Check the plan

```bash
python3 "$RS/check_plan.py" --effects-dir "$RECIPE_DIR/../../effects"
```

It lists everything that fails, so fix all of it before the next run. The script's shape and its overlap with the reference were already checked in step 1. After three failed rounds, stop and tell the person; do not weaken a check. Only when everything passes does it write `saves/remake_plan.json` and `saves/plan.md`.

### 4. Capture the pages

```bash
CAP=(--blocks-dir "$BLOCKS_DIR")
[ "${LOCAL_PAGES:-}" != yes ] || CAP+=(--allow-host 127.0.0.1)   # only for pages the person serves on this computer
python3 "$RS/capture_pages.py" "${CAP[@]}"
```

`LOCAL_PAGES=yes` is set by the bot only when the pages are `http://127.0.0.1:PORT` pages the person serves on their own computer (the sample run does this, with made-up pages). Public pages are https and need no flag; the block refuses any other plain http page.

When the plan names pages, this runs the block `b-page-capture` once for every page, in headless Chrome, and saves a tall picture of each page in `saves/captures/`. **A capture that fails is a warning, not a failure of the step**: the receipt says `partial` or `failed` and names the reason. But a page card without its picture cannot be built, so tell the person which pages did not come out and, before step 4, capture them again or change those visuals. With no pages it captures nothing, opens no browser and writes the receipt with status `none`. A capture is a copy of a public page: use it as media only as the page's own terms allow.

Chrome saves a picture even when a page shows an error, a login wall or a cookie banner. **Open every picture** (a tall picture: look at slices of it, for example `ffmpeg -nostdin -v error -y -protocol_whitelist file -i saves/captures/v02.png -vf crop=iw:ih/4:0:0 work/look.png` for the top quarter) and check it shows the page you meant. If it does not, take the page out of the plan, check the plan again and capture again.

Done when `check_plan.py` printed `CHECK PLAN: PASS`, `saves/remake_plan.json` and `saves/plan.md` exist, and `capture_pages.py` printed a `CAPTURE:` line and wrote `saves/captures.json`.
