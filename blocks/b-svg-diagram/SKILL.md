# b-svg-diagram

Make one clean, standalone SVG picture for any subject: a flowchart, a structural cut-away, an illustrative sketch, an icon, an infographic or a chart. You draw it (or lay it out with `svg_make.py`), then `svg_check.py` must pass before you deliver.

## When to use

A recipe step or an order needs a diagram or a simple vector picture, and it must stay crisp, readable in light and dark mode, and safe to place anywhere. Not for photos, 3D, or anything that needs gradients, shadows or filters.

## Inputs

Take these from the order or the recipe. Ask nothing the order already answers.

| Input | Values | Notes |
|---|---|---|
| `brief` | text | What the picture shows and why. One or two sentences. |
| `kind` | `flowchart`, `structural`, `illustrative`, `icon`, `chart` | An infographic is a `structural` or `illustrative` picture with labels. |
| `labels` | list of text, optional | The exact words to show. Sentence case. |
| `ramps` | up to 3 of `teal amber coral blue`, optional | Each ramp carries one meaning. Gray is neutral and free. |
| `data` | list of `{label, value}`, `chart` only | Plain numbers. Never invent values. |
| `theme` | `auto` (default) | The picture follows the viewer's light or dark mode. There is no fixed background. |

## Steps

Run from the work folder. Pass paths as separate arguments. Never build a command from order or brand text.

1. **Pick the route.**
   - `flowchart` or bar `chart`: write a spec (see `examples/flowchart.spec.json`, `examples/chart.spec.json`), then
     `python3 ../../blocks/b-svg-diagram/scripts/svg_make.py --spec work/spec.json --out work/diagram.svg`
   - `structural`, `illustrative`, `icon`: draw by hand, starting from the matching file in `examples/`. Reuse its `<style>` block and `defs` untouched (`svg_kit.wrap_svg` writes them). Do not hand-write colours.
2. **Check it.** `python3 ../../blocks/b-svg-diagram/scripts/svg_check.py work/diagram.svg --json work/svg-check.json --png work/diagram.png`
3. **Retry once.** On exit 1, read each `ERROR` line (rule, element, fix), repair exactly those elements, and run the check again. If it still fails, stop. Do not loosen a rule, edit the checker, or deliver. Report the remaining errors.
4. **Look at the PNG** (exit 0 only). Ask: can every label be read, does any line touch a word, does the picture show the real mechanism? If not, treat it as a failure and use your one retry.
5. **Deliver** the `.svg`. The metadata is `meta` in `work/svg-check.json` (viewBox, height, ramps used, text and shape counts) plus the title and description.

## House rules (the checker enforces the mechanical ones)

- **Canvas.** `viewBox="0 0 680 H"`. H is the lowest element plus 24px (16 to 48 allowed). No background rectangle: the canvas is transparent.
- **Text.** Every `<text>` has a class: `th` (14px, labels), `ts` or `sub` (12px, subtitles and notes). No other sizes. Sentence case. Colour comes from the class, never inline.
- **Style.** Flat fills. Strokes 0.5px on shapes, at most 1px on connectors and axes. No gradients, filters, shadows, masks, images, scripts or opacity tricks.
- **Colour.** At most three colour ramps besides gray, each meaning one thing. Use the ramp class on a group: `<g class="c-teal"><rect class="shape" .../><text class="th">...</text></g>`. If two or more colour ramps appear, add one line of legend: `<g class="legend">` with a swatch and a 12px note for each.
- **Dark mode.** All colours live in the one `<style>` block, with a `@media (prefers-color-scheme: dark)` block. Text must reach 4.5:1 against its box (or the page) in both modes.
- **Labels.** Put labels in clear margin with a dashed `leader` line to the part. A line never crosses a word. Text in a box must fit with 4px to spare: box width = longest label + 32px (`svg_kit.box_width`).
- **Connectors.** Class `conn`, `fill="none"`, `marker-end="url(#arrow)"`. They run through the gaps between boxes and never cross one. A route that needs to cross a box means the layout is wrong: move the boxes.
- **Positions.** Absolute coordinates. Only `translate()` on groups. No `rotate`, `scale` or `matrix`.
- **Accessibility.** One `<title>` (two to four words) and one `<desc>` (one sentence).

## Drawing guidance by kind

- **flowchart:** one direction only (top to bottom). Edges join neighbouring rows; add a step instead of skipping a row. Decisions are boxes with two labelled exits.
- **structural:** a cut-away or side view. Draw the layers as stacked rectangles, label each layer in the right margin.
- **illustrative:** a few flat shapes that show what the thing is. Keep to the parts that matter, not every detail. Use gray for the object and one ramp for the part you are explaining.
- **icon:** one centred glyph, one ramp, no text. Keep strokes at 0.5px and shapes simple.
- **chart:** bars are drawn by `svg_make.py`. Values print at the bar end. The axis is one thin line. One ramp unless a colour carries a meaning, with a legend if it does.

## Checks

"Done" means `svg_check.py` exits 0, the PNG was looked at, and the file is under 512 KB. A warning (for example Title Case) does not block, but fix it when you can.
