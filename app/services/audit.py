"""Append-only local audit trail for sensitive creator actions."""
from __future__ import annotations
import json, sqlite3
from datetime import datetime,timezone
from pathlib import Path

class AuditLog:
    def __init__(self,database:Path):
        self.database=Path(database); self.database.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(self.database) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS audit_events(
                id INTEGER PRIMARY KEY, event TEXT NOT NULL, actor TEXT NOT NULL,
                details_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    def record(self,event:str,details:dict|None=None,actor:str="local_user")->int:
        if not event.strip() or not actor.strip(): raise ValueError("Audit event and actor are required.")
        payload=json.dumps(details or {},sort_keys=True,separators=(",",":"))
        with sqlite3.connect(self.database) as db:
            cur=db.execute("INSERT INTO audit_events(event,actor,details_json,created_at) VALUES(?,?,?,?)",
                (event.strip(),actor.strip(),payload,datetime.now(timezone.utc).isoformat()))
            return int(cur.lastrowid)
    def list_events(self,limit:int=100)->list[dict]:
        if not 1<=limit<=1000: raise ValueError("Limit must be between 1 and 1000.")
        with sqlite3.connect(self.database) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?",(limit,))]
