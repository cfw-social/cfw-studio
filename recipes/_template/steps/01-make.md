# Make the image

Replace this file with how your recipe makes the piece. Keep the headings below. Most step files in the other templates use them.

Apply the Facts rule in `steps/_shared.md` to every line written here.

## You receive

- `inputs/topic/topic.md`: what the piece should say.
- `brief.json`: `intent`, `targets`, `brand`.

No prior saves: this is the first step.

## You must produce

- `saves/image.png`: one image, exactly 1080 by 1080.

## How

`mkdir -p work saves`. Then write your own steps here, one numbered part each.

Read the topic and the brand text from files. Never put them on a command line.

## If you cannot proceed

This step may ask for `topic` (see `canAsk` in `manifest.json`). If the topic is missing or cannot be used, write `needs_input.json` as `steps/_shared.md` shows, and stop without writing a save.

A missing tool is a blocker. Name it and stop. Do not guess.

## Checks

- `image_dims`: `saves/image.png` is exactly 1080 by 1080.

`manifest.json` says how many times you may make it again when a check fails: `maxCheckRetries`, 2 here.
