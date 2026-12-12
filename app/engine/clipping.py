"""FFmpeg clip rendering from local VOD files."""
from __future__ import annotations
import math, shutil, subprocess
from pathlib import Path
from app.engine.ffmpeg_encoding import run_h264_with_fallback

class ClipError(RuntimeError):
    pass

def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None

def render_clip(source: Path, destination: Path, start_seconds: float, duration_seconds: float) -> Path:
    source, destination = Path(source), Path(destination)
    if not source.is_file(): raise ClipError("The selected local video file could not be found.")
    if not math.isfinite(start_seconds) or not math.isfinite(duration_seconds):
        raise ClipError("Clip start and duration must be finite numbers.")
    if not ffmpeg_available(): raise ClipError("FFmpeg is not installed or is not available on PATH.")
    if start_seconds < 0 or duration_seconds <= 0:
        raise ClipError("Clip start must be zero or greater and duration must be positive.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    timeout = max(180, int(duration_seconds * 8))
    def command_for(encoder: str) -> list[str]:
        codec_options = (["-preset", "p4", "-cq", "20", "-b:v", "0"]
                         if encoder == "h264_nvenc"
                         else ["-preset", "veryfast", "-crf", "20"])
        return ["ffmpeg", "-hide_banner", "-y", "-ss", str(start_seconds), "-i", str(source),
                "-t", str(duration_seconds), "-map", "0:v:0", "-map", "0:a?",
                "-c:v", encoder, *codec_options, "-c:a", "aac",
                "-movflags", "+faststart", str(destination)]
    try:
        result = run_h264_with_fallback("ffmpeg", command_for, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ClipError("FFmpeg timed out before the clip finished rendering.") from exc
    except OSError as exc:
        raise ClipError(f"Could not start FFmpeg: {exc}") from exc
    except RuntimeError as exc:
        raise ClipError(str(exc)[-3000:]) from exc
    if not destination.is_file() or destination.stat().st_size == 0:
        raise ClipError("FFmpeg reported success but did not create a usable clip.")
    return destination
