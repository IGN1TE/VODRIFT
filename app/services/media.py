"""Safe local media probing helpers. FFprobe is optional."""
from __future__ import annotations
import json, math, shutil, subprocess
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts"}

def probe_duration(path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe: return None
    try:
        result = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)], capture_output=True, text=True, timeout=15, check=False)
        if result.returncode != 0: return None
        value = json.loads(result.stdout).get("format", {}).get("duration")
        return float(value) if value is not None else None
    except (OSError, subprocess.TimeoutExpired, ValueError, json.JSONDecodeError):
        return None

def is_video_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES


def validate_clip_range(start: float, duration: float, media_duration: float | None = None) -> None:
    """Reject invalid clip ranges and ranges that run past a known source duration."""
    if not math.isfinite(start) or start < 0:
        raise ValueError("Clip start must be a finite, non-negative number of seconds.")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Clip duration must be a finite number greater than zero.")
    if media_duration is not None:
        if not math.isfinite(media_duration) or media_duration <= 0:
            raise ValueError("The source video duration could not be validated.")
        if start >= media_duration:
            raise ValueError(f"Clip start is past the end of the source video ({media_duration:.2f} seconds).")
        if start + duration > media_duration + 0.05:
            available = media_duration - start
            raise ValueError(f"That clip would run past the end of the source. Only {available:.2f} seconds remain.")
