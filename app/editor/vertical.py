"""Vertical short-form rendering and subtitle helpers powered by FFmpeg."""
from __future__ import annotations
import shutil, subprocess, tempfile
from pathlib import Path

class EditError(RuntimeError):
    pass

def write_srt(segments: list[dict], destination: Path) -> Path:
    def stamp(seconds: float) -> str:
        millis = max(0, round(float(seconds) * 1000))
        hours, millis = divmod(millis, 3_600_000)
        minutes, millis = divmod(millis, 60_000)
        seconds, millis = divmod(millis, 1000)
        return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"
    lines = []
    for index, segment in enumerate(segments, 1):
        text = " ".join(str(segment.get("text", "")).split())
        if not text:
            continue
        start, end = float(segment["start"]), float(segment["end"])
        if start < 0 or end <= start:
            continue
        lines.extend([str(index), f"{stamp(start)} --> {stamp(end)}", text, ""])
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination

def render_vertical_clip(source: Path, destination: Path, start_seconds: float,
                         duration_seconds: float, *, width: int = 1080,
                         height: int = 1920, captions: list[dict] | None = None,
                         preset: str = "veryfast", crf: int = 21) -> Path:
    source, destination = Path(source), Path(destination)
    ffmpeg = shutil.which("ffmpeg")
    if not source.is_file():
        raise EditError("The selected source video does not exist.")
    if not ffmpeg:
        raise EditError("FFmpeg is required and must be available on PATH.")
    if start_seconds < 0 or duration_seconds <= 0:
        raise EditError("Clip start must be zero or greater and duration must be positive.")
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise EditError("Output dimensions must be positive even numbers.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    temp_dir = tempfile.TemporaryDirectory(prefix="vodrift-edit-")
    try:
        if captions:
            srt = write_srt(captions, Path(temp_dir.name) / "captions.srt")
            # FFmpeg filter paths require escaping drive-letter colons and backslashes on Windows.
            escaped = str(srt.resolve()).replace("\\", "/").replace(":", "\\:")
            vf += f",subtitles='{escaped}':force_style='FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=100'"
        command = [ffmpeg, "-hide_banner", "-y", "-ss", str(start_seconds), "-i", str(source),
                   "-t", str(duration_seconds), "-map", "0:v:0", "-map", "0:a?",
                   "-vf", vf, "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                   "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(destination)]
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=max(240, int(duration_seconds * 12)), check=False)
        if result.returncode != 0 or not destination.exists():
            raise EditError((result.stderr or "FFmpeg could not render the vertical clip.")[-1800:])
        return destination
    finally:
        temp_dir.cleanup()
