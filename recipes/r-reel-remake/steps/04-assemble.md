# Assemble the reel with HyperFrames

Turn the plan, the page pictures and the narration into one HyperFrames project and render it. One path only: `build_comp.mjs` writes the project, `b-hyperframes` renders it. Read `_shared.md` first.

```text
remake_plan.json + captures + narration_words.json + narration.mp4
        |
   build_comp.mjs --> comp/index.html + comp/compositions/V01.html ... (one file for each visual)
        |
   b-hyperframes (check, lint, validate, render) --> saves/reel.mp4
```

## You receive

- `prior/breakdown.json` (its `layout` places the cards), `prior/remake_plan.json`, `prior/captures.json` (and `prior/captures/*.png`), `prior/narration.mp4`, `prior/narration_words.json`, `prior/script.md`.
- `inputs/presenter/presenter.md`: `yes` or `no` (absent: `yes`).
- `brief.json`: the brand's palette when known. The look of the paper page is `work/theme.json`, which you write (sub-step 3): up to four keys, `accent`, `paper` and `ink` as six hex digits (defaults `4C7FEA`, `F3F2EE`, `14181F`) and `font`, the name of an installed font family (default `Helvetica Neue`). A font is third-party: name its licence in your report. The four values go in this file and are never put on a command line: `build_comp.mjs` reads the file and checks every value.

## You must produce

- `saves/reel.mp4`: the rendered reel, 1080x1920, 30 fps, with the narration as its sound, as long as the narration.
- `saves/comp_receipt.json`: what was built: ids, times and counts only.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p work saves comp-src
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
BH="$BLOCKS_DIR/b-hyperframes/scripts"
for f in "$RS/build_comp.mjs" "$RS/capture_pages.py" "$BH/hf_render.py" "$BH/hf_install.py" "$BH/fetch_gsap.py"; do
  [ -f "$f" ] || { echo "missing under the recipe or blocks folder: $f"; exit 1; }
done
for f in prior/breakdown.json prior/remake_plan.json prior/captures.json prior/narration.mp4 prior/narration_words.json; do
  [ -s "$f" ] || { echo "$f is missing or empty; run the earlier steps first"; exit 1; }
done
command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1 || { echo "ffmpeg and ffprobe are needed"; exit 1; }
command -v node >/dev/null 2>&1 || { echo "node 22 or newer is needed"; exit 1; }
PRESENTER=yes
[ ! -s inputs/presenter/presenter.md ] || PRESENTER="$(tr -d '[:space:]' < inputs/presenter/presenter.md)"
```

### 1. Install the renderer and the animation library

`b-hyperframes` installs HyperFrames and a pinned headless browser (about 88 MB) inside the work folder, and fetches the pinned animation library. See its README for the hosts it contacts at setup. Exit 3 from `hf_install.py` means Node 22 or newer, npm, ffmpeg or ffprobe is missing: tell the person and stop. Do not try another renderer.

```bash
python3 "$BH/hf_install.py"
python3 "$BH/fetch_gsap.py" --outdir vendor
```

### 2. Get the page pictures

Step 2 saved a picture of every page. If they came with the order, use them. If not, capture the pages again here (one Chrome run for each page).

```bash
if [ -d prior/captures ]; then
  CAPS=prior/captures.json
  CAPDIR=prior/captures
else
  CAP=(--blocks-dir "$BLOCKS_DIR" --plan prior/remake_plan.json --outdir work/captures --receipt work/captures.json --stage work/pages.json)
  [ "${LOCAL_PAGES:-}" != yes ] || CAP+=(--allow-host 127.0.0.1)   # as in step 2: only for pages on this computer
  python3 "$RS/capture_pages.py" "${CAP[@]}"
  CAPS=work/captures.json
  CAPDIR=work/captures
