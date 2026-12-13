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
In Settings, enable Whisper speech cues and save. Select a local recording in the library and choose **Find highlights**. Audio analysis covers the recording. Whisper checks the first 30 minutes for speech that can raise a candidate's score. The dialog lists matching phrases. The JSON report includes matched signals and up to 1,200 characters of transcript per candidate, so review it before sharing. To run without transcription, turn off Whisper and save.

Install `requirements-optional-ai.txt` to add faster-whisper. The dependency is optional and loaded only when speech analysis is explicitly enabled. The first transcription may download the selected Whisper model into the local model cache.

VODRIFT asks the installed CTranslate2 runtime which compute types are supported. It prefers CUDA FP16, then CUDA INT8/FP16 when available. If CUDA is unavailable or lacks those supported types, it falls back to CPU INT8, then CPU FP32. This is runtime capability detection, not a promise that every NVIDIA driver/CUDA/cuDNN installation will work. CTranslate2 must be installed with compatible GPU support and the system must have the required NVIDIA driver and CUDA/cuDNN libraries. If the optional runtime cannot initialize, the transcription job reports an actionable error; it does not silently pretend GPU acceleration succeeded.

The local pipeline can use transcript text and simple excitement phrase matches to modestly adjust candidate ranking and provide timestamped caption segments to the vertical renderer.

Speech phrases are weak signals, not semantic understanding. A phrase such as “no way” can occur in an uninteresting moment, and exciting gameplay may contain no speech.

## Optional scene-transition evidence

Install `requirements-optional-video.txt` to enable PySceneDetect. When **Scene intelligence** is enabled in Settings, VODRIFT runs its adaptive scene detector locally and records a short timestamped interval around each detected cut. The optional dependency is not installed by default and is reported as unavailable when missing.

Scene cuts are structural editing cues only. A camera cut, menu transition, or ordinary scene change is not necessarily exciting. VODRIFT keeps this signal separate so the ranker can correlate it with audio, speech, visual activity, and other available evidence. It does not treat scene cuts alone as confirmed highlights.

## Run from Python
```python
from pathlib import Path
from app.engine.highlights import analyze_audio, save_highlights

candidates = analyze_audio(Path("stream.mp4"), clip_seconds=30, max_results=12)
save_highlights(candidates, Path("highlights.json"))
```

## Hardware-accelerated rendering

Clip, vertical, and layered-vertical exports check whether the installed FFmpeg build advertises NVIDIA NVENC. When available, VODRIFT attempts H.264 NVENC using a quality-based constant-quality setting. If the GPU encoder cannot initialize or fails during rendering, the same export is retried with the existing `libx264` CPU settings. Systems without NVENC go directly to CPU encoding. An FFmpeg build listing NVENC does not guarantee a compatible NVIDIA GPU/driver is available; successful runtime initialization is the deciding check.

## Limitations
The current detector does not reliably identify kills, clutches, jokes or reactions. It does not yet inspect game HUDs, kill feeds or controller/game telemetry. Treat its results as a shortlist for human review, not confirmed highlights.
