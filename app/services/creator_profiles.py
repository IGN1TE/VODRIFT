"""Creator-scoped preferences and feedback storage for VODRIFT 2.0.

This store records explicit creator feedback; it does not train models or upload
media. Callers provide a stable creator_id from the active local profile.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class CreatorProfileStore:
    """Persist creator profiles, editable preferences and feedback events."""

    FEEDBACK_TYPES = {"accepted", "rejected", "edited", "rating"}

    def __init__(self, database: Path) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS creator_profiles (
                creator_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                preferences_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS creator_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id TEXT NOT NULL,
                clip_id TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                rating REAL,
                reason TEXT NOT NULL DEFAULT '',
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY(creator_id) REFERENCES creator_profiles(creator_id)
                    ON DELETE CASCADE
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_creator_feedback_recent
                ON creator_feedback(creator_id, created_at DESC, id DESC)""")

    @staticmethod
    def _json_object(value: dict[str, Any] | None) -> str:
        if value is None:
            value = {}
        if not isinstance(value, dict):
            raise ValueError("Preferences and feedback details must be objects.")
        try:
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Data must contain finite, JSON-serializable values.") from exc

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def save_profile(self, creator_id: str, display_name: str,
                     preferences: dict[str, Any] | None = None) -> dict:
        creator_id = creator_id.strip()
        display_name = display_name.strip()
        if not creator_id or not display_name:
            raise ValueError("Creator ID and display name are required.")
        encoded = self._json_object(preferences)
        now = self._now()
        with self._connect() as db:
            db.execute("""INSERT INTO creator_profiles
                (creator_id,display_name,preferences_json,created_at,updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(creator_id) DO UPDATE SET
                display_name=excluded.display_name,
                preferences_json=excluded.preferences_json,
                updated_at=excluded.updated_at""",
                (creator_id, display_name, encoded, now, now))
        return self.get_profile(creator_id)  # type: ignore[return-value]

    def get_profile(self, creator_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM creator_profiles WHERE creator_id=?",
                             (creator_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["preferences"] = json.loads(result.pop("preferences_json"))
        return result

    def list_profiles(self) -> list[dict]:
        with self._connect() as db:
            ids = [row["creator_id"] for row in db.execute(
                "SELECT creator_id FROM creator_profiles ORDER BY display_name COLLATE NOCASE")]
        return [self.get_profile(creator_id) for creator_id in ids]  # type: ignore[list-item]

    def update_preferences(self, creator_id: str,
                           changes: dict[str, Any]) -> dict:
        if not isinstance(changes, dict):
            raise ValueError("Preference changes must be an object.")
        profile = self.get_profile(creator_id)
        if profile is None:
            raise ValueError(f"Creator profile {creator_id!r} was not found.")
        preferences = dict(profile["preferences"])
        preferences.update(changes)
        return self.save_profile(creator_id, profile["display_name"], preferences)

    def record_feedback(self, creator_id: str, clip_id: str, feedback_type: str,
                        *, rating: float | None = None, reason: str = "",
                        details: dict[str, Any] | None = None) -> int:
        clip_id = clip_id.strip()
        feedback_type = feedback_type.strip().lower()
        if not clip_id or feedback_type not in self.FEEDBACK_TYPES:
            raise ValueError("A clip ID and supported feedback type are required.")
        if rating is not None and (not isinstance(rating, (int, float))
                                   or isinstance(rating, bool)
                                   or not 0 <= rating <= 5):
            raise ValueError("Rating must be between 0 and 5.")
        encoded = self._json_object(details)
        with self._connect() as db:
            cur = db.execute("""INSERT INTO creator_feedback
                (creator_id,clip_id,feedback_type,rating,reason,details_json,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (creator_id, clip_id, feedback_type, rating, reason.strip()[:1000],
                 encoded, self._now()))
            return int(cur.lastrowid)

    def list_feedback(self, creator_id: str, *, limit: int = 100) -> list[dict]:
        if not 1 <= limit <= 1000:
            raise ValueError("Limit must be between 1 and 1000.")
        with self._connect() as db:
            rows = db.execute("""SELECT * FROM creator_feedback
                WHERE creator_id=? ORDER BY created_at DESC,id DESC LIMIT ?""",
                (creator_id, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result