fi
```

### 3. Look at the pictures, then write the looks

Apply the Facts rule in `steps/_shared.md` to every line written here. Label and name text uses only words the narration says.

Open each page picture (look at slices of the tall picture, as in step 2) and decide, for every page card, which part of the page the viewer should see. Write `work/looks.json` with your file-writing tool: one entry for each page-card visual, all optional:

```json
{
  "V02": {"from_y": 0.04, "to_y": 0.09, "zoom": [1.0, 1.08],
          "highlight": {"x": 0.12, "y": 0.10, "w": 0.30, "h": 0.01, "cue": 0, "at": 0.0}},
  "V03": {"label_name": "Giant captions"}
}
```

- `from_y` and `to_y` are fractions of the picture's height (0 to under 1) that pass the card's top edge at the start and at the end. Default 0.02 to 0.08. `zoom` goes from 1 to at most 2; default 1.0 to 1.08. A window that scrolls past the bottom of the picture is refused.
- `highlight` is an accent box over a line of the page, drawn left to right in 0.6 s when caption cue number `cue` of that visual starts (plus `at` seconds). `x`, `y`, `w`, `h` are fractions of the picture. Measure them from the picture.
- `label_name` is the item's name on a label card. When absent, the first `name_words` words the narration says at the start of the visual are used. Every word must be a word of the narration.

**When a beat of the narration does not start where the stretched plan starts it.** The plan's times are the reference's, stretched by the narration's length over the plan's length. That is right only if every beat of the narration is as long, in proportion, as the reference's beat. A recording that was made before the plan (a presenter clip with its own pace) is never that even. A recording made after the script can be a second out too: a voice speaks some paragraphs faster than others. Look at `prior/narration_words.json`: the second at which the narration starts each beat after the hook (the first word of "Number one", of "Number two", of the close). Compare it with the plan's beat start times multiplied by `DUR` and divided by the plan's `duration_s`. If any beat is more than half a second out, one even stretch would show the wrong card for that long. Then write `work/beat_starts.json` with the narration's own times, for example `{"item_1": 7.88, "item_2": 18.16, "close": 56.64}`. Leave the file out when every beat is within half a second.

**A landscape presenter clip.** `make_base_reel.py` pads a 16:9 clip into a strip in the middle of the 9:16 frame. The presenter card then shows mostly black unless it is aimed at the strip, and a full-frame visual shows two black bars. Look at a card frame and a full-frame frame of the first render; for a landscape clip set `PRES_FOCUS_Y=50` and `FULL_ZOOM=3.2` before the build (the zoom is 1920 divided by the strip's height, 608: it fills the frame and cuts the sides, so check the person is still in the middle). Leave both unset for a portrait avatar (HeyGen).

Then write `work/theme.json` with your file-writing tool, only when the brand's colours or font are known (leave it out for the defaults): `{"accent": "4C7FEA", "paper": "F3F2EE", "ink": "14181F", "font": "Helvetica Neue"}`, every key optional. `build_comp.mjs` refuses any other key, a colour that is not six hex digits and a font name that is not a plain family name (letters, digits, spaces, dots, dashes and underscores, up to 40 characters).

When the plan has an `illustration_only` visual, write `work/names.json`: `{"V05": ["name-one", "name-two"]}`, up to 25 names, each a word of the narration (letters, digits, hyphens).

### 4. Build the project

The narration's sound is taken from the narration video.

The presenter card has a 2 px accent border and no selection handles. On a finished video the eight small squares look like an editing mistake, so they are off. Set `PRES_HANDLES=yes` only when the person asks for them. Leave it unset for none; any value that is set goes straight to `--presenter-handles`, which accepts only `yes` or `no` and refuses anything else.

```bash
DUR="$(ffprobe -v error -protocol_whitelist file -show_entries format=duration -of csv=p=0 prior/narration.mp4)"
DUR="$(printf '%.2f' "$DUR")"
ffmpeg -nostdin -v error -y -protocol_whitelist file -i prior/narration.mp4 -vn -ac 2 -ar 48000 comp-src/narration.wav
ARGS=(--plan prior/remake_plan.json --words prior/narration_words.json --audio comp-src/narration.wav --duration "$DUR"
      --outdir comp --gsap vendor/gsap.min.js --captures "$CAPS" --captures-dir "$CAPDIR" --layout prior/breakdown.json
      --receipt saves/comp_receipt.json)
if [ "$PRESENTER" = yes ]; then ARGS+=(--video prior/narration.mp4); fi
if [ -s work/looks.json ]; then ARGS+=(--looks work/looks.json); fi
if [ -n "${PRES_FOCUS_Y:-}" ]; then ARGS+=(--presenter-focus-y "$PRES_FOCUS_Y"); fi
if [ -n "${FULL_ZOOM:-}" ]; then ARGS+=(--fullframe-zoom "$FULL_ZOOM"); fi
if [ -n "${PRES_HANDLES:-}" ]; then ARGS+=(--presenter-handles "$PRES_HANDLES"); fi
if [ -s work/names.json ]; then ARGS+=(--names work/names.json); fi
if [ -s work/beat_starts.json ]; then ARGS+=(--beat-starts work/beat_starts.json); fi
[ ! -s prior/script.md ] || ARGS+=(--script prior/script.md)
if [ -s work/theme.json ]; then ARGS+=(--theme work/theme.json); fi
node "$RS/build_comp.mjs" "${ARGS[@]}"
```

`build_comp.mjs` deletes and writes `comp/` again, so it refuses an `--outdir` that is the work folder, `prior`, `saves`, `inputs`, `ref`, or a folder that holds files it did not build (an empty folder, or its own earlier build, which carries a `.build_comp.json` marker, is fine). It stretches the plan's times onto the narration, so the visuals cover it exactly. It moves every caption cue onto the moment the narration says its words, and writes one file for each visual. It refuses, with the visual named, a page card with no picture, a scroll window that does not fit, a presenter visual when there is no presenter video, and a name that is not a word of the narration or of our script (the script's words count because a speech tool can mishear a name, for example Claude as "cloud"). Fix the cause and run it again; do not change the plan to dodge a refusal without checking it again with `check_plan.py`.

### 5. Render it

Rendering goes only through `b-hyperframes`. It refuses any page that loads from the network, then lints, validates and renders with one worker. Always pass `--quiet`. The renderer prints warnings; an error, or a non-zero exit, stops the step. You may ignore three kinds of warning: contrast notes from validate (the captions sit over moving pictures), `overlapping_gsap_tweens` notes from lint, and a note that a composition file is large.

```bash
python3 "$BH/hf_render.py" --comp comp --out saves/reel.mp4 --quiet
ffprobe -v error -protocol_whitelist file -show_entries format=duration:stream=codec_type,width,height -of csv=p=0 saves/reel.mp4
```

Check the result: a picture and a sound track, 1080 by 1920, and a length within one second of the narration (`DUR`). Then look at frames: one for each visual, with ffmpeg (`-ss` a second into the visual, `-frames:v 1`), put under `work/qa/`. Look for a page card showing the wrong part of the page, a presenter card cut off at the bottom, and captions over the face. If something is wrong, change `work/looks.json` (or `work/theme.json`) and build and render again; the plan stays as checked.

The ffmpeg-only way (the effects `e-page-scroll` and `e-selected-card` and the `b-reel-premium` captions) is described in the README as an option that was not run. Do not mix the two ways in one reel.

Done when `saves/reel.mp4` and `saves/comp_receipt.json` exist and the result matches the checks above.
