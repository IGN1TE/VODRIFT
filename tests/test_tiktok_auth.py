"""Security and token-lifecycle tests for TikTok desktop OAuth."""
import hashlib
import threading
import time
import unittest
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen
from unittest.mock import patch

from app.integrations.tiktok import auth


class FakeResponse:
    def __init__(self, payload):
        import json
        self.payload = json.dumps(payload).encode()
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self):
        return self.payload


class TikTokOAuthTests(unittest.TestCase):
    def test_desktop_authorization_uses_hex_sha256_pkce_and_loopback(self):
        flow = auth.TikTokDesktopOAuth("client-key", "video.publish")
        try:
            url = flow.start()
            parsed = urlparse(url)
            query = parse_qs(parsed.query)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "www.tiktok.com")
            self.assertEqual(query["response_type"], ["code"])
            self.assertEqual(query["code_challenge_method"], ["S256"])
            self.assertEqual(query["code_challenge"], [
                hashlib.sha256(flow.code_verifier.encode("ascii")).hexdigest()
            ])
            self.assertTrue(flow.redirect_uri.startswith("http://127.0.0.1:"))
            self.assertTrue(flow.redirect_uri.endswith("/callback/"))
            self.assertGreaterEqual(len(flow.code_verifier), 43)
            self.assertLessEqual(len(flow.code_verifier), 128)
        finally:
            flow.close()

    def test_callback_state_mismatch_is_rejected(self):
        flow = auth.TikTokDesktopOAuth("client-key")
        try:
            flow.start()
            callback = flow.redirect_uri + "?code=secret-code&state=wrong-state"
            with urlopen(callback, timeout=3) as response:
                self.assertEqual(response.status, 200)
            with patch.object(auth, "_token_request") as exchange:
                with self.assertRaises(auth.TikTokOAuthError):
                    flow.finish("client-secret", timeout=2)
                exchange.assert_not_called()
        finally:
            flow.close()

    def test_pending_authorization_can_be_cancelled_without_token_exchange(self):
        flow = auth.TikTokDesktopOAuth("client-key")
        try:
            flow.start()
            cancelled = threading.Event()
            cancelled.set()
            with patch.object(auth, "_token_request") as exchange:
                with self.assertRaisesRegex(auth.TikTokOAuthError, "cancelled"):
                    flow.finish("client-secret", timeout=2, cancel_event=cancelled)
                exchange.assert_not_called()
        finally:
            flow.close()

    def test_callback_exchanges_code_and_saves_rotating_tokens(self):
        flow = auth.TikTokDesktopOAuth("client-key")
        try:
            flow.start()
            callback = flow.redirect_uri + "?code=auth-code&state=" + flow.state
            with urlopen(callback, timeout=3) as response:
                self.assertEqual(response.status, 200)
            tokens = {
                "access_token": "access-new",
                "refresh_token": "refresh-new",
                "expires_in": 7200,
                "refresh_expires_in": 15552000,
                "open_id": "creator-1",
                "scope": "video.publish",
            }
            with patch.object(auth, "_token_request", return_value=tokens) as exchange, \
                 patch.object(auth, "save_token_bundle") as save:
                result = flow.finish("client-secret")
            payload = exchange.call_args.args[0]
            self.assertEqual(payload["code"], "auth-code")
            self.assertEqual(payload["client_secret"], "client-secret")
            self.assertEqual(payload["grant_type"], "authorization_code")
            self.assertEqual(payload["code_verifier"], flow.code_verifier)
            self.assertEqual(payload["redirect_uri"], flow.redirect_uri)
            save.assert_called_once_with(tokens)
            self.assertEqual(result["access_token"], "access-new")
        finally:
            flow.close()

    def test_refresh_rotates_refresh_token_and_persists_new_bundle(self):
        old = {
            "access_token": "expired",
            "refresh_token": "refresh-old",
            "access_expires_at": str(int(time.time()) - 1),
            "refresh_expires_at": str(int(time.time()) + 10000),
            "open_id": "creator-1",
            "scope": "video.publish",
        }
        new = {
            "access_token": "access-rotated",
            "refresh_token": "refresh-rotated",
            "expires_in": 7200,
            "refresh_expires_in": 15552000,
        }
        with patch.object(auth, "load_token_bundle", return_value=old), \
             patch.object(auth, "_token_request", return_value=new) as exchange, \
             patch.object(auth, "save_token_bundle") as save:
            result = auth.refresh_access_token("key", "secret")
        self.assertEqual(result, "access-rotated")
        self.assertEqual(exchange.call_args.args[0]["refresh_token"], "refresh-old")
        save.assert_called_once_with(new)

    def test_expired_refresh_token_requires_reauthorization(self):
        bundle = {
            "access_token": "expired",
            "refresh_token": "refresh-old",
            "access_expires_at": "1",
            "refresh_expires_at": "1",
        }
        with patch.object(auth, "load_token_bundle", return_value=bundle):
            with self.assertRaisesRegex(auth.TikTokOAuthError, "expired"):
                auth.refresh_access_token("key", "secret")


if __name__ == "__main__":
    unittest.main()
