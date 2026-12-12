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
        # The monitor and manual Save Moment action can both index the same CSV.
        # Serialize indexing so each finalized segment emits exactly one callback.
        self._index_lock = threading.RLock()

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
        # This is called by both the monitor thread and the UI-triggered save path.
        # Keep the read/check/index/callback sequence atomic to prevent duplicate
        # notifications and races on the shared _indexed set.
        with self._index_lock:
            self._index_completed_segments_locked()

    def _index_completed_segments_locked(self) -> None:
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


def _concat_quote(path: Path) -> str:
    """Quote a local path for FFmpeg's concat demuxer file syntax."""
    value = str(path.resolve())
    if "\n" in value or "\r" in value:
        raise LiveCaptureError("Capture paths cannot contain line breaks.")
    return "'" + value.replace("'", "'\\''") + "'"


def export_saved_moment(buffer: RollingCaptureBuffer, moment_id: str,
                        output_path: str | Path, *, ffmpeg_path: str | None = None,
                        timeout: float = 600) -> Path:
    """Assemble a pinned moment into a standalone MP4 using FFmpeg.

    The saved range is trimmed against the first retained segment's source
    timeline. Existing outputs are never overwritten; failed partial exports
    are removed. This runs synchronously and should be called from a job worker.
    """
    executable = ffmpeg_path or shutil.which("ffmpeg")
    if not executable:
        raise LiveCaptureError("FFmpeg was not found.")
    moments = {item.moment_id: item for item in buffer.moments}
    moment = moments.get(moment_id)
    if moment is None:
        raise LiveCaptureError("Saved moment was not found.")
    paths = buffer.moment_paths(moment_id)
    if not paths:
        raise LiveCaptureError("Saved moment has no retained segments.")
    output = Path(output_path).expanduser().resolve()
    if output.exists():
        raise LiveCaptureError("The selected export path already exists; choose a new filename.")
    output.parent.mkdir(parents=True, exist_ok=True)
    concat_file = buffer.directory / f"moment-{moment_id}.concat.txt"
    first_segment = next(item for item in buffer.segments if item.segment_id == moment.segment_ids[0])
    offset = max(0.0, moment.start_time - first_segment.start_time)
    duration = moment.end_time - moment.start_time
    completed = False
    try:
        concat_file.write_text("".join(f"file {_concat_quote(path)}\n" for path in paths), encoding="utf-8")
        command = [executable, "-hide_banner", "-loglevel", "error", "-f", "concat",
                   "-safe", "0", "-i", str(concat_file), "-ss", f"{offset:.3f}",
                   "-t", f"{duration:.3f}", "-map", "0:v:0", "-map", "0:a?",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                   "-c:a", "aac", "-movflags", "+faststart", str(output)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                                check=False, shell=False)
        if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
            detail = (result.stderr or "FFmpeg produced no output.").strip()[-1200:]
            raise LiveCaptureError(f"Moment export failed: {detail}")
        completed = True
        return output
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LiveCaptureError(f"Moment export could not complete: {exc}") from exc
    finally:
        concat_file.unlink(missing_ok=True)
        # Never leave a partial output that looks like a completed clip.
        if not completed:
            output.unlink(missing_ok=True)
