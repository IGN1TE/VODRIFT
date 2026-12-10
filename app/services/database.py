"""SQLite metadata database. Source media is never modified or deleted."""
from __future__ import annotations
import os, sqlite3
from pathlib import Path
from app.config import APP_DIR

DEFAULT_DB = APP_DIR / "vodrift.sqlite3"

class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_DB
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS vods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL UNIQUE,
                duration_seconds REAL,
                file_size INTEGER,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(vods)")}
            if "file_size" not in columns:
                db.execute("ALTER TABLE vods ADD COLUMN file_size INTEGER")

    def add_vod(self, title: str, file_path: Path, duration_seconds: float | None = None) -> int:
        path = Path(file_path).expanduser().resolve()
        size = path.stat().st_size if path.exists() else None
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO vods(title,file_path,duration_seconds,file_size) VALUES(?,?,?,?) "
                "ON CONFLICT(file_path) DO UPDATE SET title=excluded.title, duration_seconds=excluded.duration_seconds, file_size=excluded.file_size",
                (title.strip() or path.stem, str(path), duration_seconds, size),
            )
            row = db.execute("SELECT id FROM vods WHERE file_path=?", (str(path),)).fetchone()
            return int(row["id"])

    def list_vods(self, search: str = "") -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM vods WHERE title LIKE ? OR file_path LIKE ? ORDER BY imported_at DESC, id DESC",
                (f"%{search}%", f"%{search}%"),
            ).fetchall()
            return [dict(row) for row in rows]

    def remove_vod(self, item_id: int) -> bool:
        with self.connect() as db:
            cursor = db.execute("DELETE FROM vods WHERE id=?", (item_id,))
            return cursor.rowcount > 0
