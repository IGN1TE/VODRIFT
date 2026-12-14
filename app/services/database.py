"""SQLite metadata database for local and Twitch VOD records."""
from __future__ import annotations
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from app.config import APP_DIR

DEFAULT_DB = APP_DIR / "vodrift.sqlite3"


def parse_twitch_duration(value: str | None) -> int | None:
    """Convert Twitch's compact duration (for example, 1h2m3s) to seconds."""
    if not isinstance(value, str) or not value:
        return None
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", value)
    if not match or not any(part is not None for part in match.groups()):
        return None
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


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
            migrations = {
                "source": "TEXT NOT NULL DEFAULT 'local'",
                "external_id": "TEXT",
                "video_url": "TEXT",
                "thumbnail_url": "TEXT",
                "created_at": "TEXT",
                "language": "TEXT",
                "view_count": "INTEGER",
                "broadcaster_name": "TEXT",
                "processing_status": "TEXT NOT NULL DEFAULT 'unprocessed'",
                "last_processed_at": "TEXT",
            }
            for name, declaration in migrations.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE vods ADD COLUMN {name} {declaration}")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vods_external_id ON vods(external_id) WHERE external_id IS NOT NULL")
            db.execute("""CREATE TABLE IF NOT EXISTS processing_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vod_id INTEGER NOT NULL,
                operation TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                finished_at TEXT,
                FOREIGN KEY(vod_id) REFERENCES vods(id) ON DELETE CASCADE
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_processing_history_vod ON processing_history(vod_id, started_at DESC)")

    def add_vod(self, title: str, file_path: Path, duration_seconds: float | None = None) -> int:
        path = Path(file_path).expanduser().resolve()
        size = path.stat().st_size if path.exists() else None
        with self.connect() as db:
            db.execute("""INSERT INTO vods(title,file_path,duration_seconds,file_size,source)
                VALUES(?,?,?,?, 'local') ON CONFLICT(file_path) DO UPDATE SET
                title=CASE WHEN vods.external_id IS NULL THEN excluded.title ELSE vods.title END,
                duration_seconds=COALESCE(excluded.duration_seconds,vods.duration_seconds),file_size=excluded.file_size""",
                (title.strip() or path.stem, str(path), duration_seconds, size))
            return int(db.execute("SELECT id FROM vods WHERE file_path=?", (str(path),)).fetchone()["id"])

    def add_twitch_vod(self, vod: dict) -> int:
        external_id = str(vod["id"])
        pseudo_path = "twitch://" + external_id
        duration_seconds = parse_twitch_duration(vod.get("duration"))
        with self.connect() as db:
            db.execute("""INSERT INTO vods
                (title,file_path,duration_seconds,source,external_id,video_url,thumbnail_url,
                 created_at,language,view_count,broadcaster_name)
                VALUES(?,?,?,'twitch',?,?,?,?,?,?,?)
                ON CONFLICT(external_id) WHERE external_id IS NOT NULL DO UPDATE SET
                title=excluded.title,duration_seconds=CASE WHEN vods.source='local' THEN vods.duration_seconds ELSE COALESCE(excluded.duration_seconds,vods.duration_seconds) END,
                video_url=excluded.video_url,
                thumbnail_url=excluded.thumbnail_url,created_at=excluded.created_at,
                language=excluded.language,view_count=excluded.view_count,
                broadcaster_name=excluded.broadcaster_name""",
                (vod.get("title") or "Twitch VOD", pseudo_path, duration_seconds, external_id,
                 vod.get("url"), vod.get("thumbnail_url"), vod.get("created_at"),
                 vod.get("language"), vod.get("view_count"), vod.get("user_name")))
            return int(db.execute("SELECT id FROM vods WHERE external_id=?", (external_id,)).fetchone()["id"])


    def attach_twitch_recording(self, item_id: int, file_path: Path, duration_seconds: float) -> int:
        """Link a verified local archive to the existing Twitch entry, retaining its identity."""
        import math
        from app.services.media import is_video_file
        path = Path(file_path).expanduser().resolve()
        if not is_video_file(path) or path.stat().st_size <= 0:
            raise ValueError("Select a completed local video download.")
        if not math.isfinite(duration_seconds) or duration_seconds <= 0:
            raise ValueError("The downloaded video could not be verified. Check FFprobe and the file.")
        with self.connect() as db:
            row = db.execute("SELECT * FROM vods WHERE id=?", (item_id,)).fetchone()
            if not row or not row["external_id"]:
                raise ValueError("Select a Twitch archive first.")
            existing = db.execute("SELECT id FROM vods WHERE file_path=? AND id<>?", (str(path), item_id)).fetchone()
            if existing:
                raise ValueError("This file is already in the library. Use that local entry, or remove its library entry before linking.")
            db.execute("""UPDATE vods SET file_path=?,source='local',file_size=?,
                duration_seconds=? WHERE id=?""",
                (str(path), path.stat().st_size, duration_seconds, item_id))
        return item_id

    def update_vod_metadata(self, item_id: int, **fields) -> None:
        allowed = {"title", "created_at", "language", "view_count", "broadcaster_name",
                   "thumbnail_url", "video_url", "processing_status"}
        values = {key: value for key, value in fields.items() if key in allowed}
        if not values:
            return
        assignments = ", ".join(f"{key}=?" for key in values)
        with self.connect() as db:
            cur = db.execute(f"UPDATE vods SET {assignments} WHERE id=?",
                             (*values.values(), item_id))
            if cur.rowcount != 1:
                raise ValueError(f"VOD {item_id} was not found.")

    def record_processing(self, vod_id: int, operation: str, status: str,
                          details: str = "", *, finished: bool = True) -> int:
        if status not in {"queued", "running", "completed", "failed", "cancelled"}:
            raise ValueError("Unsupported processing status.")
        with self.connect() as db:
            cur = db.execute("""INSERT INTO processing_history
                (vod_id,operation,status,details,finished_at)
                VALUES(?,?,?,?,CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END)""",
                (vod_id, operation.strip(), status, details[:2000], int(finished)))
            db.execute("UPDATE vods SET processing_status=?,last_processed_at=CURRENT_TIMESTAMP WHERE id=?",
                       (status, vod_id))
            return int(cur.lastrowid)

    def list_processing_history(self, vod_id: int) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("""SELECT * FROM processing_history
                WHERE vod_id=? ORDER BY started_at DESC,id DESC""", (vod_id,)).fetchall()
            return [dict(row) for row in rows]

    def list_vods(self, search: str = "") -> list[dict]:
        with self.connect() as db:
            term = f"%{search}%"
            rows = db.execute("""SELECT * FROM vods
                WHERE title LIKE ? OR file_path LIKE ? OR broadcaster_name LIKE ?
                   OR external_id LIKE ? OR language LIKE ?
                ORDER BY imported_at DESC,id DESC""",
                (term, term, term, term, term)).fetchall()
            return [dict(row) for row in rows]

    def get_vod(self, item_id: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM vods WHERE id=?", (item_id,)).fetchone()
            return dict(row) if row else None

    def remove_vod(self, item_id: int) -> bool:
        with self.connect() as db:
            cursor = db.execute("DELETE FROM vods WHERE id=?", (item_id,))
            return cursor.rowcount > 0
