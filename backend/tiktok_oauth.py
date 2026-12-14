"""Server-side TikTok desktop OAuth primitives; never expose token bundles to clients."""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

AUTHORIZE = 'https://www.tiktok.com/v2/auth/authorize/'
TOKEN = 'https://open.tiktokapis.com/v2/oauth/token/'

class OAuthError(RuntimeError):
    pass

@dataclass
class Grant:
    redirect: str
    url: str = field(repr=False)
    state: str = field(repr=False)
    verifier: str = field(repr=False)
    expires: float
    used: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

class OAuth:
    def __init__(self, client_key, client_secret, *, opener=urllib.request.urlopen):
        if not client_key or not client_secret:
            raise OAuthError('TikTok developer credentials are not configured.')
        self.key = client_key
        self._secret = client_secret
        self._opener = opener

    def begin(self, redirect: str) -> Grant:
        try:
            u = urllib.parse.urlsplit(redirect)
            port = u.port
            if not port or not 1 <= port <= 65535 or redirect != f'http://127.0.0.1:{port}/callback/':
                raise ValueError()
        except (TypeError, ValueError):
            raise OAuthError('Use the registered IPv4 loopback callback URI.') from None
        verifier = secrets.token_urlsafe(48)
        state = secrets.token_urlsafe(32)
        query = urllib.parse.urlencode({'client_key': self.key, 'response_type': 'code',
            'scope': 'video.publish', 'redirect_uri': redirect, 'state': state,
            'code_challenge': hashlib.sha256(verifier.encode('ascii')).hexdigest(),
            'code_challenge_method': 'S256', 'disable_auto_auth': '1'})
        return Grant(redirect, AUTHORIZE + '?' + query, state, verifier, time.monotonic() + 300)

    def exchange(self, grant: Grant, code: str, state: str) -> dict:
        if not isinstance(state, str) or not state.isascii() or not isinstance(code, str) or not 0 < len(code) <= 4096:
            raise OAuthError('Invalid authorization response.')
        with grant.lock:
            if grant.used or time.monotonic() >= grant.expires or not secrets.compare_digest(grant.state, state):
                raise OAuthError('Invalid, expired or previously used authorization grant.')
            grant.used = True
        return self._request({'grant_type': 'authorization_code', 'code': code,
                              'redirect_uri': grant.redirect, 'code_verifier': grant.verifier})

    def refresh(self, previous: dict) -> dict:
        if not previous.get('refresh_token') or not previous.get('open_id'):
            raise OAuthError('Reconnect your TikTok account.')
        result = self._request({'grant_type': 'refresh_token', 'refresh_token': previous['refresh_token']}, previous)
        if result['open_id'] != previous['open_id']:
            raise OAuthError('TikTok account changed; reconnect the original account.')
        return result

    def _request(self, payload: dict, previous: dict | None = None) -> dict:
        req = urllib.request.Request(TOKEN,
            data=urllib.parse.urlencode(dict(payload, client_key=self.key, client_secret=self._secret)).encode(),
            headers={'Content-Type': 'application/x-www-form-urlencoded', 'Cache-Control': 'no-store'}, method='POST')
        try:
            with self._opener(req, timeout=20) as response:
                result = json.loads(response.read())
        except Exception:
            raise OAuthError('TikTok token request failed. Try connecting again.') from None
        if not isinstance(result, dict) or result.get('error'):
            raise OAuthError('TikTok rejected the authorization request.')
        if previous:
            for key in ('open_id', 'scope'):
                if key not in result:
                    result[key] = previous.get(key)
        if any(not isinstance(result.get(key), str) or not result[key] for key in ('access_token', 'refresh_token', 'open_id', 'scope')):
            raise OAuthError('TikTok returned an incomplete token bundle.')
        if 'video.publish' not in result['scope'].split(','):
            raise OAuthError('TikTok video.publish permission was not granted.')
        for key in ('expires_in', 'refresh_expires_in'):
            if type(result.get(key)) is not int or result[key] <= 0:
                raise OAuthError('TikTok returned an invalid token lifetime.')
        # The caller must persist this bundle in a server-side vault, never log or return it.
        return {key: result[key] for key in ('access_token', 'refresh_token', 'open_id', 'scope', 'expires_in', 'refresh_expires_in')}
