# Highlight detection

VODRIFT's baseline detector analyzes audio activity from a local recording.

## Audio analysis
1. FFmpeg extracts mono 16 kHz PCM audio to a temporary folder.
2. The detector measures short-window RMS energy.
3. Sustained loudness and peaks are compared with the recording's own baseline.
4. It returns non-overlapping candidate ranges with a 0–100 heuristic score and a short explanation.
5. VODRIFT can save candidate timestamps to JSON.

The temporary WAV is removed after analysis. The original video is not modified.

## Optional speech cues
Install `requirements-optional-ai.txt` to add faster-whisper. The transcription helper uses CPU int8 mode and is lazy-loaded. The local pipeline can use transcript text and simple excitement phrase matches to modestly adjust candidate ranking and provide timestamped caption segments to the vertical renderer.

Speech phrases are weak signals, not semantic understanding. A phrase such as “no way” can occur in an uninteresting moment, and exciting gameplay may contain no speech.

## Run from Python
```python
from pathlib import Path
from app.engine.highlights import analyze_audio, save_highlights

candidates = analyze_audio(Path("stream.mp4"), clip_seconds=30, max_results=12)
save_highlights(candidates, Path("highlights.json"))
```

## Limitations
The current detector does not reliably identify kills, clutches, jokes or reactions. It does not yet inspect game HUDs, kill feeds or controller/game telemetry. Treat its results as a shortlist for human review, not confirmed highlights.
