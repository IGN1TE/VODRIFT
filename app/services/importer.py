"""Idempotent local recording-folder discovery and import helpers."""
from __future__ import annotations

from pathlib import Path
from app.services.media import is_video_file, probe_duration
from app.services.database import Database


def discover_videos(folder: Path, *, recursive: bool = True) -> list[Path]:
    """Return supported video files in stable order; never move or modify sources."""
    root = Path(folder).expanduser()
    if not root.exists() or not root.is_dir():
        return []
    candidates = root.rglob("*") if recursive else root.iterdir()
    return sorted((p.resolve() for p in candidates if is_video_file(p)),
                  key=lambda p: (p.name.casefold(), str(p).casefold()))


def import_folder(database: Database, folder: Path, *, recursive: bool = True) -> list[int]:
    """Import newly discovered files; repeat scans update records rather than duplicate them."""
    imported: list[int] = []
    for path in discover_videos(folder, recursive=recursive):
        item_id = database.add_vod(path.stem, path, probe_duration(path))
        imported.append(item_id)
    return imported
