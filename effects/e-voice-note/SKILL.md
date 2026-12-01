# e-voice-note

A voice-message bubble slides in and plays: the waveform fills as the playhead moves.

This folder is the CFW Studio catalog entry (`kind: effect`, variation `default`). The implementation is the shared `fx` package, effect `voice_note`, in [`../fx/effects/voice_note.py`](../fx/effects/voice_note.py). Run commands from `effects/` so `python -m fx` imports that package.

The `fx` package and this catalog entry are MIT licensed. See [the effects license note](../README.md#license).

## When to use

Use when a line should feel like a voice message. A bubble with a waveform, timer and a small face slides in and plays.

## Why a new effect

`chat_window` shows text messages around the clip. This is one voice-message bubble: a waveform fills as the playhead moves, and a round live crop of the face sits beside it. No existing effect draws a waveform.

## What it does

A light voice-message bubble slides in from the left (small overshoot) and plays.
It has a dark round play button (it shows a pause icon while playing), a waveform of thin bars, a timer and a round
accent send button. A playhead sweeps left to right: bars before it are dark, the rest grey, the bars at the
playhead bounce taller and a thin accent line marks it. The bubble slides out at the end.
pos: top-left of the bubble as fractions of the frame. bars: number of bars. levels: list of 0..1 bar heights
(default: a seeded speech-like shape; seed changes it). time_from: the timer starts at this many seconds and counts
real seconds once playing starts. avatar: a small round live crop of the subject's face beside the bubble.
label: text of the small pill under the bubble (empty text hides it). slide_in / slide_out: slide lengths as
fractions of the effect. accent: colour of the send button and the playhead.

## Steps

1. Read the inputs in `effect.yaml`. The required input is one video, `clip`. Optional `params` is a JSON object of the settings above. Optional `palette` is a preset name (`neutral-mono`, `navy-amber`), a path to palette JSON, or inline palette JSON.
2. From `effects/`, apply the effect with the shared package. `--start` and `--end` are seconds; frames outside that window pass through, and audio is kept.

```bash
python -m fx apply \
  --effect voice_note \
  --in "$CLIP" \
  --out "$OUT" \
  --palette neutral-mono \
  --size 1080x1920 \
  --params '{"label": "Voice note"}'
```

From the repository root, prefix the same command with `PYTHONPATH=effects`.

The procedural subject, with no downloaded models and no real footage, is `examples/assets/synthetic_mannequin.mp4` (path relative to `effects/`). The chroma key matches that clip:

```bash
python -m fx apply \
  --effect voice_note \
  --in examples/assets/synthetic_mannequin.mp4 \
  --out /tmp/voice_note.mp4 \
  --palette neutral-mono \
  --size 360x640 \
  --backend chroma \
  --seg '{"chroma_hue": 290, "chroma_tol": 22, "chroma_subject": "key"}' \
  --params '{"label": "Voice note"}'
```

`ensemble`, `mediapipe`, and `u2net` need the weights from `../scripts/download_models.sh`. Those binaries stay out of git. `chroma` needs no weights.

3. Write the treated video to the `treated_clip` output.
4. Compare it with the sample in `PREVIEW.md`. Rebuild synthetic samples from `effects/` with `python examples/make_samples.py`.

Python API, with `effects/` on `PYTHONPATH`:

```python
import fx
fx.apply_effect('voice_note', "in.mp4", "out.mp4", palette="neutral-mono", params={"label": "Voice note"})
```

## Defaults

```json
{
  "pos": [
    0.04,
    0.05
  ],
  "bars": 34,
  "levels": null,
  "time_from": 0.0,
  "avatar": true,
  "label": "Voice note",
  "seed": 3,
  "slide_in": 0.15,
  "slide_out": 0.12,
  "accent": "accent"
}
```

## Checks

- The overlay is a generic drawing with no app or system marks.
- The whole story plays inside the effect window, and it fades or slides away at the end.
- The output duration matches the source.
