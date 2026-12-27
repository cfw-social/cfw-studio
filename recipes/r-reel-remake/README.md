# r-reel-remake

From a reference reel to **our own finished reel**, on our own topic, in the same shape.

## 1. What it makes

A 9:16 reel (1080 by 1920, 30 fps, 10 to 125 s) with a presenter, page cards, number labels and keyword captions. The reference is used for its shape only: how many beats, how long each runs, how the cards sit on screen, how fast it cuts. Its footage, its audio and its words are never used. The recipe keeps numbers and fixed labels from it, writes a fresh script, and deletes everything made from the reference before it builds anything.

This is a template to learn from and adapt. A brand's bot reads it, builds its own recipe, and saves that recipe in the brand's recipe library in CFW Social (the CFW tools for saving a recipe are live, and every new brand key with full access can use them; see [../../docs/DESIGN.md](../../docs/DESIGN.md)). You can also read the steps and follow them by hand or with your own agent.

```text
reference reel --> breakdown (numbers + labels) --+
topic + cta ----------------------------------+   |
                                              v   v
step 1  breakdown_and_script  --> breakdown.json, script.md   (the reference is then deleted)
step 2  plan_and_capture      --> remake_plan.json, pictures of the pages it shows
step 3  narrate               --> narration.mp4 + narration_words.json   (HeyGen avatar, or your own clip)
step 4  assemble              --> HyperFrames project (build_comp.mjs) --> reel.mp4
step 5  final_checks          --> quality gate + looks --> final.mp4 + qa_report.json
```

The plan recipe [`r-reel-remake-plan`](../r-reel-remake-plan/) does the work of steps 1 and 2 only. It stops at a plan, drawn as pictures, and makes no video. This recipe goes on to the finished reel.

## 2. What you need

| Tool | Version |
| --- | --- |
| Python 3 | 3.10 or newer; run with 3.15 only |
| ffmpeg and ffprobe | 6 or newer (run with 8.1) |
| whisper.cpp (`whisper-cli`) and a model file | You name the version and the model; `b-audio` records both. The tests use a fake speech tool |
| Node.js | 22 or newer. For `build_comp.mjs` and for `b-hyperframes` (observed: 25.9.0) |
| npm | For `b-hyperframes`' one-time install of the pinned renderer |
| Google Chrome or Chromium | For the page pictures (`b-page-capture`). Without it the step 2 receipt says `failed` and a page card cannot be built |
| bash | the steps use bash; zsh also works |
| A HeyGen account | Only when you give no clip of your own. The brand's own key, its own avatar and voice |

The template ships no key, no brand fact and no reference media. The brand's name, voice, colours and topic come from the order. The HeyGen key is the brand's own, read from the order's private input; it is never written to a file or a log.

**Using a reference.** Use a reference you have the right to study. The recipe keeps only numbers and fixed labels, writes every word fresh, and refuses a script that shares six or more words in a row with the reference's transcript. The person supplies the reference as a file; the template has no downloader. This is a plain safety note, not legal advice.

**Using a page.** A page picture is a copy of a public page. Use it as media only as that page's own terms allow. The bot opens every page before it names it, and looks at every picture after.

## 3. Blocks it uses

| Block | Why | Path |
| --- | --- | --- |
| `b-audio` | Speech to text with word timings: the reference (step 1) and our own narration (step 3) | `../../blocks/b-audio/` |
| `b-reel-breakdown` | Step 1. Measures the reference's shots, makes the bot's work list, and joins the numbers with the bot's labels into `breakdown.json` and the layered report | `../../blocks/b-reel-breakdown/` |
| `b-page-capture` | Step 2 (and step 4 if the pictures did not arrive). Full-page pictures of the public https pages the plan names, with headless Chrome | `../../blocks/b-page-capture/` |
| `b-heygen` | Step 3. One narration render with the brand's own avatar and voice, unless the person gives a clip | `../../blocks/b-heygen/` |
| `b-hyperframes` | Step 4. Installs the pinned renderer, checks the project loads nothing from the network, renders it | `../../blocks/b-hyperframes/` |
| `b-qa-gate` | Step 5. The mechanical checks in `acceptance.json`, then the looks | `../../blocks/b-qa-gate/` |

