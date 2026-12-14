"""TikTok desktop OAuth 2.0 + PKCE and secure token lifecycle.

TikTok desktop Login Kit requires a loopback redirect, PKCE with a hex-encoded
SHA-256 challenge, and rotating refresh tokens. App secrets and user tokens are
stored in the operating-system credential store, never in settings.json.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

import keyring

SERVICE = "VODRIFT-TikTok"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
CALLBACK_PATH = "/callback/"
TOKEN_SKEW_SECONDS = 300


class TikTokOAuthError(RuntimeError):
    """Raised when TikTok authorization or token management fails."""


def _account(name: str) -> str:
    return name


def save_app_credentials(client_key: str, client_secret: str) -> None:
    client_key = client_key.strip()
    client_secret = client_secret.strip()
    if not client_key or not client_secret:
        raise TikTokOAuthError("TikTok Client Key and Client Secret are both required.")
    try:
        keyring.set_password(SERVICE, "client_key", client_key)
        keyring.set_password(SERVICE, "client_secret", client_secret)
    except Exception as exc:
        raise TikTokOAuthError(f"Could not save TikTok developer credentials to the OS credential store: {exc}") from exc


def load_app_credentials() -> tuple[str | None, str | None]:
    try:
        return (keyring.get_password(SERVICE, "client_key"),
                keyring.get_password(SERVICE, "client_secret"))
    except Exception:
        # A machine without an OS credential-store backend is simply disconnected.
        return None, None


def save_token_bundle(tokens: dict[str, Any]) -> None:
    access = str(tokens.get("access_token", "")).strip()
    refresh = str(tokens.get("refresh_token", "")).strip()
    if not access or not refresh:
        raise TikTokOAuthError("TikTok did not return both access and refresh tokens.")
    now = int(time.time())
    values = {
        # Persist the rotated refresh token first: TikTok invalidates the old one
        # as soon as it issues a replacement.
        "refresh_token": refresh,
        "refresh_expires_at": str(now + int(tokens.get("refresh_expires_in", 0))),
        "access_token": access,
        "access_expires_at": str(now + int(tokens.get("expires_in", 0))),
        "open_id": str(tokens.get("open_id", "")),
        "scope": str(tokens.get("scope", "")),
    }
    # Store the rotated refresh token before exposing the new access token.
    try:
        for name, value in values.items():
            keyring.set_password(SERVICE, name, value)
    except Exception as exc:
        raise TikTokOAuthError(f"Could not save TikTok tokens to the OS credential store: {exc}") from exc


def load_token_bundle() -> dict[str, str | None]:
    names = ("access_token", "refresh_token", "access_expires_at",
             "refresh_expires_at", "open_id", "scope")
    try:
        return {name: keyring.get_password(SERVICE, name) for name in names}
    except Exception:
        return {name: None for name in names}


def clear_tokens() -> None:
    for name in ("access_token", "refresh_token", "access_expires_at",
                 "refresh_expires_at", "open_id", "scope"):
        try:
            keyring.delete_password(SERVICE, name)
        except (keyring.errors.PasswordDeleteError, keyring.errors.NoKeyringError):
            pass


def clear_app_credentials() -> None:
    for name in ("client_key", "client_secret"):
        try:
            keyring.delete_password(SERVICE, name)
        except (keyring.errors.PasswordDeleteError, keyring.errors.NoKeyringError):
            pass


def _token_request(payload: dict[str, str], opener: Callable = urllib.request.urlopen) -> dict[str, Any]:
    request = urllib.request.Request(
        TOKEN_URL,
        data=urllib.parse.urlencode(payload).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Cache-Control": "no-cache"},
        method="POST",
    )
    try:
        with opener(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:1000]
        raise TikTokOAuthError(f"TikTok token endpoint returned HTTP {exc.code}: {detail}") from exc
    except (OSError, ValueError, TypeError) as exc:
        raise TikTokOAuthError(f"Could not complete TikTok token request: {exc}") from exc
    if not isinstance(result, dict):
        raise TikTokOAuthError("TikTok token endpoint returned an invalid response.")
    error = result.get("error")
    if isinstance(error, dict):
        error_code = error.get("code")
        if error_code not in (None, "", "ok"):
            raise TikTokOAuthError(f"TikTok token request failed: {error.get('message') or error_code}")
    elif error not in (None, "", "ok"):
        detail = result.get("error_description") or result.get("message") or error
        raise TikTokOAuthError(f"TikTok token request failed: {detail}")
    return result


def refresh_access_token(client_key: str, client_secret: str,
                         *, opener: Callable = urllib.request.urlopen) -> str:
    bundle = load_token_bundle()
    refresh = bundle.get("refresh_token")
    if not refresh:
        raise TikTokOAuthError("TikTok is not connected. Authorize the account again.")
    if bundle.get("refresh_expires_at"):
        try:
            if int(bundle["refresh_expires_at"]) <= int(time.time()):
                raise TikTokOAuthError("TikTok refresh token expired. Reconnect your account.")
        except ValueError:
            raise TikTokOAuthError("Stored TikTok refresh-token expiry is invalid.")
    result = _token_request({
        "client_key": client_key,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh,
    }, opener=opener)
    # TikTok refresh responses may omit unchanged identity or scopes.
    for field in ("open_id", "scope"):
        if field not in result and bundle.get(field):
            result[field] = bundle[field]
    if "video.publish" not in str(result.get("scope", "")).replace(" ", ",").split(","):
        raise TikTokOAuthError("TikTok video.publish permission is missing. Reconnect and grant the required scope.")
    save_token_bundle(result)
    return str(result["access_token"])


def get_valid_access_token(*, client_key: str | None = None,
                           client_secret: str | None = None,
                           opener: Callable = urllib.request.urlopen) -> str:
    stored_key, stored_secret = load_app_credentials()
    client_key = (client_key or stored_key or "").strip()
    client_secret = (client_secret or stored_secret or "").strip()
    if not client_key or not client_secret:
        raise TikTokOAuthError("Configure your TikTok Client Key and Client Secret first.")
    bundle = load_token_bundle()
    access = bundle.get("access_token")
    if access and "video.publish" not in str(bundle.get("scope", "")).replace(" ", ",").split(","):
        raise TikTokOAuthError("TikTok video.publish permission is missing. Reconnect and grant the required scope.")
    if not access:
        raise TikTokOAuthError("TikTok is not connected. Authorize your account first.")
    try:
        expires_at = int(bundle.get("access_expires_at") or "0")
    except ValueError:
        expires_at = 0
    if expires_at <= int(time.time()) + TOKEN_SKEW_SECONDS:
        return refresh_access_token(client_key, client_secret, opener=opener)
    return access


class TikTokDesktopOAuth:
    """One-shot loopback callback server for TikTok's desktop PKCE flow."""

    def __init__(self, client_key: str, scopes: str = "video.publish"):
        self.client_key = client_key.strip()
        self.scopes = scopes.strip()
        if not self.client_key or not self.scopes:
            raise TikTokOAuthError("TikTok Client Key and requested scopes are required.")
        self.state = secrets.token_urlsafe(32)
        # TikTok desktop PKCE specifically requires the hexadecimal SHA-256 digest.
        self.code_verifier = secrets.token_urlsafe(64)[:96]
        self.code_challenge = hashlib.sha256(self.code_verifier.encode("ascii")).hexdigest()
        self._event = threading.Event()
        self._result: dict[str, str] = {}
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.redirect_uri = ""

    def start(self) -> str:
        if self._server is not None:
            raise TikTokOAuthError("A TikTok authorization request is already running.")
        owner = self

        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path != CALLBACK_PATH:
                    self.send_error(404)
                    return
                query = parse_qs(parsed.query)
                state = query.get("state", [""])[0]
                if not secrets.compare_digest(state, owner.state):
                    owner._result = {"error": "TikTok callback state did not match. Try connecting again."}
                elif query.get("error"):
                    owner._result = {"error": query.get("error_description", query["error"])[0]}
                elif query.get("code"):
                    owner._result = {"code": query["code"][0]}
                else:
                    owner._result = {"error": "TikTok returned no authorization code."}
                body = (b"VODRIFT TikTok connection received. You can close this browser tab "
                        b"and return to VODRIFT.")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                owner._event.set()

            def log_message(self, *_args):
                return

        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", 0), CallbackHandler)
            self._server.daemon_threads = True
            port = self._server.server_address[1]
            self.redirect_uri = f"http://127.0.0.1:{port}{CALLBACK_PATH}"
            self._thread = threading.Thread(target=self._server.serve_forever,
                                            name="VODRIFT-TikTok-OAuth", daemon=True)
            self._thread.start()
        except OSError as exc:
            self.close()
            raise TikTokOAuthError(f"Could not start the local TikTok callback: {exc}") from exc
        params = {
            "client_key": self.client_key,
            "response_type": "code",
            "scope": self.scopes,
            "redirect_uri": self.redirect_uri,
            "state": self.state,
            "code_challenge": self.code_challenge,
            "code_challenge_method": "S256",
        }
        return AUTHORIZE_URL + "?" + urllib.parse.urlencode(params)

    def finish(self, client_secret: str, timeout: float = 180,
               *, opener: Callable = urllib.request.urlopen,
               cancel_event: threading.Event | None = None) -> dict[str, Any]:
        if self._server is None:
            raise TikTokOAuthError("Start TikTok authorization before waiting for its callback.")
        try:
            deadline = time.monotonic() + timeout
            while not self._event.is_set():
                if cancel_event is not None and cancel_event.is_set():
                    raise TikTokOAuthError("TikTok authorization was cancelled.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TikTokOAuthError("TikTok authorization timed out. Please try again.")
                self._event.wait(min(0.25, remaining))
            if self._result.get("error"):
                raise TikTokOAuthError(self._result["error"])
            result = _token_request({
                "client_key": self.client_key,
                "client_secret": client_secret.strip(),
                "code": self._result["code"],
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri,
                "code_verifier": self.code_verifier,
            }, opener=opener)
            granted = set(str(result.get("scope", "")).replace(" ", ",").split(","))
            requested = set(self.scopes.replace(" ", ",").split(","))
            if not requested.issubset(granted):
                raise TikTokOAuthError("TikTok did not grant all required permissions. Reconnect and approve video publishing.")
            save_token_bundle(result)
            return result
        finally:
            self.close()

    def close(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None
