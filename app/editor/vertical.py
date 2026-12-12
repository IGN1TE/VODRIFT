"""Vertical short-form rendering and subtitle helpers powered by FFmpeg."""
from __future__ import annotations
import math, shutil, subprocess, tempfile
from pathlib import Path
from app.engine.ffmpeg_encoding import run_h264_with_fallback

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
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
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
    if not source.is_file():
        raise EditError("The selected source video does not exist.")
    if not math.isfinite(start_seconds) or not math.isfinite(duration_seconds):
        raise EditError("Clip start and duration must be finite numbers.")
    ffmpeg = shutil.which("ffmpeg")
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
        timeout = max(240, int(duration_seconds * 12))
        def command_for(encoder: str) -> list[str]:
            codec_options = (["-preset", "p4", "-cq", str(crf), "-b:v", "0"]
                             if encoder == "h264_nvenc"
                             else ["-preset", preset, "-crf", str(crf)])
            return [ffmpeg, "-hide_banner", "-y", "-ss", str(start_seconds), "-i", str(source),
                    "-t", str(duration_seconds), "-map", "0:v:0", "-map", "0:a?",
                    "-vf", vf, "-c:v", encoder, *codec_options,
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(destination)]
        try:
            result = run_h264_with_fallback(ffmpeg, command_for, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise EditError("FFmpeg timed out before the vertical clip finished rendering.") from exc
        except OSError as exc:
            raise EditError(f"Could not start FFmpeg: {exc}") from exc
        except RuntimeError as exc:
            raise EditError(str(exc)[-3000:]) from exc
        if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
            raise EditError((result.stderr or "FFmpeg could not render the vertical clip.")[-1800:])
        return destination
    finally:
        temp_dir.cleanup()

def layered_filter_graph(width: int = 1080, height: int = 1920, *,
                        layout: str = "floating", background: str = "blur",
                        facecam_width: int = 420, margin: int = 48) -> str:
    """Return a validated FFmpeg filter graph for gameplay plus a separate facecam input.

    Inputs: [0:v] gameplay, [1:v] facecam. Each video input is split before
    reuse so FFmpeg never attempts to consume the same input pad twice.
    """
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise EditError("Output dimensions must be positive even numbers.")
    if layout not in {"floating", "split"}:
        raise EditError("Layout must be floating or split.")
    if background not in {"blur", "solid", "zoom"}:
        raise EditError("Background must be blur, solid or zoom.")
    if facecam_width < 160 or facecam_width > width - margin * 2:
        raise EditError("Facecam width is outside the supported range.")
    if margin < 0 or margin * 2 >= min(width, height):
        raise EditError("Invalid facecam margin.")

    if background == "blur":
        bg = (f"[0:v]split=2[bgsrc][gamesrc];"
              f"[bgsrc]scale={width}:{height}:force_original_aspect_ratio=increase,"
              f"crop={width}:{height},boxblur=20:10[bg]")
    elif background == "solid":
        bg = (f"[0:v]split=1[gamesrc];"
              f"color=c=black:s={width}x{height}[bg]")
    else:
        bg = (f"[0:v]split=2[bgsrc][gamesrc];"
              f"[bgsrc]scale={width}:{height}:force_original_aspect_ratio=increase,"
              f"crop={width}:{height}[bg]")

    if layout == "split":
        half = height // 2
        return (bg + ";"
                f"[gamesrc]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"scale={width}:{half}[game];"
                f"[1:v]scale={width}:{half}[face];"
                f"[bg][game]overlay=0:0[tmp];"
                f"[tmp][face]overlay=0:{half},format=yuv420p")

    face_h = int(facecam_width * 9 / 16)
    x, y = width - facecam_width - margin, margin
    return (bg + ";"
            f"[gamesrc]scale={width}:{height}:force_original_aspect_ratio=decrease[fg];"
            f"[1:v]scale={facecam_width}:{face_h}[face];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[tmp];"
            f"[tmp][face]overlay={x}:{y},format=yuv420p")

def render_layered_vertical_clip(source: Path, facecam: Path, destination: Path,
                                 start_seconds: float, duration_seconds: float, *,
                                 facecam_start_seconds: float | None = None,
                                 layout: str = "floating", background: str = "blur",
                                 captions: list[dict] | None = None,
                                 width: int = 1080, height: int = 1920,
                                 preset: str = "veryfast", crf: int = 21) -> Path:
    """Render gameplay and a separate facecam recording as independent video layers."""
    source, facecam, destination = Path(source), Path(facecam), Path(destination)
    if not source.is_file() or not facecam.is_file():
        raise EditError("Gameplay and facecam source files must both exist.")
    if not math.isfinite(start_seconds) or not math.isfinite(duration_seconds):
        raise EditError("Clip start and duration must be finite numbers.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise EditError("FFmpeg is required and must be available on PATH.")
    facecam_start_seconds = start_seconds if facecam_start_seconds is None else facecam_start_seconds
    if not math.isfinite(facecam_start_seconds) or facecam_start_seconds < 0:
        raise EditError("Facecam start must be a finite, zero-or-greater timestamp.")
    if start_seconds < 0 or duration_seconds <= 0:
        raise EditError("Clip start must be zero or greater and duration must be positive.")
    graph = layered_filter_graph(width, height, layout=layout, background=background)
    temp = tempfile.TemporaryDirectory(prefix="vodrift-layered-")
    try:
        filters = graph
        if captions:
            srt = write_srt(captions, Path(temp.name) / "captions.srt")
            escaped = str(srt.resolve()).replace("\\", "/").replace(":", "\\:")
            filters = filters.replace(",format=yuv420p", f",subtitles='{escaped}',format=yuv420p")
        destination.parent.mkdir(parents=True, exist_ok=True)
        timeout = max(240, int(duration_seconds * 12))
        def command_for(encoder: str) -> list[str]:
            codec_options = (["-preset", "p4", "-cq", str(crf), "-b:v", "0"]
                             if encoder == "h264_nvenc"
                             else ["-preset", preset, "-crf", str(crf)])
            return [ffmpeg, "-hide_banner", "-y", "-ss", str(start_seconds), "-i", str(source),
                    "-ss", str(start_seconds), "-i", str(facecam), "-t", str(duration_seconds),
                    "-filter_complex", filters.replace("format=yuv420p", "format=yuv420p[outv]"),
                    "-map", "[outv]", "-map", "0:a?", "-c:v", encoder, *codec_options,
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                    str(destination)]
        try:
            result = run_h264_with_fallback(ffmpeg, command_for, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise EditError("FFmpeg timed out before the layered vertical clip finished rendering.") from exc
        except OSError as exc:
            raise EditError(f"Could not start FFmpeg: {exc}") from exc
        except RuntimeError as exc:
            raise EditError(str(exc)[-3000:]) from exc
        if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
            raise EditError((result.stderr or "FFmpeg could not render layered vertical video.")[-1800:])
        return destination
    finally:
        temp.cleanup()
