"""Bounded, local-first rolling capture segment and moment manager.

Capture backends (for example FFmpeg reading an explicitly configured OBS/local
source) write completed segments into this directory. This service owns indexing,
retention, durable moment markers and crash recovery; it never downloads Twitch VODs.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class CaptureBufferError(RuntimeError):
    """Raised when a segment or saved moment cannot be safely recorded."""


@dataclass(frozen=True)
class CaptureSegment:
    segment_id: str
    filename: str
    start_time: float
    end_time: float
    size_bytes: int
    added_at: float


@dataclass(frozen=True)
class SavedMoment:
    moment_id: str
    label: str
    start_time: float
    end_time: float
    segment_ids: tuple[str, ...]
    created_at: float


class RollingCaptureBuffer:
    """Manage finalized media segments with duration and disk limits.

    Segment timestamps are monotonic session seconds supplied by the capture
    backend. Saved moments pin their overlapping segments against retention.
    The caller can later hand a moment's segment paths to the normal editor.
    """

    MANIFEST_VERSION = 1

    def __init__(self, directory: str | Path, *, max_duration_seconds: float = 900,
                 max_bytes: int = 2 * 1024 * 1024 * 1024):
        if max_duration_seconds <= 0 or max_bytes <= 0:
            raise ValueError("Capture duration and disk limits must be positive.")
        self.directory = Path(directory).expanduser().resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.max_duration_seconds = float(max_duration_seconds)
        self.max_bytes = int(max_bytes)
        self.manifest_path = self.directory / "capture-manifest.json"
        self._lock = threading.RLock()
        self._segments: dict[str, CaptureSegment] = {}
        self._moments: dict[str, SavedMoment] = {}
        self._load_manifest()
        self._recover_orphans()
        self._prune()
        self._write_manifest()

    @property
    def segments(self) -> list[CaptureSegment]:
        with self._lock:
            return sorted(self._segments.values(), key=lambda item: item.start_time)

    @property
    def moments(self) -> list[SavedMoment]:
        with self._lock:
            return sorted(self._moments.values(), key=lambda item: item.created_at)

    @property
    def bytes_used(self) -> int:
        with self._lock:
            return sum(item.size_bytes for item in self._segments.values())

    def add_segment(self, path: str | Path, start_time: float, end_time: float) -> CaptureSegment:
        """Index one completed segment and enforce retention immediately."""
        candidate = Path(path).resolve()
        if candidate.parent != self.directory:
            raise CaptureBufferError("Capture segments must be written directly inside the buffer directory.")
        if not candidate.is_file() or candidate.name == self.manifest_path.name:
            raise CaptureBufferError("Completed capture segment does not exist.")
        if not (0 <= start_time < end_time):
            raise CaptureBufferError("Segment timestamps must be an increasing non-negative range.")
        size = candidate.stat().st_size
        if size <= 0:
            raise CaptureBufferError("Empty capture segments cannot be indexed.")
        with self._lock:
            segment_id = candidate.stem
            if segment_id in self._segments:
                existing = self._segments[segment_id]
                if existing.filename == candidate.name and existing.size_bytes == size:
                    return existing
                raise CaptureBufferError("A different segment already uses this identifier.")
            segment = CaptureSegment(segment_id, candidate.name, float(start_time),
                                     float(end_time), size, time.time())
            self._segments[segment_id] = segment
            self._prune(protect={segment_id})
            if not self._within_limits():
                self._segments.pop(segment_id, None)
                candidate.unlink(missing_ok=True)
                self._write_manifest()
                raise CaptureBufferError("Saved moments or disk limits leave no room for another segment.")
            self._write_manifest()
            return segment

    def save_moment(self, start_time: float, end_time: float, label: str = "Saved moment") -> SavedMoment:
        """Pin all retained segments overlapping a requested session-time range."""
        if not (0 <= start_time < end_time):
            raise CaptureBufferError("Moment timestamps must be an increasing non-negative range.")
        with self._lock:
            selected = tuple(sorted(
                item.segment_id for item in self._segments.values()
                if item.start_time < end_time and item.end_time > start_time
            ))
            if not selected:
                raise CaptureBufferError("No retained capture segments overlap that moment.")
            moment = SavedMoment(uuid.uuid4().hex, str(label).strip()[:120] or "Saved moment",
                                 float(start_time), float(end_time), selected, time.time())
            self._moments[moment.moment_id] = moment
            self._write_manifest()
            return moment

    def moment_paths(self, moment_id: str) -> list[Path]:
        with self._lock:
            moment = self._moments.get(moment_id)
            if moment is None:
                raise CaptureBufferError("Saved moment was not found.")
            missing = [segment_id for segment_id in moment.segment_ids if segment_id not in self._segments]
            if missing:
                raise CaptureBufferError("One or more saved moment segments are missing; recovery is incomplete.")
            return [self.directory / self._segments[segment_id].filename for segment_id in moment.segment_ids]

    def release_moment(self, moment_id: str) -> None:
        """Remove a saved marker so its segments may age out of the rolling buffer."""
        with self._lock:
            if moment_id not in self._moments:
                raise CaptureBufferError("Saved moment was not found.")
            del self._moments[moment_id]
            self._prune()
            self._write_manifest()

    def _pinned_ids(self) -> set[str]:
        return {segment_id for moment in self._moments.values() for segment_id in moment.segment_ids}

    def _within_limits(self) -> bool:
        if not self._segments:
            return True
        newest = max(item.end_time for item in self._segments.values())
        oldest = min(item.start_time for item in self._segments.values())
        return (newest - oldest <= self.max_duration_seconds and
                sum(item.size_bytes for item in self._segments.values()) <= self.max_bytes)

    def _prune(self, protect: set[str] | None = None) -> None:
        protect = protect or set()
        pinned = self._pinned_ids()
        for segment in sorted(self._segments.values(), key=lambda item: item.start_time):
            if self._within_limits():
                break
            if segment.segment_id in pinned or segment.segment_id in protect:
                continue
            try:
                (self.directory / segment.filename).unlink(missing_ok=True)
            except OSError:
                continue
            self._segments.pop(segment.segment_id, None)
        # If pinned segments alone exceed a newly lowered cap, preserve them rather than corrupt moments.

    def _load_manifest(self) -> None:
        if not self.manifest_path.exists():
            return
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if data.get("version") != self.MANIFEST_VERSION:
                raise ValueError("unsupported manifest version")
            for raw in data.get("segments", []):
                item = CaptureSegment(**raw)
                path = (self.directory / item.filename).resolve()
                if path.parent == self.directory and path.is_file() and path.stat().st_size == item.size_bytes:
                    self._segments[item.segment_id] = item
            for raw in data.get("moments", []):
                item = SavedMoment(**{**raw, "segment_ids": tuple(raw["segment_ids"])})
                if all(segment_id in self._segments for segment_id in item.segment_ids):
                    self._moments[item.moment_id] = item
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            raise CaptureBufferError(f"Capture manifest could not be recovered: {exc}") from exc

    def _recover_orphans(self) -> None:
        """Discard unindexed partial/orphan files; only manifest-backed segments survive restart."""
        known = {item.filename for item in self._segments.values()}
        for path in self.directory.iterdir():
            if path.is_file() and path.name != self.manifest_path.name and path.name not in known:
                if path.suffix.lower() in {".mkv", ".mp4", ".ts", ".m4s", ".tmp"}:
                    try:
                        path.unlink()
                    except OSError:
                        pass

    def _write_manifest(self) -> None:
        payload: dict[str, Any] = {
            "version": self.MANIFEST_VERSION,
            "segments": [asdict(item) for item in self._segments.values()],
            "moments": [asdict(item) for item in self._moments.values()],
        }
        temp = self.manifest_path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(temp, self.manifest_path)
