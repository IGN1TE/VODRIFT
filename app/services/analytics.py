"""Local publishing analytics with explicit metric provenance and freshness."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

class AnalyticsStore:
    def __init__(self, database: Path):
        self.database=Path(database); self.database.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS clip_metrics(
                id INTEGER PRIMARY KEY, publish_item_id INTEGER NOT NULL, platform TEXT NOT NULL,
                metric TEXT NOT NULL, value REAL NOT NULL, source TEXT NOT NULL,
                observed_at TEXT NOT NULL, UNIQUE(publish_item_id,platform,metric,source,observed_at))""")
    @contextmanager
    def _connect(self):
        db=sqlite3.connect(self.database); db.row_factory=sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def record(self, publish_item_id:int, platform:str, metric:str, value:float,
               source:str, observed_at:datetime|None=None)->None:
        if publish_item_id<1 or not platform.strip() or not metric.strip() or not source.strip():
            raise ValueError("A valid clip, platform, metric and source are required.")
        if value<0: raise ValueError("Metrics cannot be negative.")
        stamp=observed_at or datetime.now(timezone.utc)
        if stamp.tzinfo is None: raise ValueError("Metric timestamps must include a timezone.")
        with self._connect() as db:
            db.execute("""INSERT OR IGNORE INTO clip_metrics
                (publish_item_id,platform,metric,value,source,observed_at) VALUES(?,?,?,?,?,?)""",
                (publish_item_id,platform.strip(),metric.strip(),float(value),source.strip(),stamp.isoformat()))
    def history(self,publish_item_id:int)->list[dict]:
        with self._connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM clip_metrics WHERE publish_item_id=? ORDER BY observed_at",(publish_item_id,))]
    def leaderboard(self,metric:str="views",platform:str|None=None,limit:int=20)->list[dict]:
        if not 1<=limit<=100: raise ValueError("Limit must be between 1 and 100.")
        query="""SELECT publish_item_id,platform,MAX(value) AS value,
                 MAX(observed_at) AS observed_at,GROUP_CONCAT(DISTINCT source) AS sources
                 FROM clip_metrics WHERE metric=?"""
        args=[metric]
        if platform: query+=" AND platform=?"; args.append(platform)
        query+=" GROUP BY publish_item_id,platform ORDER BY value DESC LIMIT ?"; args.append(limit)
        with self._connect() as db: return [dict(r) for r in db.execute(query,args)]