The two effects `e-page-scroll` and `e-selected-card` (in `../../effects/`) show the look of a page card and a presenter card. `build_comp.mjs` draws the same look in HTML so the whole reel renders in one pass. The plan may name `e-page-scroll` as the effect of a page card; `check_plan.py` checks the effect folder exists. The ffmpeg way of making the same reel with the two effects is described in section 10 as not run.

The bot sets two environment variables before a step: `RECIPE_DIR` (this folder) and `BLOCKS_DIR` (`../../blocks` from here). Steps stop with one plain line if either is missing.

The recipe's own scripts, in `scripts/`, do the work no block owns. Each Python script writes only inside the work folder (a path outside it or a link on the way is refused), opens media with `-protocol_whitelist file`, and prints one plain line on failure, never a traceback. They are self-contained: none imports from another recipe or from a block.

| Script | Job |
| --- | --- |
| `prepare_reference.py` | Step 1. Check the supplied reference file (10 to 120 s, picture and sound) and extract its audio |
| `check_script_shape.py`, `check_overlap.py` | Steps 1 and 3. One paragraph per beat and the word count within 15 percent; no run of six words shared with the reference. The window may be wider (`--tolerance`, up to 0.5) in one case only: the order has a `presenter_clip`, so the script's words are fixed by a recording. Step 1 writes the window to `saves/shape.json` (`--receipt`); step 3 reads it back (`--tolerance-from`); step 5 shows it in `verify.json`. `check_overlap.py` is always run with its limit of 6, and step 5 refuses any other limit. Step 3 also takes the narration text and a short hint list from the script |
| `cleanup_reference.py` | Step 1. Scan for reference words, delete `ref/`, the frames, the storyboard, the looks list and every image under `work/`, then check they are gone |
| `check_plan.py` | Step 2. Check the plan against the breakdown and the script, plus this recipe's rules (below); write `saves/remake_plan.json` and `saves/plan.md` only when everything passes |
| `capture_pages.py` | Step 2. Run `b-page-capture` on the plan's `pages` and write the receipt `saves/captures.json` (status `none`, `done`, `partial` or `failed`). A failed capture is a warning. It sends visual ids in lower case, which the block requires, and keeps the plan's own ids in the receipt |
| `make_base_reel.py` | Step 3. Fit the narration to 1080x1920, 30 fps, -14 LUFS, with a key frame every second |
| `build_comp.mjs` | Step 4. Node, no packages. Optional `--presenter-focus-y` and `--fullframe-zoom` (a landscape presenter clip is a strip inside the 9:16 frame: aim the card at it and enlarge the full-frame visual), `--presenter-handles yes` (draws the eight selection handles on the presenter card; off unless asked for), `--beat-starts` (when the narration was recorded first, each beat starts where the narration starts it) and `--script` (a label name may be a word of our script when the speech tool misheard it) and `--theme` (a small JSON file for the accent, paper and ink colours and the font; nothing of the look goes on the command line). It deletes and writes its `--outdir` again, so it refuses the work folder, `prior`, `saves`, `inputs`, `ref` and any folder that holds files it did not build (it leaves a marker file in its own). Write the HyperFrames project from the plan, the pictures and the narration's words (section 4) |
| `make_spec.py` | Step 5. Copy `acceptance.json` with the duration window set to the narration's length, plus or minus one second |
| `verify_outputs.py`, `verify_final.py` | Step 5. Check every save, read `shape.json` and `overlap.json` (the word window must be 15 percent, or wider only with a presenter clip; the overlap limit must be 6) and write both into `verify.json`; deliver the final file only for a finalized PASS of exactly the checked file |
| `breakdown_schema.py`, `plan_schema.py`, `rr_common.py` | The fixed-keys checks and shared helpers. `breakdown_schema.py` is a copy of the block's (one line apart) and `rr_common.py` a copy of the plan recipe's; tests check neither has drifted |

