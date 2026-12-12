"""Shared H.264 encoder selection with safe NVIDIA-to-CPU fallback."""
from __future__ import annotations

import subprocess
from collections.abc import Callable


def ffmpeg_encoder_listing(ffmpeg_path: str) -> str:
    """Return FFmpeg's encoder list; an unavailable probe simply disables NVENC."""
    try:
        result = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout or ""


def run_h264_with_fallback(
    ffmpeg_path: str,
    command_builder: Callable[[str], list[str]],
    *,
    timeout: int,
    runner: Callable | None = None,
    encoder_listing: str | None = None,
):
    """Try NVENC only when FFmpeg advertises it, then retry with libx264."""
    runner = runner or subprocess.run
    listing = ffmpeg_encoder_listing(ffmpeg_path) if encoder_listing is None else encoder_listing
    errors: list[str] = []
    if "h264_nvenc" in listing:
        try:
            result = runner(
                command_builder("h264_nvenc"),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if result.returncode == 0:
                return result
            errors.append("h264_nvenc: " + (result.stderr or "encoding failed")[-1800:])
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"h264_nvenc: encoding failed: {exc}")

    try:
        result = runner(
            command_builder("libx264"),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        detail = f"CPU encoding timed out: {exc}"
        if errors:
            detail = f"{errors[-1]}; {detail}"
        raise RuntimeError(detail) from exc
    except OSError as exc:
        detail = f"Could not start CPU encoder: {exc}"
        if errors:
            detail = f"{errors[-1]}; {detail}"
        raise RuntimeError(detail) from exc
    if result.returncode != 0:
        cpu_error = "libx264: " + (result.stderr or "encoding failed")[-1800:]
        detail = "; ".join(errors + [cpu_error])
        raise RuntimeError(detail)
    return result
