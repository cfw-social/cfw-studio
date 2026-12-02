# Preview

Variation `default`. A 3 second sample of the procedural mannequin clip (`../examples/assets/synthetic_mannequin.mp4`, a drawn figure, no real person) in a selected card, 540 by 960, with the slide-up entrance.

[Sample](../examples/samples/selected_card.mp4)

Two stills: at 0.1 s the card is low and faded in, and at 2.5 s it is in place with the border and handles.

```text
 0.1 s                      2.5 s
 +------------------+       +------------------+
 |                  |       |                  |
 |                  |       |                  |
 |                  |       |  o------o------o |
 |   (faint card,   |       |  |  clip card  | |
 |    sliding up)   |       |  o             o |
 |                  |       |  |             | |
 |                  |       |  o------o------o |
 +------------------+       +------------------+
```

Rebuild it from `effects/`:

```bash
python3 e-selected-card/scripts/selected_card.py --in examples/assets/synthetic_mannequin.mp4 \
  --out examples/samples/selected_card.mp4 --size 540x960 --crf 30 --enter slide-up:0.35 --position 50%,20% --handles 8
```
