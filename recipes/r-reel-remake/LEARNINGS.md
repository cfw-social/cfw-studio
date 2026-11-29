# r-reel-remake learnings

Lessons a new user can apply. Add a dated line when a run teaches something.

- 2026-11-28: `b-page-capture` takes lower case page ids only. A visual id such as `V02` must be sent as `v02`; the recipe's `capture_pages.py` does this and keeps the plan's id in the receipt.
- Open every page before the plan names it, and look at every picture after the capture. Chrome saves a picture of an error page or a login wall without complaint.
- Set the narration speed before the paid render. A voice that runs slow or fast changes the reel's length, and a new narration is a new charge.
- Put a media file where both the sub-composition's folder and the project folder can find it: the local-only check and the renderer resolve a path from different places.
- 2026-11-28: whisper.cpp 1.8.4 with a hint list once gave the last 14 words one start time, which ruins caption cues and beat starts. Look at the times; run `b-audio` again without the hint when more than five words share a start. A beat of the voice that starts more than half a second from the stretched plan needs `--beat-starts`.
