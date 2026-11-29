# b-page-capture

Use when a reel plan names public web pages and you need a picture of each page to use as media.

1. Write `work/pages.json` in the work folder: `[{"id": "studio", "url": "https://github.com/cfw-social/cfw-studio"}]`. At most 20 pages. An id is lowercase letters, digits and `-`, up to 41 characters. Use only https pages you have already opened and found good.
2. Run from the work folder: `python3 <blocks>/b-page-capture/scripts/capture.py --pages work/pages.json --outdir work/captures --contact-sheet work/captures-sheet.jpg`.
3. Read `work/captures.json`. Each page has `file`, `width`, `height`, `sha256`, `bytes`, `chrome` and `captured_at`.
4. Open `work/captures-sheet.jpg` and look. Chrome saves a picture even when a page shows an error, a login wall or a cookie banner. A good exit code does not mean a good page. Capture again, or drop the page, if a tile looks wrong.

Rules:
- Exit 2 means the page or a path was refused (not https, a private or local address, a bad id, a path outside the work folder). Fix the plan. Never try another way to reach the page.
- Exit 3 means Chrome was not found. Tell the person to install Google Chrome or Chromium. Do not try another browser tool.
- Exit 1 with some pages done: `captures.json` lists them under `pages` and the rest under `failed`. Report the failed ones.
- Never log in, never pass a cookie, never reuse a person's browser profile. Each page gets a fresh empty profile that is deleted after.
- A capture is a copy of a public page. Use it only as that page's terms allow, and name the source in the post when the plan says to.
- The picture is always `width x scale` wide and `height x scale` tall (2560 by 10000 by default). A short page leaves white at the bottom. Pick the part you want by looking, then give that part as fractions of the image height to the effect that scrolls it.

Full interface: README.md.
