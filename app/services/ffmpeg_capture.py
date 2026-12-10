"""Supervised FFmpeg segment capture for explicit local/OBS-compatible inputs.

The caller supplies FFmpeg input arguments (for example a local file, OBS
Media Source/RTMP endpoint, or platform capture device). No shell is used.
"""
from __future__ import annotations

import csv
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Sequence

from app.services.live_capture import CaptureBufferError, RollingCaptureBuffer


class LiveCaptureError(RuntimeError):
    """Raised when an FFmpeg capture session cannot start or continue."""


def build_capture_command(ffmpeg: str, input_args: Sequence[str], directory: Path,
                          segment_seconds: int, list_path: Path) -> list[str]:
    """Build a shell-free FFmpeg segment-muxer command for an explicit input."""
    if not input_args or any(not isinstance(item, str) or not item for item in input_args):
        raise ValueError("Explicit FFmpeg input arguments are required.")
    if segment_seconds < 2 or segment_seconds > 60:
        raise ValueError("Capture segments must be between 2 and 60 seconds.")
    pattern = str(directory / "capture-%06d.mkv")
    return [ffmpeg, "-hide_banner", "-nostats", *input_args, "-map", "0", "-c", "copy",
            "-f", "segment", "-segment_time", str(segment_seconds),
            "-reset_timestamps", "1", "-segment_format", "matroska",
            "-segment_list", str(list_path), "-segment_list_type", "csv", "-y", pattern]


class FFmpegLiveCapture:
    """Run FFmpeg in the background and index completed segments into a bounded buffer."""

    def __init__(self, buffer: RollingCaptureBuffer, input_args: Sequence[str], *,
                 segment_seconds: int = 5, ffmpeg_path: str | None = None,
                 poll_seconds: float = 0.5,
                 on_segment: Callable[[object], None] | None = None,
                 on_error: Callable[[str], None] | None = None):
        if poll_seconds < 0.1:
            raise ValueError("Capture polling interval must be at least 0.1 seconds.")
        self.buffer = buffer
        self.input_args = tuple(input_args)
        self.segment_seconds = segment_seconds
        self.ffmpeg_path = ffmpeg_path or shutil.which("ffmpeg")
        self.poll_seconds = poll_seconds
        self.on_segment = on_segment
        self.on_error = on_error
        self.list_path = buffer.directory / "capture-segments.csv"
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._indexed: set[str] = set()
        self._started_at: float | None = None
        self._lock = threading.RLock()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self) -> None:
        with self._lock:
            if self.running:
                raise LiveCaptureError("A capture session is already running.")
            if not self.ffmpeg_path:
                raise LiveCaptureError("FFmpeg was not found. Install FFmpeg and restart VODRIFT.")
            if self.list_path.exists():
                self.list_path.unlink()
            command = build_capture_command(self.ffmpeg_path, self.input_args,
                                            self.buffer.directory, self.segment_seconds,
                                            self.list_path)
            try:
                self._process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                                 stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL, shell=False)
            except OSError as exc:
                raise LiveCaptureError(f"Could not start FFmpeg: {exc}") from exc
            self._started_at = time.monotonic()
            self._stop.clear()
            self._thread = threading.Thread(target=self._monitor, name="VODRIFT-LiveCapture", daemon=True)
            self._thread.start()

    def save_recent_moment(self, seconds: float = 30, label: str = "Live moment"):
        """Pin the most recent fully finalized capture range."""
        if seconds <= 0:
            raise ValueError("Moment length must be positive.")
        if self._started_at is None:
            raise LiveCaptureError("No capture session has started.")
        self._index_completed_segments()
        end_time = max((item.end_time for item in self.buffer.segments), default=0.0)
        start_time = max(0.0, end_time - float(seconds))
        try:
            return self.buffer.save_moment(start_time, end_time, label)
        except CaptureBufferError as exc:
            raise LiveCaptureError(f"No completed segment is available for that moment yet: {exc}") from exc

    def stop(self, timeout: float = 10.0) -> None:
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            try:
                if process.stdin:
                    process.stdin.write(b"q\n")
                    process.stdin.flush()
                process.wait(timeout=max(0.1, timeout))
            except (OSError, subprocess.TimeoutExpired):
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._index_completed_segments()
        self._process = None
        self._thread = None

    def _monitor(self) -> None:
        while not self._stop.wait(self.poll_seconds):
            process = self._process
            self._index_completed_segments()
            if process is None or process.poll() is not None:
                code = None if process is None else process.returncode
                if code not in (0, None) and self.on_error:
                    self.on_error(f"FFmpeg capture stopped with exit code {code}.")
                return

    def _index_completed_segments(self) -> None:
        if not self.list_path.exists():
            return
        try:
            with self.list_path.open("r", encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
            for row in rows:
                if len(row) != 3:
                    continue
                filename, raw_start, raw_end = row
                if filename in self._indexed:
                    continue
                path = (self.buffer.directory / filename).resolve()
                if path.parent != self.buffer.directory or not path.is_file():
                    continue
                try:
                    segment = self.buffer.add_segment(path, float(raw_start), float(raw_end))
                except (ValueError, CaptureBufferError) as exc:
                    if self.on_error:
                        self.on_error(f"Could not index capture segment {filename}: {exc}")
                    self._indexed.add(filename)
                    continue
                self._indexed.add(filename)
                if self.on_segment:
                    self.on_segment(segment)
        except (OSError, csv.Error) as exc:
            if self.on_error:
                self.on_error(f"Could not read FFmpeg segment index: {exc}")
