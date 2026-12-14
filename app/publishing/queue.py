"""Approval-first publishing queue and two-post daily scheduler."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

class QueueError(RuntimeError):
    pass

class PublishingQueue:
    """SQLite-backed queue. Nothing is eligible to publish until explicitly approved."""
    def __init__(self, database: Path):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS publish_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_path TEXT NOT NULL,
                caption TEXT NOT NULL DEFAULT '',
                scheduled_at TEXT,
                timezone TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending_approval',
                approved_at TEXT,
                publish_id TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(publish_queue)")}
            for name in ("tiktok_account_id", "tiktok_privacy", "tiktok_consent_at"):
                if name not in columns:
                    db.execute(f"ALTER TABLE publish_queue ADD COLUMN {name} TEXT")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def enqueue(self, video_path: Path, caption: str = "", timezone: str = "UTC",
                scheduled_at: datetime | None = None) -> int:
        path = Path(video_path).expanduser().resolve()
        if not path.is_file():
            raise QueueError("The rendered video does not exist.")
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise QueueError(f"Unknown timezone: {timezone}") from exc
        if scheduled_at is not None:
            if scheduled_at.tzinfo is None:
                raise QueueError("Scheduled times must include a timezone.")
            scheduled_at = scheduled_at.astimezone(ZoneInfo(timezone))
        with self._connect() as db:
            cur = db.execute("""INSERT INTO publish_queue
                (video_path,caption,scheduled_at,timezone,status)
                VALUES(?,?,?,?, 'pending_approval')""",
                (str(path), caption.strip(), scheduled_at.isoformat() if scheduled_at else None, timezone))
            return int(cur.lastrowid)

    def approve(self, item_id: int) -> None:
        with self._connect() as db:
            cur = db.execute("""UPDATE publish_queue SET status='approved',
                approved_at=CURRENT_TIMESTAMP,last_error=NULL
                WHERE id=? AND status='pending_approval'""", (item_id,))
            if cur.rowcount != 1:
                raise QueueError("Only a pending clip can be approved.")

    def authorize_tiktok(self, item_id: int, account_id: str, privacy: str) -> None:
        """Bind explicit upload consent to one approved clip, account and privacy setting."""
        if not account_id or not privacy:
            raise QueueError("TikTok account and privacy are required.")
        with self._connect() as db:
            cur = db.execute("""UPDATE publish_queue SET status='approved',
                approved_at=COALESCE(approved_at,CURRENT_TIMESTAMP),
                tiktok_account_id=?,tiktok_privacy=?,tiktok_consent_at=CURRENT_TIMESTAMP
                WHERE id=? AND status IN ('pending_approval','approved')""",
                (account_id, privacy, item_id))
            if cur.rowcount != 1:
                raise QueueError("Only a pending or approved clip can be authorized.")

    def reject(self, item_id: int) -> None:
        with self._connect() as db:
            cur = db.execute("""UPDATE publish_queue SET status='rejected'
                WHERE id=? AND status='pending_approval'""", (item_id,))
            if cur.rowcount != 1:
                raise QueueError("Only a pending clip can be rejected.")

    def list_items(self, status: str | None = None) -> list[dict]:
        with self._connect() as db:
            if status:
                rows = db.execute("SELECT * FROM publish_queue WHERE status=? ORDER BY scheduled_at,id", (status,)).fetchall()
            else:
                rows = db.execute("SELECT * FROM publish_queue ORDER BY created_at DESC,id DESC").fetchall()
            return [dict(row) for row in rows]

    def due_approved(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now().astimezone()
        with self._connect() as db:
            rows = db.execute("""SELECT * FROM publish_queue
                WHERE status='approved' AND scheduled_at IS NOT NULL
                ORDER BY scheduled_at,id""").fetchall()
        due = []
        for row in rows:
            when = datetime.fromisoformat(row["scheduled_at"])
            if when <= now:
                due.append(dict(row))
        return due

    def mark_publishing(self, item_id: int) -> None:
        with self._connect() as db:
            cur = db.execute("UPDATE publish_queue SET status='publishing' WHERE id=? AND status='approved'", (item_id,))
            if cur.rowcount != 1:
                raise QueueError("Clip must be approved before publishing.")

    def set_publish_id(self, item_id: int, publish_id: str) -> None:
        """Persist TikTok's asynchronous publish ID without claiming completion."""
        with self._connect() as db:
            cur = db.execute("UPDATE publish_queue SET publish_id=?,last_error=NULL WHERE id=? AND status='publishing'",
                             (publish_id, item_id))
            if cur.rowcount != 1:
                raise QueueError("Queue item is not in the publishing state.")

    def mark_published(self, item_id: int, publish_id: str | None = None) -> None:
        with self._connect() as db:
            if publish_id:
                db.execute("UPDATE publish_queue SET status='published',publish_id=?,last_error=NULL WHERE id=? AND status='publishing'",
                           (publish_id, item_id))
            else:
                db.execute("UPDATE publish_queue SET status='published',last_error=NULL WHERE id=? AND status='publishing'",
                           (item_id,))

    def mark_failed(self, item_id: int, message: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE publish_queue SET status='failed',last_error=? WHERE id=? AND status='publishing'",
                       (message[:1000], item_id))

def two_daily_slots(day: date, timezone: str, first: time = time(12, 0),
                    second: time = time(18, 0)) -> tuple[datetime, datetime]:
    """Return two timezone-aware local posting slots; callers assign clips to them."""
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise QueueError(f"Unknown timezone: {timezone}") from exc
    if first == second:
        raise QueueError("The two daily posting times must be different.")
    slots = (datetime.combine(day, first, zone), datetime.combine(day, second, zone))
    if slots[0] >= slots[1]:
        raise QueueError("The first posting time must be earlier than the second.")
    return slots

def schedule_two_daily(queue: PublishingQueue, videos: list[Path], day: date,
                       timezone: str, first: time = time(12, 0),
                       second: time = time(18, 0), captions: list[str] | None = None) -> list[int]:
    """Queue exactly two local videos at the configured daily slots, pending approval."""
    if len(videos) != 2:
        raise QueueError("Exactly two rendered videos are required for a two-post day.")
    slots = two_daily_slots(day, timezone, first, second)
    texts = captions or ["", ""]
    if len(texts) != 2:
        raise QueueError("Provide either zero or exactly two captions.")
    missing = [str(Path(video)) for video in videos if not Path(video).expanduser().is_file()]
    if missing:
        raise QueueError("Cannot schedule a missing rendered video: " + ", ".join(missing))
    paths = [Path(video).expanduser().resolve() for video in videos]
    if paths[0] == paths[1]:
        raise QueueError("Two distinct videos are required.")
    # One transaction: never leave a half-scheduled daily batch.
    try:
        with queue._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT scheduled_at,status FROM publish_queue WHERE scheduled_at IS NOT NULL").fetchall()
            occupied = {datetime.fromisoformat(row["scheduled_at"]).astimezone(ZoneInfo(timezone)).date()
                        for row in existing if row["status"] != "rejected"}
            if day in occupied:
                raise QueueError("This posting day already has queued clips. Choose a different day.")
            ids = []
            for index in range(2):
                cur = db.execute("""INSERT INTO publish_queue
                    (video_path,caption,scheduled_at,timezone,status)
                    VALUES(?,?,?,?, 'pending_approval')""",
                    (str(paths[index]), texts[index].strip(), slots[index].isoformat(), timezone))
                ids.append(int(cur.lastrowid))
            return ids
    except sqlite3.Error as exc:
        raise QueueError("Could not schedule the daily batch.") from exc
