# e-code-body

The subject is rebuilt out of lines of code: a figure made of text on a dark room.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `code_body`, in [`../fx/effects/code_body.py`](../fx/effects/code_body.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when the topic is software, automation or data and the person should look like they are made of code.

## Why a new effect

`dot_mosaic` rebuilds the frame from dots. This builds the person from lines of code text in two sizes, lit by region, and dims the room. Text cells with their own lighting rule are not an option of a dot screen.

## Subject matte

Needed. Only the subject is rebuilt from text; the room is dimmed (see Matte below).

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings below. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect code_body \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect code_body \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/code_body.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('code_body', "in.mp4", "out.mp4", palette="neutral-mono", params={})
```

## Matte

Subject-aware effects need a subject matte. By default `fx` makes one with the segmentation backends (see [the effects README](../README.md#segmentation)). A model can drop part of the subject, for example a hand-held or desk microphone. Then pass a precomputed matte instead: `--matte matte.mp4` on `python -m fx apply`, or `"matte": "matte.mp4"` on a recipe segment. The matte is a video with the same timing and framing as the clip, white where the subject is (read from luma). Segmentation is skipped when it is given. To turn an alpha video into one: `ffmpeg -c:v libvpx-vp9 -i person.webm -vf alphaextract -pix_fmt yuv420p matte.mp4`. Add any part the model missed (a mic) by painting it white in that matte before you use it.

## Palette

Every colour this effect draws is a palette role. Precedence: the palette passed in the call (`--palette`, `apply_effect(..., palette=)`, or the recipe `palette`), then a brand palette (`{bg, fg, accent}` or `{primary, secondary, accent}`), then the navy-amber default for any role still missing. `neutral-mono` is the other built-in preset. A brand's `primary` is its colour, not the text colour. A colour parameter may be a role name or a `#hex` override for that one parameter.

## Defaults

```json
{
  "code": "const scene = {\n  \"zoom\": 1.2, \"ease\": \"out\", \"hold\": 0.4,\n  \"layers\": [ \"back\", \"mid\", \"front\" ],\n  \"blur\": { \"radius\": 6, \"steps\": 3 },\n  \"tint\": [ 0.82, 0.74, 0.55 ],\n};\nfunction frame(t, speed = 2.5) {\n  const k = Math.min(1, t / speed);\n  if (k > 0.5) { scene.zoom += k * 0.02; }\n  for (let i = 0; i < scene.layers.length; i++) {\n    draw(scene.layers[i], { x: i * 12, y: k * 40 });\n  }\n  return scene.hold ? k : 1 - k;\n}\nlet queue = items.filter(a => a.ready).map(a => a.id);\nexport default { frame, queue, version: \"0.3.1\" };",
  "tint": [
    "paper",
    "hot"
  ],
  "saturation": 1.6,
  "contrast": 1.0,
  "dim": 0.85,
  "coarse": 28,
  "fine": 95,
  "scroll": 3.0,
  "scan": "accent",
  "scan_lines": 0.05,
  "intro": 0.3,
  "fine_at": 0.3,
  "out_at": 0.8
}
```

`code` is any text; it repeats to fill the figure and reads line by line. `tint` is `"source"` (colours from the picture) or two colours, one for cells above the chin and one for the rest. `dim` sets how dark the room goes. The whole figure is there from the first frame in big, bright cells (cell brightness runs from 0.55 to full colour, with a slight glow) and a bright scan line passes over it from top to bottom; then small cells show the face (fine cells are lit by the rank of their brightness inside the head and inside the body, after a local contrast boost, so the figure is bright however dark the clothing is, while eyes, brows, beard and folds stay the darkest cells), then the real picture returns. Tabs draw as spaces and characters outside plain ASCII draw as `?`. `coarse` and `fine` are the number of cells along the short side. `scroll` is lines per second (0 = still).

## Checks

- The whole figure shows in big text from the first frame while a bright scan line passes over it, then small text shows the face clearly.
- The room is dark and the figure is the only bright part.
- At the end the real picture is back.
- The output duration matches the source.
