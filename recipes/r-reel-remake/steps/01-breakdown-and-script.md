# Break the reference down, then write our script

Take the reference file the person supplied, transcribe it, find its shots, look at three frames of every shot, write a breakdown of numbers and fixed labels, write a fresh script with the same shape, then delete everything made from the reference. Read `_shared.md` first.

This step runs in one work folder from start to finish. The transcript must exist for the answers and for the overlap check, and it must never become a save. The logical steps are numbered 1 to 6 below.

## You receive

- `inputs/reference_reel/`: exactly one video file (`.mp4 .mov .m4v .webm`), 10 to 120 s, with sound and speech.
- `inputs/topic/topic.md`: what our reel is about. `inputs/cta/cta.md`: the closing line, when given. `inputs/presenter/presenter.md`: used in step 2, not here.
- `brief.json`: the brand's name and voice.
- Environment set by the bot: `WHISPER_VERSION` (the installed whisper.cpp version, read from the package manager) and `WHISPER_MODEL`. `WHISPER_MODEL` is a **path** to a model file, for example `"$WHISPER_MODEL_DIR/ggml-base.en.bin"`. A bare file name fails with "model file not found". Optional: `WHISPER_MODEL_DIR` (the folder that holds the model) and `WHISPER_BIN` (explicit path to `whisper-cli`). No speech model is downloaded unless the person says yes (see `b-audio`).

## You must produce

- `saves/breakdown.json`: numbers and fixed labels only, one row per shot, with the beat table and the pattern.
- `saves/breakdown_report.md`: the layered report made from that JSON: card, overview, timeline, shots, layers and the script's word budget.
- `saves/script.md`: our new script, plain spoken text, one paragraph per beat.
- `saves/overlap.json`: `{check, limit, script_words, reference_words, longest_shared_run, verdict, runs}`. Numbers only. The limit must be 6: step 5 refuses any other.
- `saves/shape.json`: `{check, tolerance, words, allowed_min, allowed_max, presenter_clip, verdict}`. Numbers only. It records the word window the script was checked with. Steps 3 and 5 read it.
- `saves/cleanup.json`: `{check, verdict, items_removed}`.

## How

```bash
set -eu   # every command in this step stops the step if it fails
mkdir -p ref work saves
case "${RECIPE_DIR:-}:${BLOCKS_DIR:-}" in /*:/*) ;; *) echo "RECIPE_DIR and BLOCKS_DIR must be set to absolute paths"; exit 1 ;; esac
RS="$RECIPE_DIR/scripts"
BR="$BLOCKS_DIR/b-reel-breakdown/scripts"
[ -f "$RS/prepare_reference.py" ] || { echo "the recipe scripts are missing under RECIPE_DIR"; exit 1; }
[ -f "$BR/measure_shots.py" ] || { echo "b-reel-breakdown is missing under BLOCKS_DIR"; exit 1; }
[ -f "$BLOCKS_DIR/b-audio/scripts/transcribe.py" ] || { echo "b-audio is missing under BLOCKS_DIR"; exit 1; }
command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1 || { echo "ffmpeg and ffprobe are needed"; exit 1; }
```

### 1. Take in the reference and transcribe it

`prepare_reference.py` checks the file (a picture, a sound track, 10 to 120 s) and extracts `ref/audio.wav`. It never changes the file. `b-audio` then writes `ref/words.json` (words with start and end times) and `ref/words.meta.json`, which holds the full text and is deleted with the rest. Exit 3 from `b-audio` means the tool or model is missing: tell the person what to install and stop. Do not try another tool. Keep the model file outside the work folder (`WHISPER_MODEL_DIR`): a model inside the work folder is a large binary file, and the clean-up scan in sub-step 6 fails on any file it cannot read as text.

```bash
python3 "$RS/prepare_reference.py" --input-dir inputs/reference_reel --outdir ref
ASR=(--tool whisper-cpp --tool-version "${WHISPER_VERSION:?set WHISPER_VERSION}" --model "${WHISPER_MODEL:?set WHISPER_MODEL to the path of the model file}")
[ -z "${WHISPER_BIN:-}" ] || ASR+=(--tool-bin "$WHISPER_BIN")
[ -z "${WHISPER_MODEL_DIR:-}" ] || ASR+=(--allow-model-dir "$WHISPER_MODEL_DIR")
python3 "$BLOCKS_DIR/b-audio/scripts/transcribe.py" ref/audio.wav --out ref/words.json "${ASR[@]}"
```

Fewer than 15 words means the reel has no usable speech. Ask for another reference (`needs_input.json` for `reference_reel`).

### 2. Measure the shots

The breakdown scripts (steps 2 to 4) are the block `b-reel-breakdown`; read its `SKILL.md` and `README.md` for the full interface. The recipe calls them by path and imports nothing from the block.

```bash
python3 "$BR/measure_shots.py" --input-dir inputs/reference_reel --words ref/words.json --outdir work
```

