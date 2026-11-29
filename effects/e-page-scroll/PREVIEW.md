# Preview

Variation `default`. A 3 second sample on a drawn page (grey bars, no real site), 540 by 960, with a highlight box.

[Sample](../examples/samples/page_scroll.mp4)

Two stills from it: at 0.3 s the highlight is only part-way across, and at 1.5 s the page has scrolled and zoomed and the box is whole.

```text
 0.3 s                              1.5 s
 +--------------------------+       +--------------------------+
 | o o o  [ example.com/page ]       | o o o  [ example.com/page ]
 |--------------------------|       |--------------------------|
 | [dark header][ light bar]|       |   ======                 |
 |   ===========            |       | [=========wiped box===]  |
 |  [box..>   ]=======      |       |   ===========            |
 +--------------------------+       +--------------------------+
```

Rebuild it from `effects/` (the page image must be inside the folder you run from; delete it after):

```bash
ffmpeg -y -f lavfi -i "color=c=white:s=800x4000:d=1,format=gray,geq=lum='if(lt(Y,160),if(lt(X,200),90,225),if(lt(mod(Y,56),22)*gt(X,40)*lt(X,140+mod(floor(Y/56)*137,560)),170,247))'" -frames:v 1 page_demo.png
python3 e-page-scroll/scripts/page_scroll.py --in page_demo.png --out examples/samples/page_scroll.mp4 --duration 3 \
  --from-y 0.02 --to-y 0.12 --size 540x960 --url "example.com/page" --highlight 0.04,0.092,0.5,0.014 --crf 30
rm page_demo.png
```