## Improve first

The "Improve first" rule in [../../CONTRIBUTING.md](../../CONTRIBUTING.md) asks what existing template was tried.

- **`r-inspired-reel` was tried first.** It keeps only whole-reel numbers on purpose, so it cannot say which shot shows a page and which shows the presenter. This recipe needs that per-shot shape, so it builds on the per-shot breakdown instead. Its narration step, its quality gate and its final delivery check are the ones `r-inspired-reel` uses, reused as they are.
- **`r-reel-remake-plan` was tried next.** Steps 1 and 2 are that recipe's steps, with two changes: the plan may be built only from four kinds of visual, and every page card must have a page (section 4).
- **Ideas from rea-video** (Apache-2.0): the tools-measure-then-agent-looks loop, the layered report, and a remake that keeps the camera and the pace and swaps the content. They live in `b-reel-breakdown`; no code was copied.

## 4. The steps

Five step files. Each runs in a fresh work folder. A save of an earlier step arrives as `prior/<saveId>.<ext>`: under CFW Social automatically, by hand you move it there before the next step. Read `steps/_shared.md` before any step.

1. `steps/01-breakdown-and-script.md`: transcribe the reference (`b-audio`), find its shots, look at three frames of each, answer from fixed labels, finalize `breakdown.json`, write our script, check its shape and its overlap with the transcript, then delete everything made from the reference and check it is gone. Saves: `breakdown`, `breakdown_report`, `script`, `overlap`, `cleanup`.
2. `steps/02-plan-and-capture.md`: the bot opens the pages it wants to show, writes `remake_plan.json`, checks it (`check_plan.py`), then takes a picture of every page and looks at each one. Saves: `remake_plan`, `plan`, `captures` (and the pictures under `saves/captures/`).
3. `steps/03-narrate.md`: the narration, from the brand's HeyGen avatar (one paid render, resumable, never repeated) or from a clip the person supplies. Then `b-audio` writes the narration's own words with times. Saves: `narration`, `narration_words`, `render_record`.
4. `steps/04-assemble.md`: install the renderer, look at the pictures and write the looks, build the project with `build_comp.mjs`, render it with `b-hyperframes`. Saves: `reel`, `comp_receipt`.
5. `steps/05-final-checks.md`: `verify_outputs.py`, the quality gate, the looks, and delivery. Saves: `final`, `qa_report`, `verify`.

### What the plan may hold

The plan format is the plan recipe's: one visual for each reference shot type in each beat, timed to the reference's beats, with caption cues of our own words. This recipe builds four kinds of visual and refuses the rest, naming the visual:

| `shot_type` | What is built | Needs |
|---|---|---|
| `fullframe_presenter` | the presenter fills the frame, captions in white | `presenter` yes |
| `split_presenter_media` | a page card above the presenter card | `presenter` yes, and a page |
| `media_only` | a page card alone; a label adds a "No. N" pill and the item's name | a page |
| `illustration_only` | a 5 by 5 grid of names | names that are words of the narration |

A page belongs to a visual by its id: `pages` holds `{"id": "V02", "url": "https://..."}` for the page card `V02`.

### How `build_comp.mjs` maps a plan to the composition

```text
remake_plan.json --+                                 index.html   (paper, one clip per visual, the audio)
narration words ---+--> build_comp.mjs -->           compositions/V01.html ... Vnn.html
page pictures -----+     (stretch, match, draw)       assets/, gsap.min.js, narration.wav
```

