# b-page-capture

Full-page screenshots of public web pages, taken with headless Chrome. A reel plan names the pages. This block makes one picture of each, so a recipe can scroll or crop it as media.

## What it does

```text
work/pages.json                      public https pages, at most 20
   |  check every page (https, public host, safe id) BEFORE any Chrome starts
   v
one Chrome per page, fresh empty profile, killed after a timeout
   |
   v
work/captures/<id>.png  +  work/captures.json  (+ work/captures-sheet.jpg)
```

- Every page is checked first. If one page is refused, nothing runs and nothing is written.
- One Chrome run per page. Each run has its own temporary profile inside the work folder. It is deleted after the run.
- It writes only inside the work folder (the folder it is run from). Every file goes through a temporary name, is refused if the target is a symbolic link, and is checked to be inside the work folder afterwards.
- No key, no cookie, no login, no reuse of any browser profile.

## Interface

One entry point: `scripts/capture.py` (Python 3.10 or newer, standard library only).

```text
python3 blocks/b-page-capture/scripts/capture.py --pages work/pages.json --outdir work/captures \
  --contact-sheet work/captures-sheet.jpg
```

`pages.json` is a list of objects with exactly the keys `id` and `url`:

```json
[ {"id": "studio", "url": "https://github.com/cfw-social/cfw-studio"},
  {"id": "topic", "url": "https://github.com/topics/claude-code-plugin"} ]
```

| Argument | Required | Meaning |
|---|---|---|
| `--pages FILE` | yes | The list above, inside the work folder, up to 64 KB and 20 pages. |
| `--outdir DIR` | yes | Folder for `<id>.png`, inside the work folder. It may not be the work folder itself. A link that leads outside is refused. |
| `--index FILE` | no | Where to write `captures.json`. Default: `captures.json` beside `--outdir` (so `work/captures` gives `work/captures.json`). Inside the work folder. |
| `--width N` | no | Window width in CSS pixels, 200 to 3000. Default 1280. |
| `--height N` | no | Window height in CSS pixels, 400 to 16000. Default 5000. `height x scale` may not pass 16384, which is Chrome's limit. |
| `--scale N` | no | Device scale factor, 1 to 3. Default 2. |
| `--wait-ms N` | no | Virtual time Chrome gives the page to load, 0 to 30000. Default 4000. |
| `--timeout S` | no | Seconds before one Chrome run is killed, 10 to 300. Default 60. |
| `--chrome PATH` | no | Chrome or Chromium program. Default: see "Finding Chrome". |
| `--allow-host HOST` | no | `127.0.0.1` or `localhost` only. Lets that host be captured over plain http. For the tests and for a page the person runs on their own machine. Repeatable. |
| `--contact-sheet FILE` | no | A `.jpg` inside the work folder. A tile of the top of every capture, labelled by id. Needs ffmpeg. |

Environment: `CHROME_BIN` is read (see below). On Windows it also reads `ProgramFiles`, `ProgramFiles(x86)` and `LOCALAPPDATA`, only to find Chrome. Nothing else.

Exit codes: `0` done | `1` failed (Chrome failed or timed out on at least one page) | `2` bad usage or a refused page or path | `3` Chrome is missing.

On exit 1 the pages that worked are still written. `captures.json` then holds a `failed` list of `{id, reason}` beside `pages`.

### Finding Chrome

First match wins. A path that is given but missing is exit 3. It does not fall through to the next place.

| Order | Place |
|---|---|
| 1 | `--chrome` |
| 2 | `CHROME_BIN` |
| 3, macOS | `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`, then `/Applications/Chromium.app/Contents/MacOS/Chromium` |
| 3, Linux | `google-chrome`, `chromium`, `chromium-browser` on `PATH` |
| 3, Windows | `chrome.exe` under `%ProgramFiles%`, `%ProgramFiles(x86)%` and `%LOCALAPPDATA%` (`Google\Chrome\Application`), then `%LOCALAPPDATA%\Chromium\Application` |

Nothing found is exit 3 with the list of places tried.

## Outputs

`<outdir>/<id>.png` and `captures.json`:

```json
{ "capture_version": 1,
  "pages": [ { "id": "studio", "url": "https://github.com/cfw-social/cfw-studio", "file": "work/captures/studio.png",
               "width": 2560, "height": 10000, "sha256": "e26a...", "bytes": 3016668,
               "chrome": "Google Chrome 158.0.8127.89", "captured_at": "2026-11-28T15:18:24Z" } ] }
```

- `file` is relative to the work folder. `chrome` is the version string Chrome gave at run time, or `not reported`.
- The picture is `width x scale` by `height x scale`. A page shorter than the window leaves white below it.
- The contact sheet is a `.jpg`, up to five tiles across. Each tile is the top of one capture, in `captures.json` order. If ffmpeg has no `drawtext` filter the tiles have no labels, and the script says so. If ffmpeg is not installed the sheet is skipped with a one-line note, and the exit code is still 0.

## Safety

The rules are checked before any Chrome starts. A refused page is exit 2 and the line names the page.

