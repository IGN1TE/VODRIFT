"""SQLite metadata database for local and Twitch VOD records."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from app.config import APP_DIR

DEFAULT_DB = APP_DIR / "vodrift.sqlite3"

class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_DB
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS vods (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                file_path TEXT NOT NULL UNIQUE, duration_seconds REAL,
                file_size INTEGER, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(vods)")}
            migrations = {"source": "TEXT NOT NULL DEFAULT 'local'", "external_id": "TEXT",
                          "video_url": "TEXT", "thumbnail_url": "TEXT"}
            for name, declaration in migrations.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE vods ADD COLUMN {name} {declaration}")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vods_external_id ON vods(external_id) WHERE external_id IS NOT NULL")

    def add_vod(self, title: str, file_path: Path, duration_seconds: float | None = None) -> int:
        path = Path(file_path).expanduser().resolve()
        size = path.stat().st_size if path.exists() else None
        with self.connect() as db:
            db.execute("""INSERT INTO vods(title,file_path,duration_seconds,file_size,source)
                VALUES(?,?,?,?, 'local') ON CONFLICT(file_path) DO UPDATE SET
                title=excluded.title,duration_seconds=excluded.duration_seconds,file_size=excluded.file_size""",
                (title.strip() or path.stem, str(path), duration_seconds, size))
            return int(db.execute("SELECT id FROM vods WHERE file_path=?", (str(path),)).fetchone()["id"])

    def add_twitch_vod(self, vod: dict) -> int:
        external_id = str(vod["id"])
        pseudo_path = "twitch://" + external_id
        with self.connect() as db:
            db.execute("""INSERT INTO vods(title,file_path,duration_seconds,source,external_id,video_url,thumbnail_url)
                VALUES(?,?,?,'twitch',?,?,?) ON CONFLICT(external_id) DO UPDATE SET
                title=excluded.title,duration_seconds=excluded.duration_seconds,
                video_url=excluded.video_url,thumbnail_url=excluded.thumbnail_url""",
                (vod.get("title") or "Twitch VOD", pseudo_path, None, external_id,
                 vod.get("url"), vod.get("thumbnail_url")))
            return int(db.execute("SELECT id FROM vods WHERE external_id=?", (external_id,)).fetchone()["id"])

    def list_vods(self, search: str = "") -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM vods WHERE title LIKE ? OR file_path LIKE ? ORDER BY imported_at DESC,id DESC",
                              (f"%{search}%", f"%{search}%")).fetchall()
            return [dict(row) for row in rows]

    def get_vod(self, item_id: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM vods WHERE id=?", (item_id,)).fetchone()
            return dict(row) if row else None

    def remove_vod(self, item_id: int) -> bool:
        with self.connect() as db:
            cursor = db.execute("DELETE FROM vods WHERE id=?", (item_id,))
            return cursor.rowcount > 0