- **Time.** The plan's times are the reference's. They are stretched by narration length over plan length, so the visuals cover the narration exactly. The reel is as long as the narration.
- **Paper.** The root page is a paper colour with a faint grid and two arcs.
- **One sub-composition per visual**, laid on one track. Each has its own paused timeline.
- **Page card.** A window with a title bar (three dots and the page's address) and the tall page picture inside. The picture is scaled to the card width and scrolled so that the picture fraction `from_y` passes the card top at the start and `to_y` at the end, while it zooms from `zoom[0]` to `zoom[1]` about the top centre. This is the same maths as the `e-page-scroll` effect. An optional highlight box wipes in left to right over 0.6 s.
- **Presenter card.** The card box comes from the breakdown's layout. It has a 2 px accent border and holds the narration video. It has no selection handles by default: on a finished video eight small squares look like an editing mistake. With `--presenter-handles yes` it also gets 8 white handles with an accent stroke (corners and edge middles). Every presenter video element has one continuous offset: a visual that starts at second T of the reel plays the narration from second T (`data-media-start`). The sound is one audio element, so the picture and the voice never drift apart. The first presenter card, and any card that comes back after a visual without one, slides up.
- **Full-frame presenter.** The narration video fills the frame with a slow push in; captions are white.
- **Label card.** A "No. N" pill (N from the plan's ordinal) and the item's name under the card. The name is the first `name_words` words the narration says at the start of the visual, or a `label_name` the bot gives, and every word must be a word of the narration. No product word is written into the script.
- **Keyword captions.** Each cue of the plan is moved onto the moment the narration says its words (found within 1.5 s of the planned time; if not found, the planned time is used and the receipt counts it). Words pop in one by one and the plan's `pill` word gets the accent pill.
- **Name grid.** Up to 25 names in a 5 by 5 grid, filled in one at a time.
- **Safe by construction.** Text is escaped into the markup, never built as code. The only script on a page is the timeline. The project passes the `b-hyperframes` local-only check, and the test runs that check.

Media files go in `comp/assets/` and again in `comp/compositions/assets/`: the check resolves a path from the sub-composition's own folder and the renderer from the project folder, so each needs a copy. That doubles the size of the page pictures and the presenter video on disk.

### What the bot decides

- In step 1: the labels of every shot, from the frames it opened.
- In step 2: which pages to show, after opening each one, and whether each picture shows what was meant.
- In step 4: which part of each page the card shows (`work/looks.json`), the names for a grid, and whether the frames look right. It cannot change the plan to dodge a refusal without checking the plan again.

## 5. Inputs and outputs

Inputs (see `manifest.json`):

| Input | Required | Meaning |
| --- | --- | --- |
| `reference_reel` | yes | One video file, 10 to 120 s, with sound, that the person has the right to study |
| `topic` | yes | What our reel is about, in the brand's own subject |
| `cta` | no | The closing line |
| `presenter` | no | `yes` or `no`: whether the reel shows a presenter on camera. Default `yes`. With `no`, only the voice is used |
| `pages` | no | Public https addresses the person already knows and wants shown, one per line |
| `presenter_clip` | no | A video of the person speaking the script, with their voice. When given, HeyGen is not used |
| `avatar_id`, `voice_id` | no | The brand's own HeyGen ids. Needed only at the narrate step, and only when there is no `presenter_clip` |

The brief supplies the brand's voice and, when known, its colours. The bot sets `WHISPER_VERSION`, `WHISPER_MODEL` (and optionally `WHISPER_BIN`, `WHISPER_MODEL_DIR`) for `b-audio`, and optionally writes `work/theme.json` (`accent`, `paper`, `ink`, `font`) for step 4.

Outputs (saves), by step: step 1 `breakdown`, `breakdown_report`, `script`, `overlap`, `shape`, `cleanup`; step 2 `remake_plan`, `plan`, `captures`; step 3 `narration`, `narration_words`, `render_record`; step 4 `reel`, `comp_receipt`; step 5 `final`, `qa_report`, `verify`. The reference transcript, audio, frames, storyboard and images are not saves and do not survive step 1.

## 6. Network use

The recipe's scripts open no network connection and read no key. Four things reach the network, each only as described:

| Step | What | Where |
|---|---|---|
| 1, 3 | `b-audio`'s optional model download, only if the person says yes | `huggingface.co` (see the block's README) |
| 2, 4 | Chrome loads the public https pages the plan names, and whatever those pages embed. With no pages no browser starts | the plan's pages |
| 3 | `b-heygen` sends the narration text and the avatar and voice ids, and downloads the finished video. One paid render, only with a key | `api.heygen.com` and the video host (see the block's README) |
| 4 | `b-hyperframes` setup: the npm registry and a pinned browser download, once per work folder (about 88 MB for the browser) | see the block's README |

Rendering is local, and the project is checked to load nothing from the network. The reference file and its transcript are never sent anywhere. The tests make no network call beyond `127.0.0.1` and download nothing.

## 7. Run the tests

From the repository root. They need no key, no account and no network. A fake speech tool stands in for whisper.cpp and a fake server on `127.0.0.1` stands in for HeyGen.

```sh
python3 -I -m unittest discover -s recipes/r-reel-remake/test -v
python3 -I -m unittest discover -s recipes/r-reel-remake-plan/test -v
python3 tests/test_repo_rules.py
```

`test_scripts.py` covers: `check_plan.py` (a good plan, the four built kinds, a page card with no page, a page for a visual that shows none, presenter shots with no presenter, a label on the wrong kind, nothing saved on a failure); `build_comp.mjs` on a tiny plan (the composition root and its duration, one sub-composition per visual, the stretch of the plan's times, the presenter video's continuous offset, the card border, no handles by default, 8 handles with `--presenter-handles yes`, a refusal of any other value, the page scroll and zoom numbers, the highlight, the label text coming from the plan and the narration, the pill and the cue timing, escaping, fonts, a 5 by 5 grid, every refusal by visual name, path safety, symbolic links, and the project passing `b-hyperframes`'s own local-only check); `capture_pages.py` with a stand-in block (lower case ids sent, plan ids kept, a partial capture is a warning); the beat starts, the script words for a label name, the presenter focus and full-frame zoom, and the undrawn first frame in `build_comp.mjs`; the word-count window (15 percent; wider only with a presenter clip; the receipt; step 5 refusing a wider window without a clip, an overlap limit other than 6 and a words file whose times collapsed); the theme file and the folder guard of `build_comp.mjs` (every bad value, the protected folders, a folder with foreign files, a folder it built itself); loopback pages in the plan and `--allow-host`; `make_spec.py`; the sample's `make-inputs.sh` refusing a script file with no clip; and static checks (the manifest and the tools it lists, `acceptance.json`, no drift of the two copied files, no private path, no cache folder). `test_end_to_end.py` runs the five step files' own bash blocks: step 1 with the real `b-reel-breakdown` and `b-audio`; step 2 with the real `b-page-capture` refusing a numeric address; step 3 with the real `b-heygen` against the fake server (one paid create, no key in any file or output, a clip of the person's own skipping HeyGen, a failed render keeping its record); step 4's build; and step 5 with the real `b-qa-gate` on a stand-in reel (looks, a "no" answer, a missing answer, a swapped file, a reel longer than the narration). One test captures a page from a local `http.server` with the real `b-page-capture` and `--allow-host 127.0.0.1`, and builds the project from that picture; it is skipped by name when there is no Chrome. A test that needs ffmpeg or node is skipped, by name, when it is missing. The render test is skipped by name: it needs the pinned HyperFrames install, which tests never download.

## 8. Sample

[`examples/sample-run/`](examples/sample-run/) is one run of all five steps on 2026-11-28 (macOS, Apple silicon) on **made-up inputs only**: a reference reel made with ffmpeg (seven hard-cut shots of flat shapes and a computer voice), our own script, a presenter clip that is the synthetic mannequin clip of this repository with a computer voice reading the script, and three made-up pages served on `127.0.0.1`. It used the real whisper.cpp, the real `b-page-capture` with Chrome, the pinned HyperFrames render and the real `b-qa-gate`. It holds the breakdown, the script, the plan, the capture receipt, the receipts of the word window and the overlap limit, the scorecards, `verify.json`, a 20-tile sheet of the reel and a 540x960 preview of it. No real person, no real voice and no third-party page is in it. Its README lists every command, what the agent looked at and every deviation; this run found three faults, fixed in this recipe (section 10).

A private run of the same recipe, on our own presenter clip and real public pages, also passed on the same day. Its media is not kept (it shows a real face and voice and pages that belong to others); its facts are in the sample's README.

## 9. Terms used by CFW Social

These belong to CFW Social's order format. Outside CFW Social you can ignore them.

- **`manifest.json`**: the order format listing inputs, steps, saves and checks. Its deliverable kind here is `video`, 1080x1920, 9:16.
- **`uses.tools`, `uses.providers`, `uses.optionalProviders`**: what a step needs. HeyGen is listed as optional for step 3, because a clip of the person's own replaces it. The blocks a step calls are named in `SKILL.md` (`dependsOn`) and in section 3, not in the manifest.
- **Save**: a file a step writes to `saves/` under an id (`breakdown`, `reel`).
- **Check ids** such as `plan_valid`, `local_only`, `qa_gate`, `delivery`: labels under which the order records a result. Each step file says what to check.
- **`canAsk` and `needs_input.json`**: how a step asks for a missing input.

## 10. Limits and known gaps

What ran, and what did not.

- **What ran end to end, twice, on 2026-11-28 (macOS, Apple silicon).**
  - *The sample (made-up inputs, kept in `examples/sample-run/`).* The five steps ran in five separate folders with `prior/` copies: whisper.cpp 1.8.4 with `ggml-base.en.bin`; the real `b-reel-breakdown` on a made-up reel (7 shots); `b-page-capture` with Google Chrome 158 on 5 page pictures of 3 made-up pages served on `127.0.0.1`; a presenter clip made from the synthetic mannequin clip and a computer voice (so no HeyGen call); `build_comp.mjs`; HyperFrames 0.7.5 with its pinned headless Chrome 131 (render 47.9 s for 24.4 s, 732 frames); the real `b-qa-gate` with five looks answered by the same agent that built the reel; and `verify_final.py`. Everything printed PASS.
  - *A private run (real clip, real pages, no media kept).* The same recipe, before this round of fixes, on our own presenter clip and real public pages: a reference of 45.6 s with 19 shots; 11 page pictures captured in 31 s; a 61.8 s reel rendered in about 125 s; `VERIFY: PASS`; the gate `PASS` with pass=16 fail=0 after five looks answered "yes" by the same agent. Its word window was widened to 0.25, because the recording was 18 percent longer than the reference.
- **Found by those runs and fixed here** (each has a test): the word window refused a recording 18 percent over the reference (now a visible, bounded widening, section 3); a recording made before the plan has its own beats (`--beat-starts`, and step 4 now says when to use it); a speech tool wrote "Cloud" for Claude (`--script`); a landscape clip left the presenter card black (`--presenter-focus-y`, `--fullframe-zoom`); frame 0 was half drawn; the plan recipe's capture script sent `V02` to a block that takes lower case ids; a hint list gave 14 words one start time (step 3 says to run again without it, and `verify_outputs.py` refuses such a file); and a plan could not name a page served on this computer (now `http://127.0.0.1:PORT` with `--allow-host`).
- **Also run:** the whole test suite in section 7. It ran the real `b-reel-breakdown` scripts on a synthetic reference, the real `b-audio` with a fake speech tool, the real `b-heygen` against a fake server, the real `b-page-capture` with Chrome on a page served from `127.0.0.1`, `build_comp.mjs` with node, `b-hyperframes`'s own local-only check on what `build_comp.mjs` wrote, and the real `b-qa-gate` on a stand-in reel. Everything passed except one test that is skipped by name (the render).
- **The tests do not render.** The unit tests never install HyperFrames, so the render test is skipped by name. The render was run in the two runs above, and frames of it were seen. Not checked by a person: whether the presenter video stays in step with the voice over the whole reel, and how the page cards scroll in motion (the agent looked at stills).
- **The ffmpeg way was not run and is not part of the steps.** The same reel could be made with the effects `e-page-scroll` and `e-selected-card` and the `b-reel-premium` captions, joined with ffmpeg. This recipe does not describe it as a path. Do not mix it with the HyperFrames way in one reel.
- **Not run at all:** a paid HeyGen render, a HeyGen avatar through step 4, a real reference reel made by someone else, a real bot, a larger whisper model, Windows, Linux, and any run under CFW Social. The manifest names `macos` under `needs.os`, and the steps are bash.
- **Neither run used a HeyGen avatar.** A 9:16 HeyGen avatar needs neither `--presenter-focus-y` nor `--fullframe-zoom`. The sample's clip is portrait; the private run's clip was landscape and needed both.
- **The sample's voice is a computer voice.** Its sound ended 2.2 s before its picture, and whisper.cpp heard the made-up name "Tagnest" as "tainest" when the hint list was left out. A real recording is different.
- **The word window assumes the script is written to the budget.** A recording made first can be longer or shorter than the reference. The window may be wider only with a `presenter_clip` (section 3), and a person should check that the reel still keeps the reference's shape. The per-beat budget matters too: when a beat of the voice starts more than half a second from the stretched plan, write `--beat-starts` (step 4).
- **Page cards of dense pages are small on a phone.** Headings and code lines are sharp, but paragraphs are hard to read at 1080 wide. Choose a narrow window and a stronger zoom (up to 2) for a page whose body text matters.
- **The speech tool's hint list takes 30 words.** It cannot hold every name in a long script, and it can spoil the word times (above). `--script` keeps the label names right, but a cue word the narration does not say is placed at the planned time and counted in the receipt.
- **Only four kinds of visual are built.** A reference with text cards, title cards over media, or filmed b-roll cannot be remade as is: `check_plan.py` refuses those visuals. The bot changes them to a kind that is built.
- **A page card needs its picture.** A failed capture is only a warning in step 2, but step 4 refuses to build a page card with no picture, naming the visual. Chrome saves a picture even for an error page or a login wall, so the bot must look at every picture. A tall page is cut at the capture height (10000 px at the default), and a short page leaves white below it.
- **Pages are the bot's claim.** The schema checks that each address is a plain https address (or `http://127.0.0.1:PORT`, captured only with `--allow-host`); it cannot check that the page exists or shows what the plan needs. The bot is told to open each one first.
- **The names on label cards are the narration's words.** By default a label's name is the first words said at the start of the visual, which can be a filler word. The bot should read the receipt and give a `label_name` when it is not the item's name.
- **The pill and the captions follow the narration only when it says the words.** A cue the narration does not say is still shown, at the planned time, and the receipt counts it (`caption_cues_not_found_in_narration`; the sample has one). The captions are never checked against the face by a machine; that is a look the bot answers.
- **Fonts.** The project names one font family, with `local()` fonts only (the renderer would otherwise ask a font service on the network). The default is `Helvetica Neue`, then `Helvetica`, then `Arial`, then the generic sans. The font must be installed where the render runs. A font a brand supplies is third-party: name its licence in the report.
- **The presenter video is copied twice** (see section 4). A long 1080x1920 narration makes a large project folder.
- **The narration sets the length.** The plan's length is only a guide. A narration more than 30 percent from it is reported in step 3; a new narration at another speed is a new paid render, so ask first.
- **The labels are the bot's judgement.** `shot_type`, `made_with` and the rest come from looking at three frames. Another bot can answer differently. Confidence is capped at 0.9.
- **The schema is numbers and labels, not proof.** `breakdown.json` holds only numbers and fixed labels, but numbers can carry a short hidden message if someone sets out to do that. The six-word check can be beaten by typing tricks, and it does not guard the on-screen text. A person should read the script and the plan.
- **A failed clean-up cannot be repaired in place.** The reference is deleted even when the scan finds a leak, so the scan cannot run again. Start step 1 again in a fresh folder (the sample did this once, to change its script).
- **People and likeness.** The script is uploaded to HeyGen, whose retention policy was not checked. Use only an avatar and voice of a person who agreed. A clip must be of the person, or of someone who agreed.
- **Visual ids and `b-page-capture`.** The block accepts lower case ids only, so `capture_pages.py` (here and in the plan recipe) sends `V02` as `v02`, saves `v02.png` and keeps `V02` in the receipt.
- **Latin script only, one language.**