| Rule | Detail |
|---|---|
| https only | `http` works only for `--allow-host`. `file:`, `data:`, `javascript:` and every other scheme are refused. |
| Standard port | An https page must use port 443. |
| No user name or password in the url | Refused. |
| Host names only | An IP address is refused, and so is any numeric form of one: a host whose last label is a number, in decimal or as `0x` and hex digits (`2130706433`, `0x7f.1`, `127.1`, `0xc0.0xa8.1.1`). A real name made only of the letters a to f, such as `bad.cafe`, ends in a word and is allowed. So are `localhost`, `*.localhost`, `*.local` and `*.internal`. |
| The name must resolve to public addresses | It is resolved with `getaddrinfo` before launch. A name that fails to resolve is refused. A name with any address in `127.0.0.0/8`, `10/8`, `172.16/12`, `192.168/16`, `169.254/16`, `::1`, `fe80::/10`, other private, reserved or multicast ranges, or an IPv4-mapped private address is refused. |
| Chrome keeps to the checked address | The first IPv4 address (the first address, when the name has no IPv4 address) is passed to Chrome with `--host-resolver-rules`, so a name cannot change its answer between the check and the load. |
| Page id | `[a-z0-9][a-z0-9-]{0,40}`, no repeats. It becomes the file name. |
| Paths | `--pages`, `--outdir`, `--index` and `--contact-sheet` must resolve inside the work folder. A target that is a symbolic link is never written through. |
| Fresh profile | A new empty profile per page, deleted after. No cookie or login is ever present. |
| Time | One Chrome run is killed (with its child processes on macOS and Linux) after `--timeout` seconds. |
| Output text | Messages are one line. Control characters are removed. No traceback. |

Limits that remain, said plainly:

- The address check covers the page's own host. Chrome follows redirects and loads whatever the page embeds. A public page that redirects, or embeds something, from a private address is not stopped by this block. Run it on a machine where that does not matter, or inside a network that blocks private ranges.
- The address check treats a NAT64 address (`64:ff9b::/96`, an IPv6 address that wraps an IPv4 one) as an ordinary public IPv6 address. One that wraps a private IPv4 address passes as public. This only matters on a network that runs NAT64 and a resolver that synthesizes such addresses.
- A host name is refused as numeric only by its last label being a number. A name Chrome reads in another odd way is not covered by that rule; the resolved addresses are still checked.
- A saved picture does not prove the page loaded. Chrome also saves a picture of its own error page, a login wall or a cookie banner. Look at the contact sheet.
- Chrome's own sandbox is left on. As the root user on Linux, Chrome refuses to start without `--no-sandbox`. This block does not add it. Run as a normal user.

## Network

| Who | Where | Why |
|---|---|---|
| Chrome | Each https page listed in `pages.json`, and whatever those pages embed (scripts, fonts, images, trackers) | To draw the page. Chrome fetches what the page asks for. That is its normal page load. |
| This script | Name lookup (DNS) for each listed host | To check the addresses before launch. |
| Nothing else | | No other host. No key is read. No cookie or profile is reused. |

A capture is a copy of a public page. The person may use it only under that page's own terms. A recipe that posts it should say where it came from.

## Tools and versions

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10 or newer; run with 3.15 only | Standard library only. |
| Google Chrome or Chromium | Read at run time with `--version` and written to `captures.json`. Run with Google Chrome 158.0.8127.89. | Needs the `--headless=new` mode (Chrome 112 or newer). Older versions are untested. |
| ffmpeg | 8.1, optional | Only for `--contact-sheet`. `drawtext` is needed for the labels. |

## Used by

- `r-reel-remake-plan`: step 3 takes one picture of each plan page, served on `127.0.0.1`. That step needs this block. Step 2 can also capture the public pages the plan names into `saves/captures/`; a failed capture is a warning there, not a failed step.
- `r-reel-remake`: step 2. It captures the pages the plan names. The reel then scrolls them as page cards.

Recipe templates live under `recipes/`. A recipe calls this block as `../../blocks/b-page-capture/scripts/capture.py`.

## Proof

Where this README does not say, it reads "not recorded".

| What | Status | Detail |
|---|---|---|
| Automated tests | 48 tests, 1 of them real Chrome, as of 2026-11-28 | `python3 -I -m unittest discover -s blocks/b-page-capture/test -v`, from the repository root. The real-Chrome test serves a page on 127.0.0.1 and skips by name when no Chrome is found. |
| Run on which operating systems | macOS (Apple silicon) only; Linux and Windows not run | Python 3.15.2, ffmpeg 8.1, Google Chrome 158.0.8127.89. The Linux and Windows search paths are tested as lists, not run. |
| Run on real public pages | yes, 2 pages, 2026-11-28 | `github.com/topics/claude-code-plugin` gave 2560x10000, 3,016,668 bytes, 3.2 s. `github.com/cli/cli` gave 2560x10000, 1,984,642 bytes, 2.9 s. About 6.6 s for the whole run with the contact sheet. Both tiles showed the real pages with labels. Defaults used (1280 wide, 5000 high, scale 2, 4000 ms). |
| Run with a real provider account | no provider | No key, no account, no cookie. |
| Used in a real start-to-finish recipe run | yes, 2026-11-28 | `r-reel-remake` step 2 captured 11 public GitHub pages in one run, 31 s in all, with Google Chrome 158 (private run on a real presenter clip; every picture was opened and looked at). The sample in `recipes/r-reel-remake/examples/sample-run/` is a second run on our own made-up pages. |
| Checked pages that need a login, a cookie banner or heavy scripts | not recorded | Only the two public GitHub pages above were tried. |

## Tests

No account, no network. Names are resolved by a stand-in, Chrome is a small fake program, and one test uses the real Chrome on a local page.

```sh
python3 -I -m unittest discover -s blocks/b-page-capture/test -v
```

Run from the repository root. The real-Chrome test needs Chrome or Chromium and skips when none is found. The contact sheet test needs ffmpeg and skips without it.

## Sources

None. This block was written for CFW Studio. It uses no outside code or text.
