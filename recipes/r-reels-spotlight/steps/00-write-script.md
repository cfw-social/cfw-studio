# Write a script to film, if there is no video

This recipe is built on a video of the person talking. This step makes sure there is one.

- The order has a video: there is nothing to write. Save a short note and go on.
- The order has no video: your bot looks the topic up, writes a script here on this computer, and asks the
  person to film it. CFW's servers do none of this work.

It makes no paid call. `$BLOCKS_DIR/b-script/SKILL.md` says how to look things up, how to write the draft and how to ask.
Read it before part 3.

## You receive

- `inputs/talking_head/`: the video, when the person sent one.
- `inputs/cta/`: the call to action, when the person typed one.
- `brief.json`: the request (`intent`) and the brand.

## You must produce

- `saves/script_note.json`: says the video is there, and holds the script when you wrote one.

## How

### 1. The video is there

```bash
mkdir -p work saves || exit 1
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" save --as video --video inputs/talking_head || exit 1
```

The step is done, and an answered `needs_input.json` is gone. Exit 1 means the folder does not hold exactly one video.
With no video, go on with part 2 or 3. When the person typed an answer there instead, read it. If they want the script
changed, do part 3 again and add `--person-text inputs/talking_head` to `check`.

### 2. No video, and the person has their own words

The person already has a script (it is in `intent`), or says the video is coming. Do not write another one. Ask for the
video, then stop with no saves. Write `needs_input.json`:

```json
{ "inputId": "talking_head", "reason": "Please add your video: you talking to the camera for 20 to 60 seconds.", "count": 1 }
```

Do the same when neither the request nor the brand's notes name a topic.

### 3. No video, and no script

Follow parts 1 to 3 of the `b-script` page and write `work/script_draft.json`. The video may be 20 to 60 seconds long
and people speak at different speeds, so keep it to 55 to 125 words. Write it for this person to say to the camera.

```bash
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" check --min-words 55 --max-words 125 --person-text inputs/cta || exit 1
python3 "$BLOCKS_DIR/b-script/scripts/script_note.py" ask --kind film --input talking_head || exit 1
```

`ask` writes `needs_input.json` with the whole script in the question. Stop there, with no saves, and keep `work/`
until the video comes. Then run part 1: the note keeps the script beside the video, so step 02 can spell names the
way the script does. If `work/` is gone by then, part 1 still works. The captions follow what the person really said.

## Checks

- `video_ready`: the note was written, so exactly one video is there.
- `facts_have_sources`: `check` printed `SCRIPT: PASS` for a script you wrote, and you read each line yourself for a
  claim with no source. With no script from you, there is nothing to check: the words are the person's own.

Apply the Facts rule in `steps/_shared.md` to every line written here. A page you found yourself is not named in the
brief. Its fact may go in only because the person reads the script, with the page's name, before saying it.
