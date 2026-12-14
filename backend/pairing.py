"""Durable one-time desktop pairing grants for an isolated staging service."""
from __future__ import annotations
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from backend.tiktok_oauth import Grant

class PairingError(RuntimeError):
    pass

class PairingStore:
    def __init__(self, path: Path, key: bytes, *, clock=time.time, hourly_limit=60):
        self.path = Path(path)
        self.cipher = Fernet(key)
        self.clock = clock
        self.hourly_limit = hourly_limit
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS grants (digest TEXT PRIMARY KEY, payload BLOB NOT NULL, expires REAL NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS issuance (issued REAL NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _digest(handle):
        if not isinstance(handle, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", handle):
            raise PairingError("Invalid or expired pairing.")
        return hashlib.sha256(handle.encode("ascii")).hexdigest()

    def issue(self, grant: Grant):
        handle = secrets.token_urlsafe(32)
        now = self.clock()
        remaining = min(300, grant.expires - time.monotonic())
        if grant.used or remaining <= 0:
            raise PairingError("Invalid or expired pairing.")
        encrypted = self.cipher.encrypt(json.dumps({
            "redirect": grant.redirect, "url": grant.url, "state": grant.state,
            "verifier": grant.verifier}).encode())
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM grants WHERE expires <= ?", (now,))
            db.execute("DELETE FROM issuance WHERE issued <= ?", (now - 3600,))
            if db.execute("SELECT COUNT(*) FROM issuance").fetchone()[0] >= self.hourly_limit:
                raise PairingError("Too many pairing attempts. Try again later.")
            db.execute("INSERT INTO issuance VALUES (?)", (now,))
            db.execute("INSERT INTO grants VALUES (?, ?, ?)",
                       (self._digest(handle), encrypted, now + remaining))
        return handle

    def consume(self, handle, state):
        if not isinstance(state, str) or not state.isascii() or len(state) > 128:
            raise PairingError("Invalid or expired pairing.")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            digest = self._digest(handle)
            row = db.execute("SELECT payload, expires FROM grants WHERE digest=?", (digest,)).fetchone()
            now = self.clock()
            if not row or row[1] <= now:
                raise PairingError("Invalid or expired pairing.")
            try:
                payload = json.loads(self.cipher.decrypt(row[0]))
            except (InvalidToken, ValueError):
                raise PairingError("Invalid or expired pairing.") from None
            if not secrets.compare_digest(state, payload["state"]):
                raise PairingError("Invalid or expired pairing.")
            db.execute("DELETE FROM grants WHERE digest=?", (digest,))
            return Grant(**payload, expires=time.monotonic() + min(300, row[1] - now))
