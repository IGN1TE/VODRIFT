"""Lightweight polling watcher for creator-selected recording folders.

Files must have an unchanged size and modification time across two scans before
VODRIFT probes or imports them. This avoids opening OBS recordings while they
are still being written.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from app.services.database import Database
from app.services.importer import discover_videos
from app.services.media import probe_duration


class FolderWatcher:
    """Poll configured folders and import only recordings that have settled.

    A file is considered stable after the same (size, mtime_ns) signature is
    observed on two consecutive scans. The importer remains idempotent, so
    settled files can safely be checked again on later polls.
    """

    def __init__(self, database: Database, folders: list[str | Path], *,
                 interval_seconds: int = 60,
                 on_scan: Callable[[dict[str, list[int]]], None] | None = None,
                 on_error: Callable[[Path, Exception], None] | None = None):
        if interval_seconds < 5:
            raise ValueError("Folder watcher interval must be at least 5 seconds.")
        self.database = database
        self.folders = [str(Path(folder).expanduser()) for folder in folders]
        self.interval_seconds = interval_seconds
        self.on_scan = on_scan
        self.on_error = on_error
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._observed: dict[Path, tuple[int, int]] = {}

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def scan_once(self) -> dict[str, list[int]]:
        result: dict[str, list[int]] = {}
        present: set[Path] = set()
        for raw in self.folders:
            folder = Path(raw).expanduser()
            key = str(folder)
            try:
                imported: list[int] = []
                for path in discover_videos(folder, recursive=True):
                    present.add(path)
                    try:
                        stat = path.stat()
                        signature = (stat.st_size, stat.st_mtime_ns)
                        previous = self._observed.get(path)
                        self._observed[path] = signature
                        if previous != signature:
                            continue
                        imported.append(self.database.add_vod(
                            path.stem, path, probe_duration(path)
                        ))
                    except (OSError, ValueError) as exc:
                        if self.on_error:
                            self.on_error(path, exc)
                result[key] = imported
            except (OSError, ValueError) as exc:
                result[key] = []
                if self.on_error:
                    self.on_error(folder, exc)

        # Drop deleted/moved paths so a later reappearance must stabilize again.
        self._observed = {path: signature for path, signature in self._observed.items()
                          if path in present}
        if self.on_scan:
            self.on_scan(result)
        return result

    def start(self, *, scan_immediately: bool = True) -> None:
        if self.running:
            return
        self._stop.clear()

        def run():
            if scan_immediately and not self._stop.is_set():
                try:
                    self.scan_once()
                except Exception as exc:
                    if self.on_error:
                        self.on_error(Path("."), exc)
            while not self._stop.wait(self.interval_seconds):
                try:
                    self.scan_once()
                except Exception as exc:
                    if self.on_error:
                        self.on_error(Path("."), exc)

        self._thread = threading.Thread(target=run, name="VODRIFT-FolderWatcher", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=max(0.0, timeout))
        if self._thread and not self._thread.is_alive():
            self._thread = None
