# Prepare the footage

Check the avatar video and lift its voice out as a wav the effects step can lay back under the pictures. No provider call.

## You receive

- `prior/talking_head.mp4` from step 0.

## You must produce

- `saves/talking_head.mp4`: the same picture and voice, 9:16, about 20 to 60 seconds, audio present.
- `saves/voice_track.wav`: the voice only, for the effects recipe.
- `saves/duration.json`: `{"duration": N}` in seconds, for the plan step.

## How

```bash
mkdir -p work saves
ffprobe -v error -show_entries format=duration:stream=codec_type,width,height -of json prior/talking_head.mp4 > work/probe.json
python3 -c 'import json; p=json.load(open("work/probe.json")); json.dump({"duration": float(p["format"]["duration"])}, open("saves/duration.json","w"))'
ffmpeg -y -i prior/talking_head.mp4 -vn -ac 1 -ar 48000 saves/voice_track.wav
cp prior/talking_head.mp4 saves/talking_head.mp4
```

Read `work/probe.json` and `saves/duration.json`. Fail the step if there is no audio stream, the picture is not portrait, or the duration is under 20 seconds or over 60 seconds. Do not trim the voice. Do not normalise it here; the avatar's voice is the bed. The duration number comes from ffprobe, not from the brief.
