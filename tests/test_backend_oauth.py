import json
import unittest
from urllib.parse import parse_qs, urlparse
from unittest.mock import Mock
from backend.tiktok_oauth import OAuth, OAuthError

class Response:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.data).encode()

class OAuthTests(unittest.TestCase):
    def setUp(self):
        self.tokens = dict(access_token='access', refresh_token='refresh', open_id='owner', scope='video.publish', expires_in=7200, refresh_expires_in=10000)
        self.opener = Mock(return_value=Response(self.tokens))
        self.oauth = OAuth('app-key', 'private-secret', opener=self.opener)

    def test_authorization_url_uses_pkce_and_not_secret(self):
        flow = self.oauth.begin('http://127.0.0.1:3456/callback/')
        query = parse_qs(urlparse(flow.url).query)
        self.assertEqual(query['code_challenge_method'], ['S256'])
        self.assertEqual(len(query['code_challenge'][0]), 64)
        self.assertNotIn('private-secret', flow.url)
        self.assertNotEqual(flow.state, self.oauth.begin(flow.redirect).state)

    def test_rejects_non_loopback_or_unregistered_path(self):
        for uri in ['https://evil.example/callback/', 'http://127.0.0.1:4567/other', 'http://127.0.0.1:4567/callback/?x=y', 'http://127.0.0.1/callback/', 'http://127.0.0.1:4567@evil.example/callback/']:
            with self.subTest(uri=uri), self.assertRaises(OAuthError): self.oauth.begin(uri)

    def test_wrong_state_and_replay_do_not_exchange(self):
        flow = self.oauth.begin('http://127.0.0.1:3456/callback/')
        with self.assertRaises(OAuthError): self.oauth.exchange(flow, 'code', 'wrong')
        self.opener.assert_not_called()
        self.assertEqual(self.oauth.exchange(flow, 'code', flow.state)['open_id'], 'owner')
        with self.assertRaises(OAuthError): self.oauth.exchange(flow, 'code', flow.state)
        self.opener.assert_called_once()
        payload = parse_qs(self.opener.call_args.args[0].data.decode())
        self.assertEqual(payload['client_secret'], ['private-secret'])
        self.assertEqual(payload['code_verifier'], [flow.verifier])

    def test_denied_scope_is_rejected(self):
        self.opener.return_value = Response(dict(self.tokens, scope='user.info.basic'))
        flow = self.oauth.begin('http://127.0.0.1:3456/callback/')
        with self.assertRaises(OAuthError): self.oauth.exchange(flow, 'code', flow.state)

    def test_refresh_preserves_identity_and_rejects_changed_account(self):
        self.opener.return_value = Response(dict(self.tokens, refresh_token='rotated'))
        self.assertEqual(self.oauth.refresh(self.tokens)['refresh_token'], 'rotated')
        self.opener.return_value = Response(dict(self.tokens, open_id='other'))
        with self.assertRaises(OAuthError): self.oauth.refresh(self.tokens)

    def test_provider_error_does_not_expose_credentials(self):
        self.opener.side_effect = RuntimeError('private-secret')
        flow = self.oauth.begin('http://127.0.0.1:3456/callback/')
        with self.assertRaises(OAuthError) as err: self.oauth.exchange(flow, 'code', flow.state)
        self.assertNotIn('private-secret', str(err.exception))
