import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock
from cryptography.fernet import Fernet
from backend.tiktok_oauth import OAuth
from backend.pairing import PairingStore, PairingError
from backend.token_vault import TokenVault
from backend.http_api import StagingAPI

class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.value).encode()

class StagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.key = Fernet.generate_key()
        self.pilot = "test-staging-key-not-a-real-secret-123456"
        self.now = 1000
        tokens = dict(access_token="provider-access", refresh_token="provider-refresh", open_id="creator", scope="video.publish", expires_in=7200, refresh_expires_in=86400)
        self.opener = Mock(return_value=Response(tokens))
        self.oauth = OAuth("test-client", "server-secret", opener=self.opener)
        self.pairings = PairingStore(self.root / "pair.sqlite", self.key, clock=lambda: self.now, hourly_limit=2)
        self.vault = TokenVault(self.root / "vault.sqlite", self.key, clock=lambda: self.now)
        self.api = StagingAPI(self.oauth, self.pairings, self.vault, self.pilot)

    def call(self, path, data=None, method="POST", pilot="", session=""):
        raw = json.dumps(data).encode() if data is not None else b""
        env = dict(REQUEST_METHOD=method, PATH_INFO=path, QUERY_STRING="", CONTENT_TYPE="application/json",
                   CONTENT_LENGTH=str(len(raw)), **{"wsgi.input":io.BytesIO(raw)},
                   HTTP_X_VODRIFT_PILOT_KEY=pilot, HTTP_AUTHORIZATION="Bearer "+session)
        headers = []
        body = b"".join(self.api(env, lambda status, values: headers.append((status, dict(values)))))
        self.assertEqual(headers[0][1]["Cache-Control"], "no-store")
        return int(headers[0][0].split()[0]), json.loads(body)

    def start(self):
        status, result = self.call("/v1/oauth/start", {"redirect_uri":"http://127.0.0.1:3456/callback/"}, pilot=self.pilot)
        self.assertEqual(status, 200)
        return result

    def test_staging_key_and_request_size_required(self):
        self.assertEqual(self.call("/v1/oauth/start", {"redirect_uri":"http://127.0.0.1:3456/callback/"})[0],403)
        self.assertEqual(self.call("/v1/oauth/start", {"redirect_uri":"x"*9000},pilot=self.pilot)[0],400)
        self.opener.assert_not_called()

    def test_persisted_grant_and_session_never_expose_provider_tokens(self):
        start = self.start()
        self.api.pairings = PairingStore(self.root / "pair.sqlite", self.key, clock=lambda:self.now)
        data = dict(pairing=start["pairing"], state=start["state"], code="auth-code")
        status, result = self.call("/v1/oauth/complete",data)
        self.assertEqual(status,200)
        self.assertEqual(set(result),{"session","open_id"})
        self.assertEqual(result["open_id"],"creator")
        self.assertEqual(self.call("/v1/oauth/complete",data)[0],400)
        self.assertEqual(self.call("/v1/session",method="GET")[0],401)
        status, profile = self.call("/v1/session",method="GET",session=result["session"])
        self.assertEqual(status,200)
        self.assertEqual(profile,dict(connected=True,open_id="creator",scope="video.publish"))
        self.assertEqual(self.call("/v1/session",method="DELETE",session=result["session"])[0],200)
        self.assertEqual(self.call("/v1/session",method="GET",session=result["session"])[0],401)
        self.opener.assert_called_once()

    def test_wrong_state_and_expired_pairing_rejected(self):
        start = self.start()
        self.assertEqual(self.call("/v1/oauth/complete",dict(pairing=start["pairing"],state="wrong",code="code"))[0],400)
        self.now += 301
        self.assertEqual(self.call("/v1/oauth/complete",dict(pairing=start["pairing"],state=start["state"],code="code"))[0],400)
        self.opener.assert_not_called()

    def test_atomic_grant_consumption(self):
        start = self.start()
        wins = []
        def consume():
            try: self.pairings.consume(start["pairing"],start["state"])
            except PairingError: return
            wins.append(True)
        threads = [threading.Thread(target=consume) for _ in range(2)]
        for t in threads: t.start()
        for t in threads: t.join(5)
        self.assertEqual(wins,[True])

    def test_global_issuance_budget(self):
        self.start(); self.start()
        self.assertEqual(self.call("/v1/oauth/start",{"redirect_uri":"http://127.0.0.1:3456/callback/"},pilot=self.pilot)[0],400)

    def test_public_posting_disabled(self):
        self.assertEqual(self.call("/v1/publish",{})[0],404)
