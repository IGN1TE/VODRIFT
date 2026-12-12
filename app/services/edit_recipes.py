"""Creator-scoped declarative edit recipes and non-destructive variant groups.

Recipes describe edits; rendering remains the responsibility of the editor pipeline.
This store never overwrites source media or an existing export.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class EditRecipeStore:
    def __init__(self, database: Path) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _encode(value: dict[str, Any]) -> str:
        if not isinstance(value, dict):
            raise ValueError("Recipe and variant settings must be objects.")
        try:
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Settings must be finite JSON-compatible values.") from exc

    def initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS edit_recipes (
                recipe_id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id TEXT NOT NULL,
                name TEXT NOT NULL,
                recipe_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(creator_id, name),
                FOREIGN KEY(creator_id) REFERENCES creator_profiles(creator_id)
                    ON DELETE CASCADE
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS edit_variant_groups (
                group_id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id TEXT NOT NULL,
                source_clip_id TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(creator_id) REFERENCES creator_profiles(creator_id)
                    ON DELETE CASCADE
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS edit_variants (
                variant_id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                recipe_json TEXT NOT NULL,
                output_path TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TEXT NOT NULL,
                UNIQUE(group_id, name),
                FOREIGN KEY(group_id) REFERENCES edit_variant_groups(group_id)
                    ON DELETE CASCADE
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_edit_groups_creator
                ON edit_variant_groups(creator_id, created_at DESC)""")

    def save_recipe(self, creator_id: str, name: str, recipe: dict[str, Any]) -> int:
        creator_id, name = creator_id.strip(), name.strip()
        if not creator_id or not name:
            raise ValueError("Creator ID and recipe name are required.")
        encoded, now = self._encode(recipe), self._now()
        with self._connect() as db:
            row = db.execute(
                "SELECT recipe_id FROM edit_recipes WHERE creator_id=? AND name=?",
                (creator_id, name),
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE edit_recipes SET recipe_json=?,updated_at=? WHERE recipe_id=?",
                    (encoded, now, row["recipe_id"]),
                )
                return int(row["recipe_id"])
            cur = db.execute(
                """INSERT INTO edit_recipes
                (creator_id,name,recipe_json,created_at,updated_at) VALUES(?,?,?,?,?)""",
                (creator_id, name, encoded, now, now),
            )
            return int(cur.lastrowid)

    def list_recipes(self, creator_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT recipe_id,creator_id,name,recipe_json,created_at,updated_at
                FROM edit_recipes WHERE creator_id=? ORDER BY name COLLATE NOCASE""",
                (creator_id,),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["recipe"] = json.loads(item.pop("recipe_json"))
            result.append(item)
        return result

    def create_variant_group(self, creator_id: str, source_clip_id: str, name: str) -> int:
        creator_id, source_clip_id, name = creator_id.strip(), source_clip_id.strip(), name.strip()
        if not creator_id or not source_clip_id or not name:
            raise ValueError("Creator, source clip and group name are required.")
        with self._connect() as db:
            cur = db.execute(
                """INSERT INTO edit_variant_groups
                (creator_id,source_clip_id,name,created_at) VALUES(?,?,?,?)""",
                (creator_id, source_clip_id, name, self._now()),
            )
            return int(cur.lastrowid)

    def add_variant(self, creator_id: str, group_id: int, name: str,
                    recipe: dict[str, Any], *, output_path: str | None = None,
                    status: str = "draft") -> int:
        if status not in {"draft", "rendering", "rendered", "approved", "rejected", "failed"}:
            raise ValueError("Unsupported variant status.")
        encoded, name = self._encode(recipe), name.strip()
        if not name:
            raise ValueError("Variant name is required.")
        with self._connect() as db:
            group = db.execute(
                "SELECT group_id FROM edit_variant_groups WHERE group_id=? AND creator_id=?",
                (group_id, creator_id),
            ).fetchone()
            if group is None:
                raise ValueError("Variant group was not found for this creator.")
            cur = db.execute(
                """INSERT INTO edit_variants
                (group_id,name,recipe_json,output_path,status,created_at)
                VALUES(?,?,?,?,?,?)""",
                (group_id, name, encoded, output_path, status, self._now()),
            )
            return int(cur.lastrowid)

    def list_variants(self, creator_id: str, group_id: int) -> list[dict]:
        with self._connect() as db:
            group = db.execute(
                "SELECT group_id FROM edit_variant_groups WHERE group_id=? AND creator_id=?",
                (group_id, creator_id),
            ).fetchone()
            if group is None:
                return []
            rows = db.execute(
                """SELECT * FROM edit_variants WHERE group_id=?
                ORDER BY created_at,variant_id""", (group_id,),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["recipe"] = json.loads(item.pop("recipe_json"))
            result.append(item)
        return result
