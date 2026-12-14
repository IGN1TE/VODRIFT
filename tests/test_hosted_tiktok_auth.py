import json
import threading
import unittest
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from app.integrations.tiktok.hosted_auth import HostedClient, HostedDesktopOAuth, HostedAuthError

HANDLE = "s"*43
PAIRING = "p"*43
STATE = "a"*43

class Response:
    def __init__(self, payload): self.raw = json.dumps(payload).encode()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, size): return self.raw[:size]

class HostedAuthTests(unittest.TestCase):
    def test_origin_requires_https_and_no_extra_url_parts(self):
        for url in ["http://example.com","https://user:pass@example.com","https://example.com/route","https://example.com:8443","https://example.com?secret=x"]:
            with self.subTest(url=url), self.assertRaises(HostedAuthError): HostedClient(url)
        self.assertEqual(HostedClient("https://EXAMPLE.com/").origin,"https://example.com")

    def test_completion_returns_only_opaque_session(self):
        opener = Mock(return_value=Response(dict(session=HANDLE,open_id="creator")))
        client = HostedClient("https://example.com",opener=opener)
        self.assertEqual(client.complete(PAIRING,"authorization-code",STATE),dict(session=HANDLE,open_id="creator"))
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url,"https://example.com/v1/oauth/complete")
        self.assertEqual(set(json.loads(request.data)),{"pairing","code","state"})
        opener.return_value = Response(dict(session=HANDLE,open_id="creator",refresh_token="do-not-return"))
        with self.assertRaises(HostedAuthError): client.complete(PAIRING,"code",STATE)

    def test_backend_cannot_send_browser_to_untrusted_origin(self):
        opener = Mock(return_value=Response(dict(pairing=PAIRING,state=STATE,authorization_url="https://evil.example/login")))
        with self.assertRaises(HostedAuthError):
            HostedClient("https://example.com",opener=opener).start("http://127.0.0.1:3456/callback/","k"*32)

    def test_callback_rejects_wrong_state_and_saves_hosted_session(self):
        client = Mock()
        client.start.return_value = dict(pairing=PAIRING,state=STATE,authorization_url="https://www.tiktok.com/v2/auth/authorize/")
        client.complete.return_value = dict(session=HANDLE,open_id="creator")
        flow = HostedDesktopOAuth(client)
        try:
            flow.start("k"*32)
            with self.assertRaises(HTTPError) as err:
                urlopen(flow.redirect_uri+"?code=wrong&state=wrong",timeout=3)
            self.assertEqual(err.exception.code,400)
            with urlopen(flow.redirect_uri+"?"+urlencode(dict(code="right-code",state=STATE)),timeout=3) as res:
                self.assertEqual(res.status,200)
            self.assertEqual(flow.finish(),dict(connected=True,open_id="creator"))
            client.complete.assert_called_once_with(PAIRING,"right-code",STATE)
            client.save_session.assert_called_once_with(HANDLE)
        finally:
            flow.close()

    def test_session_keyring_is_scoped_to_backend_origin(self):
        client=HostedClient("https://example.com")
        with patch("app.integrations.tiktok.hosted_auth.keyring.set_password") as save:
            client.save_session(HANDLE)
            save.assert_called_once_with("VODRIFT-Hosted-TikTok","https://example.com",HANDLE)
