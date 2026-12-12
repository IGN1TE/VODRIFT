"""Durable SQLite job state machine shared by import, AI, editing and publishing."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class JobError(RuntimeError):
    pass


class JobQueue:
    ACTIVE = {"queued", "running", "paused"}
    TERMINAL = {"completed", "failed", "cancelled"}

    def __init__(self, database: Path):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id INTEGER,
                kind TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'queued',
                progress REAL NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '',
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status, created_at)")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
            if "checkpoint_json" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN checkpoint_json TEXT")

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

    def enqueue(self, kind: str, payload: dict[str, Any] | None = None,
                creator_id: int | None = None) -> int:
        if not kind.strip():
            raise JobError("Job kind is required.")
        with self._connect() as db:
            cur = db.execute(
                "INSERT INTO jobs(creator_id,kind,payload_json,status) VALUES(?,?,?,'queued')",
                (creator_id, kind.strip(), json.dumps(payload or {}, separators=(",", ":"))),
            )
            return int(cur.lastrowid)

    def list_jobs(self, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        with self._connect() as db:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = db.execute(
                    f"SELECT * FROM jobs WHERE status IN ({placeholders}) ORDER BY created_at,id",
                    statuses,
                ).fetchall()
            else:
                rows = db.execute("SELECT * FROM jobs ORDER BY created_at DESC,id DESC").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item.pop("payload_json"))
            item["checkpoint"] = json.loads(item["checkpoint_json"]) if item.get("checkpoint_json") else None
            item.pop("checkpoint_json", None)
            result.append(item)
        return result

    def start(self, job_id: int) -> None:
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='running',attempts=attempts+1,
                   updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='queued'""",
                (job_id,),
            )
            if cur.rowcount != 1:
                raise JobError("Only a queued job can be started.")

    def update_progress(self, job_id: int, progress: float, message: str = "") -> None:
        if not 0 <= progress <= 100:
            raise JobError("Progress must be between 0 and 100.")
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET progress=?,message=?,updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status='running'""",
                (float(progress), message[:1000], job_id),
            )
            if cur.rowcount != 1:
                raise JobError("Only a running job can report progress.")

    def pause(self, job_id: int) -> None:
        self._transition(job_id, "running", "paused")

    def pause_queued(self, job_id: int) -> None:
        """Pause a job before a worker claims it; running jobs need cooperative checkpoints."""
        self._transition(job_id, "queued", "paused")

    def resume(self, job_id: int) -> None:
        self._transition(job_id, "paused", "queued")

    def complete(self, job_id: int, message: str = "Completed") -> None:
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='completed',progress=100,message=?,
                   updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='running'""",
                (message[:1000], job_id),
            )
            if cur.rowcount != 1:
                raise JobError("Only a running job can be completed.")

    def fail(self, job_id: int, message: str) -> None:
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='failed',message=?,updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status IN ('running','queued')""",
                (message[:1000], job_id),
            )
            if cur.rowcount != 1:
                raise JobError("Job cannot be failed from its current state.")

    def cancel(self, job_id: int) -> None:
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='cancelled',updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status IN ('queued','paused')""",
                (job_id,),
            )
            if cur.rowcount != 1:
                raise JobError("Only queued or paused jobs can be cancelled safely.")

    def claim_next(self, kinds: tuple[str, ...] | None = None) -> dict[str, Any] | None:
        """Atomically claim the oldest queued job; safe across competing workers."""
        with self._connect() as db:
            # Acquire the SQLite write reservation before selecting. This prevents
            # competing processes from reading the same queued row and then
            # racing to upgrade their deferred transactions.
            db.execute("BEGIN IMMEDIATE")
            if kinds:
                placeholders = ",".join("?" for _ in kinds)
                row = db.execute(
                    f"SELECT id FROM jobs WHERE status='queued' AND kind IN ({placeholders}) ORDER BY created_at,id LIMIT 1",
                    kinds,
                ).fetchone()
            else:
                row = db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
            if row is None:
                return None
            job_id = int(row["id"])
            cur = db.execute(
                """UPDATE jobs SET status='running',attempts=attempts+1,
                   updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='queued'""", (job_id,)
            )
            if cur.rowcount != 1:
                return None
            item = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            result = dict(item)
            result["payload"] = json.loads(result.pop("payload_json"))
            result["checkpoint"] = json.loads(result["checkpoint_json"]) if result.get("checkpoint_json") else None
            result.pop("checkpoint_json", None)
            return result

    def checkpoint(self, job_id: int, name: str, data: dict[str, Any] | None = None) -> None:
        """Persist a named safe-resume checkpoint without changing job status."""
        if not name.strip():
            raise JobError("Checkpoint name is required.")
        try:
            payload_json = json.dumps(
                {"name": name.strip(), "data": data or {}},
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise JobError(f"Checkpoint data must be JSON-serializable: {exc}") from exc
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET checkpoint_json=?,updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status='running'""",
                (payload_json, job_id),
            )
            if cur.rowcount != 1:
                raise JobError("Only a running job can save a checkpoint.")

    def retry(self, job_id: int) -> None:
        """Requeue a failed job while retaining attempts and its last error message."""
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='queued',progress=0,updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status='failed'""", (job_id,)
            )
            if cur.rowcount != 1:
                raise JobError("Only a failed job can be retried.")

    def recover_interrupted(self) -> int:
        """Return interrupted running jobs to the queue after an application crash."""
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='queued',message='Recovered after interruption',
                   updated_at=CURRENT_TIMESTAMP WHERE status='running'"""
            )
            return cur.rowcount

    def _transition(self, job_id: int, expected: str, target: str) -> None:
        with self._connect() as db:
            cur = db.execute(
                "UPDATE jobs SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND status=?",
                (target, job_id, expected),
            )
            if cur.rowcount != 1:
                raise JobError(f"Job must be {expected} before it can become {target}.")
