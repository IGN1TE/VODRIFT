"""Repeat-safe VOD discovery and watched-folder acquisition helpers.

Twitch Helix discovery stores metadata only. It does not download VOD media.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.services.database import Database
from app.services.importer import import_folder


def sync_twitch_vods(client, database: Database, *, limit: int = 50) -> list[int]:
    """Discover archived Twitch VOD metadata and upsert it into the local library."""
    if limit < 1 or limit > 1000:
        raise ValueError("Twitch VOD limit must be between 1 and 1000.")
    records = client.get_my_vods(limit=limit)
    return [database.add_twitch_vod(record) for record in records]


def scan_watched_folders(database: Database, folders: list[str | Path],
                         *, recursive: bool = True,
                         on_error: Callable[[Path, Exception], None] | None = None) -> dict[str, list[int]]:
    """Scan configured folders independently; one inaccessible folder won't block others."""
    results: dict[str, list[int]] = {}
    for raw in folders:
        folder = Path(raw).expanduser()
        key = str(folder)
        try:
            results[key] = import_folder(database, folder, recursive=recursive)
        except (OSError, ValueError) as exc:
            results[key] = []
            if on_error:
                on_error(folder, exc)
    return results