It finds the hard cuts (scene change above 0.30) and the soft cuts (above 0.18, kept only when more than 0.4 s from a hard cut), and drops any cut that would leave a shot shorter than 0.25 s. For every shot it measures the motion, counts the spoken words and the share of the shot that is speech, and saves three frames: `work/frames/SNN_first.jpg` (0.05 s in), `SNN_mid.jpg` and `SNN_last.jpg` (0.15 s before the end, because the very last frame often shows the next shot). `work/storyboard.jpg` shows the middle frame of every shot, six to a row, so you can see the whole reel at once. `work/shots.json` holds numbers and frame paths only; it has no word of the transcript.

A cut threshold of 0.30 misses soft cuts such as a slow dissolve. You fix a missed cut in the answers (sub-step 3, `split_at_s`), never by editing `shots.json`.

### 3. Look at the frames and answer

```bash
python3 "$BR/make_looks.py"
```

`work/looks.json` lists every shot with its three frame paths, the questions, the allowed labels for each answer and a short list of rules. **Open every shot's three frames with your own vision**, one shot at a time, and write `work/shot_answers.json` with your file-writing tool, for EVERY shot:

```json
{
  "S01": {
    "shot_type": "split_presenter_media", "made_with": "motion_graphics", "confidence": 0.7,
    "camera_move": "static", "shot_size": "n/a", "presenter_visible": true, "media_kind": "app_screen",
    "on_screen_text": [{"role": "title", "words": 2, "highlight": true}, {"role": "label", "words": 3, "highlight": false}],
    "text_animates": true, "narrative_job": "grab_attention", "transition_in": "hard_cut", "flags": ["none"]
  },
  "S02": { "...": "the same twelve keys, for every shot id in work/shots.json" }
}
```

Rules for the answers:

- Answer from the frames you opened. If you cannot tell, use `unknown` or `n/a` and a confidence of 0.3. Never type a word you read on a frame; only count the words. `on_screen_text` is a list of at most four pieces, each `{role, words, highlight}` with `words` a number from 0 to 12.
- Confidence is from 0.0 to 0.9 in steps of 0.1. 1.0 is refused: a single-shot verdict is never certain.
- `camera_move`: compare the first and last frame. `text_animates` is true when the text changed or moved between them. `zoom_in_media` and `punch_in` may both be set.
- Which `media_kind`: `browser_page` when browser chrome (an address bar or tabs) is visible; `app_screen` for an app window with no browser chrome; `document` for a text page, a slide or a PDF.
- Which text `role`: `title` is the big headline; `label` is the small numbered line; `keyword_caption` is the one to three word spoken-word caption; `media_text` is text that sits inside the media itself.
- `made_with`: `screen_recording` is a moving recording of a screen; `screen_capture` is a still screenshot or a captured page. `shot_type` `title_card_over_media` is a big title over a picture or clip.
- Every key is required and every value must be on the allowed list in `work/looks.json`. Any other key or any text is refused.

**A missed cut.** When the first and last frame of a shot show different pictures, the measuring missed a cut. Put `missed_cut` in the shot's `flags` and add `"split_at_s"` to that shot's answer: a time in seconds, two decimals, inside the shot and at least 0.25 s from each end. Read the time off the storyboard and the frames; if you cannot place it within about 0.2 s, only flag it. `finalize_breakdown.py` turns that shot into two shots (ids numbered again), copies the motion numbers, counts the spoken words again for each half and takes `missed_cut` off both. To label the second half differently, add `"after_split": {"media_kind": "browser_page"}` with only the fields that change.

Then write `work/pattern_answers.json`: how the shots group into beats and what the pattern is. You may read `ref/words.json` here, to decide each shot's job and where the beats fall, but copy none of it anywhere. Do not open it again once you start the script in sub-step 5.

```json
{
  "beat_table": [
    {"beat": "hook", "shots": ["S01"], "job": "grab_attention"},
    {"beat": "item_1", "shots": ["S02", "S03"], "job": "add_information"},
    {"beat": "close", "shots": ["S04"], "job": "call_to_action"}
  ],
  "item_pattern": ["split_presenter_media", "media_only"],
  "fullframe_moments": ["S04"],
  "works_because": ["numbered_items", "proof_screens"]
}
```

Beats are `hook`, `item_1` to `item_9`, and `close`. A beat has a name, its shots and a job; no times. Its times are taken from its first and last shot. The beats must tile the shots: the first beat starts at `S01`, each beat's shots come right after the last beat's shots, in order, each shot is in exactly one beat, and the last beat ends at the last shot. A beat edge can therefore only sit on a shot edge, which is why a missed cut must be split. After a split, `S05` in the beat table means both halves, `S05.1` the first and `S05.2` the second. `item_pattern` is the order of shot types inside one item. `works_because` is one to five labels from the list in `work/looks.json`.

Optionally write `work/layout_answers.json` when the frames show a clear, repeated layout. Use boxes measured from the frames as shares of the frame, two decimals, `{x, y, w, h}` from 0 to 1. A card that runs off the frame is clipped at 1.0, and its `w` or `h` is made smaller to match. Allowed keys: `presenter_card`, `media_card_split`, `media_card_full`, `label_slot`, `caption_center_y` (`{split, media_only, fullframe}`), `background`, `font_style`, `palette` (up to six `#RRGGBB` colours). Skip any you cannot measure. If you make contact sheets or crops to look at, put them under `work/`: the clean-up deletes every image there.

