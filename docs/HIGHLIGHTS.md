# Audio highlight detection

VODRIFT's first detector looks for changes in audio energy across a local recording.

## How it works
1. FFmpeg extracts mono 16 kHz PCM audio to a temporary folder.
2. The detector measures short-window RMS energy.
3. Sustained loudness and peaks are compared with the recording's own baseline.
4. It returns non-overlapping candidate ranges with a 0–100 heuristic score and a short explanation.
5. VODRIFT saves the candidates as JSON in the configured output directory.

The temporary WAV is removed after analysis. The original video is not modified.

## Run from Python
```python
from pathlib import Path
from app.engine.highlights import analyze_audio, save_highlights

candidates = analyze_audio(Path("stream.mp4"), clip_seconds=30, max_results=12)
save_highlights(candidates, Path("highlights.json"))
```

## Optional speech recognition
Install `requirements-optional-ai.txt` to add faster-whisper. The transcription helper uses CPU int8 mode and is not loaded unless explicitly called. The current desktop action uses the lightweight audio detector only.

## Limitations
Audio spikes can indicate shouting, game effects, music or noise. They do not reliably identify kills, clutches, jokes or emotional reactions on their own. The detector is intended to shortlist moments for human review. Future iterations can combine speech, game telemetry/visual signals and creator feedback.
