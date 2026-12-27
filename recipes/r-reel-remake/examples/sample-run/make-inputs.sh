#!/bin/bash
# Makes the three synthetic inputs of this sample: no real person, no real voice, no real brand.
# Run it on a Mac (it uses the built-in `say` voice and ffmpeg): make-inputs.sh WORKDIR [SCRIPT_FILE CLIP_FILE]
# This sample's own command, from the top of the CFW Studio repository:
#
#   bash recipes/r-reel-remake/examples/sample-run/make-inputs.sh WORKDIR \
#     recipes/r-reel-remake/examples/sample-run/script.md effects/examples/assets/synthetic_mannequin.mp4
#
# The clip is in that repository, not in this recipe folder. A saved copy of the recipe does not hold it.
# WORKDIR gets reference.mp4 (the reference reel), presenter_clip.mp4 (made only when you give the
# script file and the clip: a voice reads the script over the clip) and pages/ (the three made-up pages
# to serve with `python3 -m http.server 8765 --bind 127.0.0.1 --directory WORKDIR/pages`).
set -eu
OUT="${1:?give a work folder}"
SCRIPT_FILE="${2:-}"
CLIP_FILE="${3:-}"
if [ -n "$SCRIPT_FILE" ] && [ ! -f "$CLIP_FILE" ]; then
  echo "Give the clip file after the script file. It was not given, or there is no file with that name." >&2
  exit 2
fi
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT/pages"
cp "$HERE"/pages/*.html "$OUT/pages/"
T="$(mktemp -d)"

# the reference reel: seven hard-cut shots of flat colour and simple shapes, 21 s, and a say voice
cat > "$T/voice.txt" <<'TXT'
Here are three small habits that keep a garden tidy. Number one, water early. Morning water sinks in before the sun can steal it. Number two, mulch every bed. A thin layer of bark keeps the soil cool and the weeds low. Number three, prune a little each week. Short visits beat one big cleanup. Try one habit this week and follow along for more.
TXT
say -v Samantha -r 158 -o "$T/ref.aiff" -f "$T/voice.txt"
D=(3.2 3.0 3.0 3.0 3.0 3.0 2.8)
COL=(0x2a5d9f 0xe8e4d8 0x2f7a5b 0xe8e4d8 0x9a4a2e 0x2f7a5b 0x2a5d9f)
for i in 0 1 2 3 4 5 6; do
  case $i in
    0|6) vf="drawbox=x=300:y=520:w=480:h=900:color=0xf0c070:t=fill,drawbox=x=420:y=360:w=240:h=240:color=0xf0c070:t=fill" ;;
    1|3|5) vf="drawbox=x=90:y=250:w=900:h=720:color=0xffffff:t=fill,drawbox=x=90:y=250:w=900:h=60:color=0x445566:t=fill,drawbox=x=300:y=1250:w=480:h=620:color=0xf0c070:t=fill,drawbox=x=420:y=1060:w=240:h=200:color=0xf0c070:t=fill" ;;
    *) vf="drawbox=x=90:y=300:w=900:h=1100:color=0xffffff:t=fill,drawbox=x=90:y=300:w=900:h=60:color=0x445566:t=fill,drawbox=x=150:y=420:w=780:h=60:color=0x2a5d9f:t=fill,drawbox=x=150:y=540:w=780:h=500:color=0xd8d8d8:t=fill" ;;
  esac
  ffmpeg -nostdin -v error -y -f lavfi -i "color=c=${COL[$i]}:s=1080x1920:r=30:d=${D[$i]}" -vf "$vf,format=yuv420p" -c:v libx264 -crf 20 "$T/s$i.mp4"
  echo "file 's$i.mp4'" >> "$T/list.txt"
done
ffmpeg -nostdin -v error -y -f concat -safe 0 -i "$T/list.txt" -c copy "$T/video.mp4"
ffmpeg -nostdin -v error -y -i "$T/video.mp4" -i "$T/ref.aiff" -filter_complex "[1:a]apad,aresample=48000[a]" \
  -map 0:v -map "[a]" -t 21 -c:v copy -c:a aac -b:a 128k -ac 2 "$OUT/reference.mp4"

# the presenter clip: a say voice reads OUR script over the clip you gave, looped
if [ -n "$SCRIPT_FILE" ]; then
  say -v Samantha -r 200 -o "$T/clip.aiff" -f "$SCRIPT_FILE"
  ffmpeg -nostdin -v error -y -stream_loop -1 -i "$CLIP_FILE" -i "$T/clip.aiff" -map 0:v -map 1:a -shortest \
    -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a aac -b:a 128k -ar 48000 -ac 2 "$OUT/presenter_clip.mp4"
fi
rm -rf "$T"
echo "made the inputs in $OUT"
