"""Twitch desktop OAuth using the PKCE authorization-code flow.

Register a Twitch app as a Public client and set its redirect URL to
http://localhost:17563. No client secret is used or stored by this desktop app.
"""
from __future__ import annotations
import base64, hashlib, json, secrets, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
import keyring

SERVICE = "VODRIFT-Twitch"
REDIRECT_URI = "http://localhost:17563"
AUTHORIZE_URL = "https://id.twitch.tv/oauth2/authorize"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
API_BASE = "https://api.twitch.tv/helix"

class TwitchError(RuntimeError):
    pass

class TwitchAuth:
    def __init__(self, client_id: str):
        self.client_id = client_id.strip()
        if not self.client_id:
            raise TwitchError("Enter your Twitch Client ID in VODRIFT settings.")
        self._state = secrets.token_urlsafe(32)
        self._verifier = secrets.token_urlsafe(64)
        self._code: str | None = None
        self._error: str | None = None
        self._server: HTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._started = False
        self._expired = False

    @staticmethod
    def _challenge(verifier: str) -> str:
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    def begin(self) -> str:
        auth = self
        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                state = params.get("state", [""])[0]
                if state != auth._state:
                    auth._error = "Twitch authorization state did not match. Please try again."
                    status, message = 400, "Authorization check failed. You can close this tab."
                elif params.get("error"):
                    auth._error = params.get("error_description", params["error"])[0]
                    status, message = 400, "Twitch authorization was not completed. You can close this tab."
                else:
                    auth._code = params.get("code", [None])[0]
                    status, message = 200, "VODRIFT connected to Twitch. You can return to the app."
                body = ("<html><body style='font-family:Arial;background:#111;color:#eee;padding:40px'>"
                        "<h2>" + message + "</h2></body></html>").encode()
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_args):
                return
        try:
            self._server = HTTPServer(("127.0.0.1", 17563), CallbackHandler)
            self._server.timeout = 1
        except OSError as exc:
            raise TwitchError(f"Could not open the local Twitch callback port 17563: {exc}") from exc
        def serve():
            deadline = time.time() + 300
            while time.time() < deadline and self._code is None and self._error is None:
                self._server.handle_request()
            if self._code is None and self._error is None:
                self._expired = True
            self._server.server_close()
        self._thread = threading.Thread(target=serve, daemon=True)
        self._thread.start()
        params = {
            "client_id": self.client_id, "redirect_uri": REDIRECT_URI,
            "response_type": "code", "scope": "user:read:email",
            "state": self._state, "code_challenge": self._challenge(self._verifier),
            "code_challenge_method": "S256",
        }
        self._started = True
        return AUTHORIZE_URL + "?" + urllib.parse.urlencode(params)

    def finish_if_ready(self) -> dict[str, Any] | None:
        if self._error:
            message = self._error
            self.close()
            raise TwitchError(message)
        if self._expired:
            self.close()
            raise TwitchError("Twitch authorization timed out. Choose Connect Twitch and try again.")
        if not self._code:
            return None
        code, self._code = self._code, None
        try:
            return self._post(TOKEN_URL, {
                "client_id": self.client_id, "code": code, "code_verifier": self._verifier,
                "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI,
            })
        finally:
            self.close()

    def close(self):
        if self._server:
            try: self._server.server_close()
            except OSError: pass
        self._server = None

    def _post(self, url: str, values: dict[str, str]) -> dict[str, Any]:
        body = urllib.parse.urlencode(values).encode()
        request = urllib.request.Request(url, data=body, headers={"Content-Type":"application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode())
        except Exception as exc:
            raise TwitchError(f"Twitch authentication request failed: {exc}") from exc

def save_tokens(tokens: dict[str, Any]) -> None:
    try:
        keyring.set_password(SERVICE, "access_token", tokens["access_token"])
        if tokens.get("refresh_token"):
            keyring.set_password(SERVICE, "refresh_token", tokens["refresh_token"])
    except Exception as exc:
        raise TwitchError(f"Windows credential storage is unavailable: {exc}") from exc

def clear_tokens() -> None:
    for key in ("access_token", "refresh_token"):
        try: keyring.delete_password(SERVICE, key)
        except keyring.errors.PasswordDeleteError: pass

def load_tokens() -> tuple[str | None, str | None]:
    return keyring.get_password(SERVICE, "access_token"), keyring.get_password(SERVICE, "refresh_token")