### 4. Finalize the breakdown

```bash
python3 "$BR/finalize_breakdown.py"
```

It joins the measured numbers with your labels and checks the result before it writes anything. It refuses a missing shot, an unknown label, a confidence above 0.9, a beat that names an unknown shot, a shot in two beats or in none, and beats that are out of order or leave a gap. Each refusal names the beat or the shot. Fix the answer file it names and run it again. After three failed rounds, stop and tell the person.

It also writes the layered report, `saves/breakdown_report.md`: 1 card (five lines), 2 overview (the beats and the pattern), 3 timeline (one line per shot), 4 shots (every label), 5 layers (picture, packaging, sound) and 6 word budget: the fewest and the most words the whole script may have, and about how many for each beat.

### 5. Write our script, then check it

Apply the Facts rule in `steps/_shared.md` to every line written here. The topic gives the subject; a fact may come from the topic only if the person typed it there.

Write `work/script.txt` with your file-writing tool, from `saves/breakdown.json` and `saves/breakdown_report.md` (the overview, the layers and the **Word budget** section), the topic, the brand voice and the cta. Do not open `ref/words.json` for this.

- One paragraph per beat, in the beat table's order, with a blank line between paragraphs. The number of paragraphs equals the number of beats.
- The total number of words must fall inside the range in the **Word budget** section of the report (the reference's `video.word_count`, give or take 15 percent). Use the per-beat "Aim for about" numbers to size each paragraph. **One exception:** when the person already holds a recording of the script (the `presenter_clip` input is there already), its words are fixed: write the script to say what the recording says, transcribe the recording with `b-audio` to learn the words, and set `SHAPE_TOL` (up to 0.5, for example `0.25`) so `check_script_shape.py` does not refuse a recording a little longer or shorter than the reference. This is the one allowed widening (`_shared.md`, rule 8): the script refuses a number above 0.15 unless a file is in `inputs/presenter_clip/`, and it writes the number to `saves/shape.json`. Say in your report that you widened it. Steps 3 and 5 read the number from that file; nobody types it again. The paragraph count still has to match. A normal run writes the script first and records it after.
- The hook in the same spirit as the reference's hook job (for example a claim, a count and a promise, when that is what the reference did). Items in the same order. The close carries the cta.
- Plain spoken text: no brackets, tags, headings or bullet marks. Plain Latin letters. The brand's own topic, voice and examples. Write numbers as you want them spoken.

```bash
SHAPE_ARGS=(--receipt saves/shape.json)
[ -z "${SHAPE_TOL:-}" ] || SHAPE_ARGS+=(--tolerance "$SHAPE_TOL")    # only with a presenter_clip; the script checks that
python3 "$RS/check_script_shape.py" --breakdown saves/breakdown.json --script work/script.txt "${SHAPE_ARGS[@]}"
python3 "$RS/check_overlap.py" --script work/script.txt --reference ref/words.json --out saves/overlap.json
```

`check_script_shape.py` lists what to fix (paragraph count, word count). `check_overlap.py` exits 1 and prints the position of every run of six or more shared words, never the words. Rewrite those sentences in your own words and run both again. After three failed rounds, stop and tell the person; do not weaken a check.

The frames show the reference's on-screen captions, and `check_overlap.py` does not guard what is on screen, only what is said. Do not echo the reference's caption words in the script.

### 6. Delete the reference, then check it is gone

```bash
cp work/script.txt saves/script.md
python3 "$RS/cleanup_reference.py" --receipt saves/cleanup.json
python3 "$RS/cleanup_reference.py" --check-only
```

The first command remembers every run of six reference words, looks for them in every file that decodes as text, whatever its extension, in every folder outside `inputs/` and `ref/` (so in `saves/` and `work/`), deletes the whole `ref/` folder, the frames (`work/frames/`), the storyboard, the looks list and **every image file anywhere under `work/`** (jpg, jpeg, png, webp), then checks they are gone and that `breakdown.json` still passes its fixed-keys check. It exits 1 if a run of reference words turns up in a file, if anything is left behind, or if `breakdown.json` holds anything but numbers and labels. A file it cannot read as text (and that is not a wav, mp4, mov, png, jpg or webp) makes the scan fail with the file named: move it out of the work folder. The second command repeats the check without deleting.

If the first command prints FAIL, stop and tell the person. It writes a FAIL receipt, and once the reference is deleted the scan cannot run again, so a later run cannot turn the FAIL into a PASS. Start this step again in a fresh work folder.

The reference video the person supplied stays in `inputs/`. It is theirs: this step never changes, moves or reuses it.

Done when `saves/breakdown.json`, `saves/breakdown_report.md`, `saves/script.md`, `saves/overlap.json`, `saves/shape.json` and `saves/cleanup.json` exist, and `check_script_shape.py`, `check_overlap.py` and both clean-up commands printed PASS.
