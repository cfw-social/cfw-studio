# r-reel-remake-plan

Break a reference reel down shot by shot, then plan **our own** version of it.

This recipe makes a plan you can look at, as pictures. CFW saves it like any other picture recipe, with `postKind` `carousel`, because there are always two or more pages. **A plan is never a post:** always order it as a test order (`place_render_order` with `testMode: true`), because CFW never publishes the result of a test order. Never put this recipe in an automation: an automation places ordinary orders, and a brand that posts without a review would post the plan. For a finished reel use [`r-reel-remake`](../r-reel-remake/).

## 1. What it makes

A plan, not a video: 2 to 12 pictures, 1080x1920, to read on a phone. Page 1 is the overview (the length, the parts, what you film, what your bot makes). The next pages show each part: the words we say, and one row for each visual with its time, a small drawing of the frame and the words on screen.

The pages are drawn from files the recipe also saves. For the reference reel it makes `breakdown.json`: one row per shot, with numbers (when, how long, how much it moves, how many words are spoken) and fixed labels (what is on screen, how it was made, what job the shot does), plus the beat table and the pattern that makes the reel work. For us it makes a fresh script (written in step 1, from the breakdown, so it can be checked against the transcript before the transcript is deleted), `remake_plan.json` (one planned visual for each reference shot type, in the reference's beats), a readable `plan.md` with a shoot list and a build list, and `scene_plan.json`, a scene plan in the format `b-broll-sync` reads. It makes no video and no paid call.

The method has one idea: **take the shape, never the content.** The reference's audio, transcript, frames and storyboard are used inside the steps, then deleted and checked gone. Nothing of the reference is kept except numbers and labels, and no run of six or more words in a row comes from the reference.

```text
step 1: reference file --> shots + frames + words --> bot fills one row per shot --> breakdown.json (numbers + labels)
        topic + cta + brand voice --> our script, checked against the transcript --> script.md
        then the reference transcript, audio, frames, storyboard and images are deleted and checked gone
step 2: prior/breakdown.json + prior/script.md --> remake_plan.json + plan.md + scene_plan.json (for b-broll-sync, later)
step 3: prior/remake_plan.json + prior/script.md + the brand's colours --> page_1.png ... page_N.png + pages.json
step 4: prior/* --> verify.json
```

## 2. What you need

| Tool | Version |
| --- | --- |
| Python 3 | 3.10 or newer; run with 3.15 only |
| ffmpeg and ffprobe | 6 or newer (run with 8.1; the storyboard labels need ffmpeg's `drawtext`, and the scripts print a note and go on without labels when it is missing) |
| whisper.cpp (`whisper-cli`) and a model file | You name the version and the model; `b-audio` records both. Run for real once, with 1.8.4 and `ggml-base.en.bin` (see section 10) |
| Node.js | Optional. Only for the scene plan check (`b-broll-sync`'s `validate-scene-plan.js`). Observed: 25.9.0. Without it the check is skipped and a note is printed |
| Google Chrome or Chromium | 112 or newer. Draws the pages in step 3 (and takes the optional page captures in step 2). Run with Google Chrome 158 |
| A bot that can look at pictures | to look at the reference's frames and at every finished page |
| bash | the steps use bash; zsh also works |

No provider account, no key and no paid call. The template ships no key, no brand fact and no reference media. The brand's name, colours, voice and topic come from the order.

**Using a reference.** Use a reference you have the right to study. The recipe keeps only numbers and fixed labels, writes every word fresh, and refuses a script that shares six or more words in a row with the reference's transcript. The person supplies the reference as a file; the template has no downloader. This is a plain safety note, not legal advice.

## 3. Blocks it uses

| Block | Why | Path |
| --- | --- | --- |
| `b-audio` | Speech to text with word timings for the reference: the word counts per shot, the pace, and the overlap check | `../../blocks/b-audio/` |
| `b-reel-breakdown` | Step 1. Measures the reference's shots, makes the bot's work list, and joins the numbers with the bot's labels into `breakdown.json` and the layered `breakdown_report.md` (`measure_shots.py`, `make_looks.py`, `finalize_breakdown.py`) | `../../blocks/b-reel-breakdown/` |
| `b-page-capture` | Step 3: takes the picture of each plan page, with headless Chrome (`capture.py`). Step 2, optional: takes pictures of the public pages the plan names; there a failed capture is a warning, not a failure | `../../blocks/b-page-capture/` |
| `b-broll-sync` | Only as the consumer of `scene_plan.json`: the recipe writes a scene plan in the block's format and, when node is installed, runs the block's `validate-scene-plan.js` on it. Later recipes can feed that plan to the block's `plan.js` | `../../blocks/b-broll-sync/` |
| `b-qa-gate` | Step 3. Checks the size of each page and that it is not black or blank, and records what the bot saw when it looked (`check.py`, with `acceptance.json`) | `../../blocks/b-qa-gate/` |


The bot sets two environment variables before a step: `RECIPE_DIR` (this folder) and `BLOCKS_DIR` (`../../blocks` from here). Steps stop with one plain line if either is missing.

The recipe's own scripts, in `scripts/`, do the work no block owns. Each writes only inside the work folder (a path outside it or a link on the way is refused; every file is written to an exclusive temporary file and renamed), opens media with `-protocol_whitelist file`, and prints one plain line on failure, never a traceback. They use the standard library and ffmpeg only, and they are self-contained: none imports from another recipe or from a block. The breakdown scripts live in the block `b-reel-breakdown`, which the steps call by path.

| Script | Job |
| --- | --- |
| `prepare_reference.py` | Check the supplied reference file (10 to 120 s, picture and sound) and extract its audio to `ref/audio.wav` |
| `check_plan.py` | Step 2. Check the plan against `prior/breakdown.json`, its `presenter` against the person's answer in `inputs/presenter/presenter.md` (when that file is there), and every caption word against `prior/script.md`, build the readable plan and the scene plan in `work/`, run `b-broll-sync`'s validator when node is installed, and only then write `saves/remake_plan.json`, `plan.md` and `scene_plan.json` |
| `capture_pages.py` | Step 2. Runs the block `b-page-capture` by path on the optional `pages` list of the plan and writes the receipt `saves/captures.json` (status `none`, `done`, `partial` or `failed`). A failed capture is a warning in the receipt, not a failure of the step |
| `check_script_shape.py`, `check_overlap.py` | Step 1. One paragraph per beat and the word count within 15 percent (never wider here; `--receipt` writes `saves/shape.json` with the window used); no run of six words shared with the reference (`overlap.json` records the limit, and step 4 refuses any limit but 6) |
| `cleanup_reference.py` | Step 1. Scan for reference words, delete `ref/`, the frames, the storyboard, the looks list and every image under `work/`, then check they are gone. A failed run is remembered |
| `draw_plan.py`, `plan_pages.py`, `plan_look.py` | Step 3. Check the plan again, lay out the pages (`plan_pages.py`: every line is broken with cautious letter widths, nothing is left out, a plan that needs more than 12 pages is refused), choose readable colours from the brand (`plan_look.py`), and take one picture of each page with `b-page-capture`. Nothing is saved before every page was drawn and checked. `pages.json` keeps a hash of the plan and the script |
| `verify_outputs.py` | Step 4. The final check on `prior/*`: every save exists and passes, the pages are the pictures step 3 drew from this very plan and script and show every visual once, no page of an older plan is left in `prior/`, the word window in `shape.json` is at most 15 percent, the overlap limit is 6 (both recorded in `verify.json`), and the scene plan passes the block's validator |
| `breakdown_schema.py`, `plan_schema.py`, `rp_common.py` | The fixed-keys checks for the two JSON files, and shared path, write and word helpers. `breakdown_schema.py` is a copy of the one in `b-reel-breakdown` (one line apart), kept so these scripts never import from a block; a test in the block checks the two have not drifted. `rp_common.py` is a copy of `r-inspired-reel/scripts/rs_common.py`, kept in sync by hand (a test checks it has not drifted) |

## Improve first

The "Improve first" rule in [../../CONTRIBUTING.md](../../CONTRIBUTING.md) asks what existing template was tried.

- **`r-inspired-reel` was tried first.** Its `format.json` forbids per-shot rows by design: it keeps only whole-reel numbers (length, cut rate, beats), so that nothing of the reference's shot list survives. A per-shot breakdown could not be an extension of it without removing that rule. This recipe is a sibling with its own strict schema (`breakdown_schema.py`) instead.
- **`b-audio` is reused as it is.**
- **The breakdown is now a block.** It began here, in `scripts/`, because one recipe used it. It moved to `blocks/b-reel-breakdown/` for the second recipe, `r-reel-remake`, which makes the finished reel from the same breakdown. The page capture is a block too (`b-page-capture`) and is used by both.

## 4. The steps

```text
step 1 (a fresh work folder; the reference file is in inputs/)
   prepare_reference --> ref/audio.wav --> b-audio --> ref/words.json            (these stay in ref/)
   (b-reel-breakdown) measure_shots --> work/shots.json + work/frames/ + work/storyboard.jpg        (numbers and pictures)
   make_looks --> work/looks.json
   the bot opens every shot's frames, writes shot_answers.json, pattern_answers.json (layout_answers.json)
   finalize_breakdown --> saves/breakdown.json + saves/breakdown_report.md (card, overview, timeline, shots, layers, word budget)
   the bot writes work/script.txt from the breakdown + topic + cta + brand voice
   check_script_shape --> saves/shape.json ; check_overlap (vs ref/words.json) --> saves/overlap.json ; cp --> saves/script.md
   cleanup_reference --> saves/cleanup.json          <- the reference ends here
        |
        v   saves become prior/ files of the next step
step 2 (a fresh folder: prior/breakdown.json, prior/script.md, the inputs)
   the bot writes work/remake_plan.json (with an optional pages list) ; check_plan --> saves/remake_plan.json, plan.md, scene_plan.json
   capture_pages --> saves/captures.json (+ saves/captures/*.png when the plan names pages)
        |
        v
step 3 (a fresh folder: prior/ holds the earlier saves)
   draw_plan --> saves/page_1.png ... page_N.png + saves/pages.json
   (b-qa-gate) check each page ; the bot opens each page and answers its questions ; finalize
        |
        v
step 4 (a fresh folder: prior/ holds all the earlier saves)
   verify_outputs --> saves/verify.json ; the pages are handed in, in order, with no captions
```

1. `steps/01-breakdown-and-script.md`: take in the reference, transcribe it, find the shots, look at the frames, write the breakdown, write our script, check it, delete everything made from the reference.
2. `steps/02-plan-our-version.md`: write the plan, then run `check_plan.py`. It reads only `prior/breakdown.json` and `prior/script.md`.
3. `steps/03-draw-the-plan.md`: draw the plan as pages, measure them, look at them.
4. `steps/04-final-checks.md`: verify every earlier save, read from `prior/`, and hand in the pages.

`steps/_shared.md` holds the rules every step shares: the work folder layout, and the rules that make this a shape-not-content recipe.

**The per-step folder contract** is the one `r-inspired-reel` uses. Each step starts in a fresh step work folder. It finds the order's inputs in `inputs/<inputId>/`, the brief in `brief.json`, and the earlier steps' saves in `prior/<saveId>.<ext>` (only the ones its file lists). It writes its own saves to `saves/<saveId>.<ext>`. `ref/` exists only in step 1, and step 1 deletes it. `work/` is scratch and is discarded when the step ends. Under CFW Social the runner moves saves to `prior/` by itself; by hand you copy them. The transcript is needed twice, to decide the beats and to check the script, so both happen in step 1, before the transcript is deleted. Steps 2 to 4 never see the transcript, the audio or the frames. This was not run under CFW Social's own runner.

### What the bot decides in step 1

After `measure_shots.py` the bot opens the three frames of every shot with its own vision and answers, from fixed lists, for each shot: `shot_type`, `made_with`, `confidence`, `camera_move`, `shot_size`, `presenter_visible`, `media_kind`, `on_screen_text` (counts only), `text_animates`, `narrative_job`, `transition_in` and `flags`. The rule it follows: answer from the frames you opened; if you cannot tell, use `unknown` or `n/a` and a confidence of 0.3; never type a word you read on a frame, only count the words. A single-shot confidence is capped at 0.9, and 1.0 is refused. The bot may read `ref/words.json` while it answers, to decide each shot's job and where the beats fall, but copies none of it anywhere, and does not open it again once it starts the script.

The step text carries the rules that were easy to mix up in the proof run. `media_kind`: `browser_page` when browser chrome is visible, `app_screen` for an app window without it, `document` for a text page, a slide or a PDF. Text roles: `title` is the big headline, `label` the small numbered line, `keyword_caption` the one to three word spoken-word caption, `media_text` text inside the media. `screen_recording` is a moving recording of a screen, `screen_capture` a still. `title_card_over_media` is a big title over a picture or clip. `zoom_in_media` and `punch_in` may both be set. Boxes that run off the frame are clipped at 1.0.

**Beats and missed cuts.** A beat is a name, its shots and a job; its times are taken from its first and last shot, and the beats must tile the shots in order. So a beat edge can only sit on a shot edge. When the first and last frame of a shot show different pictures, the bot flags `missed_cut` and adds `split_at_s` (a time inside the shot) to that answer. `finalize_breakdown.py` turns the shot into two shots, renumbers the ids, copies the motion numbers and counts the spoken words again for each half. A beat can name `S05.1` or `S05.2` for one half, or `S05` for both. The split time comes from the bot's reading of the frames, so it is as good as that reading.

### How the overlap check works

`check_overlap.py` is a copy of the one in `r-inspired-reel`. It normalises both texts (NFKD, accents and combining marks dropped, every Unicode format character dropped, lower case, punctuation and apostrophes ignored), then looks for any run of six or more consecutive words that appears in both. A hyphen inside a word is tried both as a split and as a join. A script with letters outside plain a to z once accents are removed is refused, with the character named. Five shared words pass; six fail. It prints where the run starts in the new script and how long it is, never the words. It compares words only: it does not judge likeness or meaning, and it does not catch a number written as digits where the reference wrote it in words. **It does not guard on-screen text.** The frames the bot looks at show the reference's captions, so the bot may echo a short caption word without the check noticing; the step tells it not to, and a person should read the script.

### How the clean-up works

`cleanup_reference.py` accepts only the folder named `ref`, directly inside the work folder. Before deleting, it remembers every six-word run in the reference transcript and meta file (in memory only), and looks for them in every file that decodes as text, whatever its extension, outside `inputs/` and `ref/`. A file it cannot read as UTF-8 text (and that is not a wav, mp4, mov, png, jpg or webp with the right header) makes the scan FAIL with the file named. It then deletes `ref/`, `work/frames/`, `work/storyboard.jpg`, `work/looks.json` and every image file (jpg, jpeg, png, webp) anywhere under `work/`, such as a contact sheet the bot made (a link is removed, never followed), checks they are gone, and checks that `breakdown.json` (and `remake_plan.json`, when it exists) still pass their schemas. `--check-only` repeats the checks without deleting. The reference video the person supplied stays in `inputs/`.

**A failed clean-up stays failed.** A failed run writes a FAIL receipt and a mark in `work/`. Once `ref/` is deleted the scan cannot run again, so a later run in the same folder cannot print PASS, whatever was fixed: the step is run again in a fresh folder. A run can pass after a failure only when the reference files are still in `ref/`, the scan runs again, and it finds nothing.

## 5. Inputs and outputs

Inputs (see `manifest.json`):

| Input | Required | Meaning |
| --- | --- | --- |
| `reference_reel` | yes | One video file, 10 to 120 s, with sound, that the person has the right to study |
| `topic` | yes | What our reel is about, in the brand's own subject |
| `cta` | no | The closing line |
| `presenter` | no | `yes` or `no`: whether our version has a presenter on camera. Default `yes` |

The brief supplies the brand's voice, name and colours. The bot sets `WHISPER_VERSION`, `WHISPER_MODEL` (and optionally `WHISPER_BIN`, `WHISPER_MODEL_DIR`) for `b-audio`.

Outputs (saves), by step: step 1 `breakdown`, `breakdown_report`, `script`, `overlap`, `shape`, `cleanup`; step 2 `remake_plan`, `plan`, `scene_plan`, `captures` (and the pictures under `saves/captures/`); step 3 `page_1` to `page_12` (as many as the plan needs, never fewer than 2) and `pages`; step 4 `verify`. The result to hand in is the pages. The reference transcript, audio, frames, storyboard and images are not saves and do not survive step 1.

### What `breakdown.json` holds

Numbers and fixed labels only, with exact types. `video`: length, size, orientation, frame rate, shot and cut counts, cuts per 10 s, mean shot, word count, words a minute, and `speech_span_share` (the part of the reel's length between the first and the last spoken word; each shot has its own `speech_share`, the part of that shot covered by speech). `shots`: one row per shot (1 to 400), each with exactly the keys `id`, `start_s`, `end_s`, `len_s`, `shot_type`, `made_with`, `confidence`, `camera_move`, `shot_size`, `presenter_visible`, `media_kind`, `on_screen_text` (up to four of `{role, words, highlight}`: counts, never the words), `text_animates`, `narrative_job`, `transition_in`, `motion_mean`, `static`, `speech_words`, `speech_share` and `flags`. `layout` (optional): boxes as shares of the frame, caption heights, background, font style and up to six colours. `pattern`: the beat table (`hook`, `item_1` to `item_9`, `close`, with their shots and times; the beats tile the shots in order and each beat's times are those of its first and last shot), the order inside one item, visuals per 10 s, full-frame moments and up to five reasons it works. Any other key, any string outside its label list and any number with too many decimals is refused when the file is written, read and cleaned up. The file is numbers and labels, not proof (see section 10).

### What `remake_plan.json` holds

`mirrors` (copied from the breakdown), `duration_s` (within 15 percent of the reference), `presenter`, and one row per visual: an id, start and end, the beat it mirrors, the shot type (the two with a presenter only when `presenter` is `yes`), where the media comes from (`own_footage` only with a presenter, `screen_capture`, `graphic_card`, `effect_sample`, `illustration`, `stock_licensed`, `none`), an effect id (it must be a folder under `effects/`), a number label (`One` to `Ten` and how many words the item's name has), and up to four caption cues made of 1 to 3 words from our own script. The visuals cover the whole length without a gap, follow the reference's beats in order, and each beat's length stays within 25 percent of the reference beat (40 percent for the hook and the close). For a split shot, `media_source` names where the media area comes from; the presenter card is implied by `shot_type`. So when a person films or finds that media, the shoot list names the visual twice: once for the presenter, once for the media. When the bot makes the media (a card, a drawing, an effect clip), the build list names it instead. With `none` there is only the presenter. A visual with `none` and no presenter is a card or a drawing the bot makes, and the build list counts it. There is no free-text field.

## 6. Network use

The recipe's scripts call no other computer and read no key. In step 3 `draw_plan.py` shows its own pages to Chrome on `127.0.0.1` (this computer only) while the pictures are taken; the pages load nothing else. They start no program except ffmpeg, ffprobe, node (the scene plan check) and the block `b-page-capture`, which starts Chrome. In step 2 Chrome loads only the public https pages that the plan's `pages` list names, and whatever those pages embed. With no pages, step 2 starts no browser. A capture is a copy of a public page; use it as media only as that page's own terms allow. `b-audio` makes no network call either, except when the person says yes to a model download (`--allow-download`, one host, `huggingface.co`; see the block's README). The reference file and its transcript are never sent anywhere. The tests make no network call beyond this computer (the capture tests use a stand-in block, and the drawing tests read their pages on `127.0.0.1`).

## 7. Run the tests

From the repository root. They need no key, no account and no network. A fake speech tool stands in for whisper.cpp.

```sh
python3 -I -m unittest discover -s recipes/r-reel-remake-plan/test -v     # test_draw_plan.py uses Chrome when it is there
python3 -I -m unittest discover -s blocks/b-reel-breakdown/test -v     # the breakdown scripts and report
python3 tests/test_repo_rules.py
```

`test_scripts.py` covers: the overlap check (six words refused, five accepted); the plan schema, including the optional `pages` list (https only, a login part, a bad id, more than 12, a visual id the plan does not have), and `check_plan.py` (beat mismatch, duration drift, a caption word not in `prior/script.md`, a missing effect, overlapping visuals, a `presenter` that is not the person's answer, the three saves and nothing else, no partial saves when the plan or the validator fails, a validator time-out giving one plain line, the scene plan passing `validate-scene-plan.js` when node is present); the clean-up (removal, every image under `work/`, a leaked six-word run, a failed run staying failed, `--check-only`); `capture_pages.py` (no pages: no capture and a `none` receipt even without the block; a stand-in block that, like the real one, refuses any id that is not lower case, and that works, fails or captures one of two (a visual id such as V02 is sent as v02 and the receipt keeps V02; two ids that differ only by case are refused); a missing block is exit 3; the real block refusing a private address before any network call, skipped by name when the block is missing); `verify_outputs.py` (in a folder holding only `prior/`: a failed capture is a warning, a broken receipt is a FAIL; a changed, missing or wrong-size page is a FAIL, and so are pages of an older plan or script, a page that the list does not name and a page list without every part and visual; a validator FAIL is a FAIL, a missing node is printed and recorded); path safety for every recipe script (a path outside the work folder, a planted link); and hygiene (no shell, no network module, no environment read, no private path, the manifest matching the step files, the per-step folder contract in the step text). `test_draw_plan.py` covers step 3 with a stand-in for `b-page-capture`: every word of the script and every visual is on a page, with the times, counts and names the plan gives them, brand text is shown and never run, a long word or a long page address is broken and not lost, a plan that needs more than 12 pages is refused, a failure leaves the last good pages as they were, a page that cannot be replaced costs no other page, a full disk, a read-only folder and a file in use each get their own message, no old page stays behind, a link in the place of a page is refused, only `127.0.0.1` is asked, 150 random plans fit their pages, text can be read on 3,000 random brand palettes, and the bars of page 1 can be seen on 24,000. One of its tests draws the sample with a real Chrome. `test_end_to_end.py` runs the four step files' own bash blocks in four separate folders with `prior/` copies, with the real `b-audio` (fake speech tool), a stand-in for the browser, the real `b-qa-gate` on the pages, the real `b-reel-breakdown` scripts on a generated clip, answer files standing in for the bot's eyes, the real `b-broll-sync` validator, and checks that every save exists and `verify.json` says PASS; it also checks that a leaked run fails the clean-up and stays failed, and that a contact sheet is deleted. A test that needs ffmpeg, node or Chrome is skipped, by name, when it is missing.

## 8. Sample

[`examples/sample-run/`](examples/sample-run/) holds one real run on our own reel, as separate step folders: the breakdown, the plan, the script, the scene plan, the receipts, the storyboard and the plan drawn as five pages. Its own README says what ran, the dates and the whisper version, that the answers were filled by the agent's own vision, and that the reference was on the same topic as our version, so it shows the pipeline and not topic separation.

## 9. Terms used by CFW Social

These belong to CFW Social's order format. Outside CFW Social you can ignore them.

- **`manifest.json`**: the order format listing inputs, steps, saves and checks. Its deliverable kind here is `image`: the pages of the plan.
- **Save**: a file a step writes to `saves/` under an id (`breakdown`, `plan`).
- **Check ids** such as `words_found`, `script_shape`, `no_shared_run`, `plan_valid`, `reference_deleted`: labels under which the order records a result. Each step file says what to check.
- **`canAsk` and `needs_input.json`**: how a step asks for a missing input.

## 10. Limits and known gaps

- **What was run, once.** On macOS (Apple silicon), on 2026-11-28, as three separate step folders with `prior/` copies between them (the step that draws the pages did not exist yet): the real whisper.cpp 1.8.4 with `ggml-base.en.bin` on our own 45.6 s reel (135 whisper entries), the real `measure_shots.py` (19 shots), answers filled by an agent's own vision, the real `check_plan.py` with the real `b-broll-sync` validator (node 25.9.0), the clean-up and `verify_outputs.py`. All printed PASS. On 2026-12-26 step 3 drew that plan with Google Chrome 158, the five pages passed `b-qa-gate`, and step 4 passed again. Not run: a reel made by someone else, a real presenter on camera, Windows, Linux, any run under CFW Social, any bot other than the one that filled the sample, and a missed cut fixed with `split_at_s` on a real reel (it is covered by tests only).
- **The sample shows the pipeline, not topic separation.** Its reference is our own reel on the same topic as our version, so the plan and the script cover the same subject by design. The check that the script shares no six-word run with the transcript did run, and passed.
- **On-screen text is not guarded by the overlap check.** The check compares what is said. The frames show the reference's captions, so the bot might echo a short caption word in the script or in a caption cue. The step tells it not to; nothing checks it. A person should read the plan and the script.
- **Word counts differ by what is counted.** `breakdown.json` counts whisper entries (`video.word_count`, 135 in the sample). The overlap receipt and the script shape check count normalised tokens (the reference was 137, the script 134 in the sample), after punctuation and hyphens are dealt with.
- **Mac only; the steps are bash.** The steps are bash commands, run on macOS only. The recipe scripts use no shell and no OS-specific call, but no run on Windows or Linux is recorded. `manifest.json` names `macos` under `needs.os`.
- **The labels are the bot's judgement.** `shot_type`, `made_with`, `camera_move` and the rest come from looking at three frames. Another bot, or the same bot on another day, can answer differently. Confidence is capped at 0.9 for that reason. The sample's answers reach 0.8.
- **A cut threshold of 0.30 misses soft cuts.** A slow dissolve, a fast move inside one picture or a cut between two similar pictures can fall below it. The soft threshold (0.18) catches some, and the bot can flag a shot `missed_cut`, but the shot list is never edited by hand: the bot adds `split_at_s` to the answer for that shot, and a person should check the split time.
- **Whisper mishears names.** The word counts per shot come from a speech model and can be off by a few words; names and product words are the likeliest to be wrong. The counts are numbers, so a mishearing does not put a wrong word into any save.
- **No music or beat measure.** The recipe measures the speech, not the sound track. It has no BPM, no beat-drop times and no music label. Use another tool for that.
- **The schema is numbers and labels, not proof.** `breakdown.json` holds only numbers and fixed labels, with exact types and short rounded values. Even so, numbers can carry a short hidden message if someone sets out to do that. The file is not proof that nothing was taken from the reference, and it cannot say whether the plan copies the reference's ideas.
- **The six-word check can be beaten by typing tricks.** It still passes a space typed inside a word and digits typed in place of letters. A reworded copy of the reference's ideas, a translation, or a script that keeps the reference's jokes and order in new words passes it. A person should read the script.
- **The clean-up scan sees UTF-8 text only.** An unreadable file outside `inputs/` fails the scan instead of passing, but the scan compares words, so a reference sentence turned into a picture would not be found. A file with a valid media header is not read inside.
- **A failed clean-up cannot be repaired in place.** The reference is deleted even when the scan finds a leak, so the scan cannot run again. The step must be run again in a fresh folder.
- **No video is made.** `scene_plan.json` follows `b-broll-sync`'s format with an extra `media_source` key; it names no clip, so it holds no `broll` scene yet. A later recipe has to turn the plan into footage.
- **CFW cannot tell a plan from a post.** For CFW the pages are a set of pictures. The name of the recipe, the line at the foot of every page and the test order keep a plan from being posted. An ordinary order would land in Reviews like any other set of pictures. An automation always places ordinary orders, so this recipe never goes into one.
- **The pages were drawn on one Mac only.** They use the computer's own font, so they look a little different elsewhere. The line breaks are made for wide fonts, so text should not run off a page; the looks in step 3 are the check.
- **Short graphic scenes are merged.** `b-broll-sync` refuses a graphic scene under 1 s, so `check_plan.py` merges such a visual into the scene before it. The plan keeps the visual; the scene plan does not.
- **Latin script only, one language.** The word reader, the overlap check and the script check are built for English or another Latin-script language.
- **The page capture of step 2 is optional and was not run for real here.** The sample's plan names no page. The capture step was tested with a stand-in block, and with the real block only for a refusal that happens before any network call. A capture needs Google Chrome or Chromium; without it the receipt says `failed` and the step still passes, with a warning. A capture is a copy of a public page: use it as media only as that page's own terms allow.
- **The `pages` list is the bot's claim.** The schema checks that each address is a plain https address; it cannot check that the page exists or shows what the plan needs. The step tells the bot to name only pages it opened.
