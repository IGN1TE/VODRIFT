"""Encrypted staging token store. Internal server component, not a public API."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

class VaultError(RuntimeError):
    pass

class TokenVault:
    """One Railway replica with a private persistent volume; serialize refresh rotation."""
    def __init__(self, database: Path, encryption_key: bytes, *, clock=time.time):
        self.path = Path(database)
        self.cipher = Fernet(encryption_key)
        self.clock = clock
        with self._connection() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS sessions (
                digest TEXT PRIMARY KEY, encrypted BLOB NOT NULL,
                access_until REAL NOT NULL, refresh_until REAL NOT NULL,
                session_until REAL NOT NULL)''')

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _digest(session):
        if not isinstance(session, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', session):
            raise VaultError('Unknown or expired session.')
        return hashlib.sha256(session.encode('ascii')).hexdigest()

    def _encode(self, bundle):
        fields = ('access_token', 'refresh_token', 'open_id', 'scope', 'expires_in', 'refresh_expires_in')
        if any(not isinstance(bundle.get(k), str) or not bundle[k] for k in fields[:4]):
            raise VaultError('Invalid token bundle.')
        if 'video.publish' not in bundle['scope'].split(','):
            raise VaultError('Required permission missing.')
        if any(type(bundle.get(k)) is not int or bundle[k] <= 0 for k in fields[4:]):
            raise VaultError('Invalid token lifetime.')
        now = self.clock()
        return (self.cipher.encrypt(json.dumps({k: bundle[k] for k in fields}).encode()),
                now + bundle['expires_in'], now + bundle['refresh_expires_in'])

    def create(self, bundle):
        session = secrets.token_urlsafe(32)
        encrypted, access_until, refresh_until = self._encode(bundle)
        with self._connection() as db:
            db.execute('INSERT INTO sessions VALUES (?, ?, ?, ?, ?)',
                       (self._digest(session), encrypted, access_until, refresh_until,
                        min(refresh_until, self.clock() + 30 * 86400)))
        return session

    def get(self, session, *, refresh=None):
        """Return credentials only to trusted internal code; never serialize to clients."""
        digest = self._digest(session)
        with self._connection() as db:
            # For staging, use one database-wide write lock through the bounded
            # provider call. This prevents concurrent refresh of a rotating token.
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM sessions WHERE digest=?', (digest,)).fetchone()
            now = self.clock()
            if not row or min(row['refresh_until'], row['session_until']) <= now:
                raise VaultError('Unknown or expired session. Reconnect TikTok.')
            try:
                bundle = json.loads(self.cipher.decrypt(row['encrypted']))
            except (InvalidToken, ValueError):
                raise VaultError('Stored credentials cannot be decrypted.') from None
            if row['access_until'] <= now + 300:
                if refresh is None:
                    raise VaultError('Access token needs refresh.')
                rotated = refresh(bundle)
                if rotated.get('open_id') != bundle['open_id']:
                    raise VaultError('Refresh changed account identity.')
                encrypted, access_until, refresh_until = self._encode(rotated)
                db.execute('UPDATE sessions SET encrypted=?, access_until=?, refresh_until=? WHERE digest=?',
                           (encrypted, access_until, refresh_until, digest))
                return rotated
            return bundle

    def delete(self, session):
        """Delete local session; provider-side revocation must be handled by the caller."""
        with self._connection() as db:
            db.execute('DELETE FROM sessions WHERE digest=?', (self._digest(session),))
