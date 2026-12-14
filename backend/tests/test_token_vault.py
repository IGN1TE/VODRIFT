import tempfile
import threading
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from backend.token_vault import TokenVault, VaultError

class VaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'vault.sqlite3'
        self.key = Fernet.generate_key()
        self.now = 1000
        self.vault = TokenVault(self.path, self.key, clock=lambda: self.now)
        self.bundle = dict(access_token='sample-access-secret', refresh_token='sample-refresh-secret', open_id='creator', scope='video.publish', expires_in=7200, refresh_expires_in=86400)

    def test_credentials_encrypted_and_session_handle_not_stored(self):
        session = self.vault.create(self.bundle)
        data = self.path.read_bytes()
        for secret in (session, self.bundle['access_token'], self.bundle['refresh_token']):
            self.assertNotIn(secret.encode(), data)
        reopened = TokenVault(self.path, self.key, clock=lambda: self.now)
        self.assertEqual(reopened.get(session)['open_id'], 'creator')
        with self.assertRaises(VaultError): TokenVault(self.path, Fernet.generate_key(), clock=lambda: self.now).get(session)

    def test_invalid_or_revoked_session_cannot_read_credentials(self):
        session = self.vault.create(self.bundle)
        with self.assertRaises(VaultError): self.vault.get('invalid')
        self.vault.delete(session)
        with self.assertRaises(VaultError): self.vault.get(session)

    def test_rotated_tokens_are_persisted_without_double_refresh(self):
        session = self.vault.create(self.bundle)
        self.now += 7000
        calls = []
        def refresh(bundle):
            calls.append(bundle['refresh_token'])
            return dict(bundle, access_token='new-access', refresh_token='new-refresh')
        results = []
        def work(): results.append(self.vault.get(session, refresh=refresh)['access_token'])
        threads = [threading.Thread(target=work) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(5)
        self.assertEqual(calls, ['sample-refresh-secret'])
        self.assertEqual(results, ['new-access', 'new-access'])
        self.assertEqual(self.vault.get(session)['refresh_token'], 'new-refresh')

    def test_expired_refresh_token_requires_reconnection(self):
        session = self.vault.create(self.bundle)
        self.now += 86401
        with self.assertRaises(VaultError): self.vault.get(session, refresh=lambda _: self.fail('expired token must not refresh'))

    def test_refresh_cannot_replace_account(self):
        session = self.vault.create(self.bundle)
        self.now += 7000
        with self.assertRaises(VaultError): self.vault.get(session, refresh=lambda b: dict(b, open_id='other'))
