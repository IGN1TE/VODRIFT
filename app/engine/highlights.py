"""Local-first candidate highlight detection using audio activity.

The baseline detector needs FFmpeg only. Optional faster-whisper transcription can
add speech-aware context, but is deliberately lazy-loaded and never required.
"""
from __future__ import annotations
import json, math, shutil, subprocess, tempfile, wave
from dataclasses import asdict, dataclass
from pathlib import Path

class HighlightError(RuntimeError):
    pass

@dataclass
class Highlight:
    start_seconds: float
    end_seconds: float
    score: float
    reason: str

def _extract_audio(source: Path, destination: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HighlightError("FFmpeg is required for audio analysis. Install it and add it to PATH.")
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(destination)],
        capture_output=True, text=True, timeout=3600, check=False,
    )
    if result.returncode != 0 or not destination.exists():
        raise HighlightError((result.stderr or "Could not extract audio from this recording.")[-1200:])

def _rms_windows(path: Path, window_seconds: float = 2.0) -> list[tuple[float, float]]:
    with wave.open(str(path), "rb") as audio:
        rate, width, channels = audio.getframerate(), audio.getsampwidth(), audio.getnchannels()
        if width != 2:
            raise HighlightError("Audio extraction did not produce 16-bit PCM.")
        samples_per_window = max(1, int(rate * window_seconds))
        result = []
        index = 0
        while True:
            raw = audio.readframes(samples_per_window)
            if not raw: break
            count = len(raw) // 2
            if not count: break
            import array
            values = array.array("h")
            values.frombytes(raw[:count * 2])
            if __import__("sys").byteorder != "little": values.byteswap()
            rms = math.sqrt(sum(float(x) * x for x in values) / count) / 32768.0
            result.append((index * window_seconds, rms))
            index += 1
        return result

def analyze_audio(source: Path, *, clip_seconds: float = 30.0,
                  max_results: int = 12, use_whisper: bool = False) -> list[Highlight]:
    source = Path(source)
    if not source.is_file(): raise HighlightError("The selected VOD file could not be found.")
    if clip_seconds <= 0 or max_results < 1: raise ValueError("clip_seconds and max_results must be positive.")
    with tempfile.TemporaryDirectory(prefix="vodrift-analysis-") as folder:
        wav_path = Path(folder) / "analysis.wav"
        _extract_audio(source, wav_path)
        windows = _rms_windows(wav_path)
    if not windows: return []
    levels = [level for _, level in windows]
    ordered = sorted(levels)
    median = ordered[len(ordered)//2]
    p90 = ordered[min(len(ordered)-1, int(len(ordered)*0.90))]
    peak = max(levels)
    candidates: list[Highlight] = []
    stride = max(1, int(clip_seconds // 2))
    span = max(1, int(clip_seconds // 2))
    for center_index in range(0, len(windows), stride):
        left = max(0, center_index - span // 2)
        right = min(len(windows), left + span)
        section = levels[left:right]
        if not section: continue
        avg = sum(section) / len(section)
        local_peak = max(section)
        # Reward sustained energy and peaks; do not rank uniformly loud recordings equally.
        relative = avg / max(median, 0.012)
        peak_ratio = local_peak / max(p90, 0.025)
        score = min(100.0, max(0.0, 55.0 * min(relative / 2.5, 1.0) + 45.0 * min(peak_ratio / 2.0, 1.0)))
        start = windows[left][0]
        end = min(windows[-1][0] + 2.0, start + clip_seconds)
        if end - start < 5: continue
        if avg < 0.008 and local_peak < 0.025: continue
        reasons = []
        if relative >= 1.5: reasons.append("above-average sustained audio")
        if peak_ratio >= 1.3: reasons.append("strong audio peak")
        if not reasons: reasons.append("audio activity")
        candidates.append(Highlight(round(start, 2), round(end, 2), round(score, 1), ", ".join(reasons)))
    # Merge heavily overlapping candidate windows, keeping the stronger one.
    candidates.sort(key=lambda item: item.score, reverse=True)
    selected: list[Highlight] = []
    for item in candidates:
        if all(item.end_seconds <= old.start_seconds or item.start_seconds >= old.end_seconds for old in selected):
            selected.append(item)
        if len(selected) >= max_results: break
    selected.sort(key=lambda item: item.start_seconds)
    return selected

def transcribe_optional(source: Path, *, model_size: str = "tiny", max_seconds: int = 600) -> list[dict]:
    """Optional speech transcription. Installs nothing automatically."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise HighlightError("Optional speech recognition is not installed. Install faster-whisper to enable it.") from exc
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg: raise HighlightError("FFmpeg is required for speech recognition.")
    with tempfile.TemporaryDirectory(prefix="vodrift-whisper-") as folder:
        audio = Path(folder) / "speech.wav"
        _extract_audio(Path(source), audio)
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(audio), vad_filter=True)
        output = []
        for segment in segments:
            if segment.start > max_seconds: break
            output.append({"start": round(segment.start,2), "end": round(segment.end,2),
                           "text": segment.text.strip()})
        return output

def save_highlights(highlights: list[Highlight], destination: Path) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps([asdict(item) for item in highlights], indent=2), encoding="utf-8")
    return destination
