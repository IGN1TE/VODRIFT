"""Lightweight polling watcher for creator-selected recording folders."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from app.services.acquisition import scan_watched_folders
from app.services.database import Database


class FolderWatcher:
    """Poll configured folders on a daemon thread and import newly seen files.

    The importer is idempotent, so each poll can safely rescan existing files.
    Call stop() during application shutdown.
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

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def scan_once(self) -> dict[str, list[int]]:
        result = scan_watched_folders(self.database, self.folders, on_error=self.on_error)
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
