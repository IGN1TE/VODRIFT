"""Local FFmpeg-based visual activity detector.

This is a lightweight visual-motion signal, not a gameplay-event classifier.
It samples small grayscale frames and reports unusually active intervals. It
uses FFmpeg already required by VODRIFT and adds no model downloads/dependencies.
"""
from __future__ import annotations

import shutil
import statistics
import subprocess
from pathlib import Path

from app.engine.detectors import Detection


class VisualActivityError(RuntimeError):
    pass


class FfmpegVisualActivityAdapter:
    name = "ffmpeg_visual_activity"
    version = "1.0"
    # Imported lazily by the registry; the adapter is only registered when opted in.
    from app.engine.detector_adapters import DetectorCapability
    capability = DetectorCapability(
        ("visual_activity",),
        ("video",),
        requires_gpu=False,
        description="Low-resolution frame-difference activity; not semantic gameplay recognition.",
    )

    def __init__(self, *, sample_fps: float = 0.5, width: int = 96,
                 height: int = 54, minimum_confidence: float = 0.35) -> None:
        if not 0 < sample_fps <= 2 or width < 16 or height < 16:
            raise ValueError("Invalid visual sampling configuration.")
        if not 0 <= minimum_confidence <= 1:
            raise ValueError("minimum_confidence must be between 0 and 1.")
        self.sample_fps = sample_fps
        self.width = width
        self.height = height
        self.minimum_confidence = minimum_confidence

    def is_available(self) -> bool:
        return shutil.which("ffmpeg") is not None

    def detect(self, media_path: str, context=None) -> list[Detection]:
        source = Path(media_path)
        if not source.is_file():
            raise VisualActivityError("The source video could not be found.")
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise VisualActivityError("FFmpeg is not installed or is not on PATH.")
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(source),
            "-an", "-sn", "-vf",
            f"fps={self.sample_fps},scale={self.width}:{self.height}:flags=area,format=gray",
            "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
        ]
        try:
            completed = subprocess.run(
                command, capture_output=True, timeout=3600, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise VisualActivityError("Visual analysis timed out after one hour.") from exc
        if completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace")[-1000:]
            raise VisualActivityError(detail or "FFmpeg could not decode video frames.")

        frame_size = self.width * self.height
        raw = completed.stdout
        frame_count = len(raw) // frame_size
        if frame_count < 3:
            return []
        frames = [
            raw[index * frame_size:(index + 1) * frame_size]
            for index in range(frame_count)
        ]
        differences = []
        for previous, current in zip(frames, frames[1:]):
            differences.append(sum(abs(a - b) for a, b in zip(previous, current)) / frame_size)

        baseline = statistics.median(differences)
        deviations = [abs(value - baseline) for value in differences]
        mad = statistics.median(deviations)
        threshold = max(5.0, baseline + max(3.0, 2.5 * mad))
        active = [value >= threshold for value in differences]

        results = []
        index = 0
        sample_period = 1.0 / self.sample_fps
        while index < len(active):
            if not active[index]:
                index += 1
                continue
            start_index = index
            peak = differences[index]
            while index + 1 < len(active) and active[index + 1]:
                index += 1
                peak = max(peak, differences[index])
            end_index = index
            # A single isolated frame is usually a cut/transition, not a sustained event.
            if end_index - start_index + 1 >= 2:
                strength = max(0.0, min(1.0, (peak - threshold) / max(12.0, threshold * 2)))
                confidence = max(self.minimum_confidence, min(0.95, 0.35 + strength * 0.6))
                start = start_index * sample_period
                end = (end_index + 2) * sample_period
                results.append(Detection(
                    start_seconds=start,
                    end_seconds=end,
                    kind="visual_activity",
                    confidence=confidence,
                    evidence=f"Elevated frame-to-frame visual change (peak {peak:.1f}/255)",
                    source="ffmpeg_frame_difference",
                    detector_version=self.version,
                    metadata={
                        "sample_fps": self.sample_fps,
                        "frame_size": [self.width, self.height],
                        "baseline_change": round(baseline, 3),
                        "threshold": round(threshold, 3),
                    },
                ))
            index += 1
        return results
