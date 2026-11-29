# b-svg-diagram

A general-purpose SVG maker for any subject: flowcharts, structural cut-aways, illustrative sketches, icons, infographics and bar charts. The bot draws the picture (or lays it out with a script), and a checker refuses anything that breaks the house rules.

```text
 brief + kind + labels/data
          |
   flowchart / chart ----> svg_make.py (spec -> layout) ---+
   structural / illustrative / icon -> bot draws by hand --+
                                                           v
                                              svg_check.py  --exit 1--> fix, retry once
                                                  | exit 0
                                                  v
                          diagram.svg + svg-check.json (+ diagram.png preview)
```

This block is a template. A recipe calls it as `../../blocks/b-svg-diagram/`.

## Interface

Plain Python, standard library only. Run from the work folder. Every path must be inside it and not a link.

| Entry point | Arguments | Reads | Writes | Exit codes |
|---|---|---|---|---|
| `scripts/svg_make.py` | `--spec FILE.json` `--out FILE.svg` `[--meta FILE.json]` | the spec (64 KB at most) | `--out`, `--meta` | 0 written, 2 bad spec or unsafe path |
| `scripts/svg_check.py` | `FILE.svg` `[--json OUT.json]` `[--png OUT.png]` | the SVG (512 KB at most) | `--json`, `--png` | 0 pass, 1 rules failed, 2 bad usage or unsafe path, 3 `--png` asked and `rsvg-convert` missing |
| `scripts/svg_kit.py` | a module, not run | | | |

Exit codes follow [../README.md](../README.md). The PNG preview needs `rsvg-convert` (librsvg), which is optional; without it exit 3 means "checked and passed, no preview".

## What the checker enforces

| Rule | Meaning |
|---|---|
| `xml` | Well-formed, SVG namespace, no DOCTYPE or ENTITY |
| `viewbox`, `height` | `0 0 680 H`; H is the lowest element plus 16 to 48 px |
| `forbidden` | No gradients, filters, masks, patterns, images, scripts, animation, external links |
| `inline-colour`, `inline-style`, `unclassed` | Colours come only from classes in the `<style>` block |
| `stroke` | No stroke over 1.5 px (0.5 for shapes, 1 for lines is the norm) |
| `text-class`, `text-size` | Every text is classed and 12 or 14 px |
| `text-fit`, `text-overlap`, `text-crossed`, `bounds` | Text fits its box, no two texts overlap, no line or box edge crosses text, nothing leaves the canvas |
| `connector-fill`, `connector-cross` | Connectors have `fill="none"` and never cross a box |
| `ramp`, `ramp-count`, `legend` | Known ramps only, at most three beyond gray, a one-line legend when two or more appear |
| `dark-mode`, `contrast` | A dark `@media` block, no background rectangle, text 4.5:1 in both modes |
| `a11y` | `<title>` and `<desc>` present |
| `transform` | Only `translate()` |

Warnings do not fail the run (for example Title Case text). Text size is an estimate from a character-width table, kept a little generous; it is not a font measurement, so the PNG look is still part of the steps in `SKILL.md`.

## Limits

- `svg_make.py` lays out top-to-bottom flowcharts (edges must join neighbouring rows, no cycles, rows must fit 640 px) and horizontal bar charts. Everything else is hand-drawn and only checked.
- Curves are bounded by their control points. Connectors made of curves are not tested for crossing boxes.
- The contrast check assumes a white page (`#FFFFFF`) in light mode and `#1A1A18` in dark mode.

## Examples

`examples/` holds one checked golden file per kind: `flowchart`, `chart` (both rebuilt from their `.spec.json` by a test), `structural`, `illustrative`, `icon` (hand-drawn).

## Proof

| What | Status | Detail |
|---|---|---|
| Automated tests | 39 tests, as of 2026-11-28 | `python3 -m unittest discover -s blocks/b-svg-diagram/test`, from the repository root. No network, no media tools. |
| Run on which operating systems | macOS (Apple silicon) only; Linux and Windows not run | Python 3.15.2 on one Apple-silicon Mac. |
| Run with a real provider account | no provider | No network, no key. |
| Used in a real start-to-finish recipe run | no | No recipe calls this block yet. The five examples were rendered once to PNG with `rsvg-convert` and looked at. |
| Checked against browsers | not recorded | Dark mode rules are checked by script, not in a browser. |
