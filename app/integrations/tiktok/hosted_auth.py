"""Opt-in client for the restricted VODRIFT hosted TikTok staging service.

No provider secret or refresh token is accepted or persisted here.
This module is not yet wired into MainWindow or the publishing scheduler.
"""
from __future__ import annotations
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import keyring

SERVICE = "VODRIFT-Hosted-TikTok"
MAX_RESPONSE = 16384

class HostedAuthError(RuntimeError):
    pass

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise HostedAuthError("Unexpected backend redirect.")

def _origin(url):
    try:
        u = urllib.parse.urlsplit(url)
        if (u.scheme != "https" or not u.hostname or u.username or u.password or
                u.path not in ("", "/") or u.query or u.fragment or u.port not in (None, 443) or
                not re.fullmatch(r"[a-zA-Z0-9.-]+", u.hostname)):
            raise ValueError()
    except (ValueError, TypeError):
        raise HostedAuthError("Configure the trusted HTTPS backend origin.") from None
    return "https://" + u.hostname.lower()

def _handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", value):
        raise HostedAuthError("Backend returned an invalid session or pairing.")
    return value

class HostedClient:
    def __init__(self, origin, *, opener=None):
        self.origin = _origin(origin)
        self._opener = opener or urllib.request.build_opener(_NoRedirect()).open

    def _request(self, path, method, *, body=None, pilot=None, session=None):
        headers = {"Accept": "application/json", "Cache-Control": "no-store"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if pilot is not None:
            headers["X-VODRIFT-Pilot-Key"] = pilot
        if session is not None:
            headers["Authorization"] = "Bearer " + _handle(session)
        request = urllib.request.Request(self.origin + path,
            data=None if body is None else json.dumps(body).encode(), headers=headers, method=method)
        try:
            with self._opener(request, timeout=35) as response:
                raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError()
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError()
            return result
        except (OSError, ValueError, TypeError, HostedAuthError):
            raise HostedAuthError("Hosted authorization request failed. Check the backend and retry.") from None

    def start(self, redirect, pilot):
        if not isinstance(pilot, str) or not 32 <= len(pilot) <= 256 or not pilot.isascii():
            raise HostedAuthError("A valid staging pilot key is required.")
        result = self._request("/v1/oauth/start", "POST", body={"redirect_uri": redirect}, pilot=pilot)
        if set(result) != {"pairing", "authorization_url", "state"}:
            raise HostedAuthError("Invalid pairing response.")
        _handle(result["pairing"])
        _handle(result["state"])
        try:
            u = urllib.parse.urlsplit(result["authorization_url"])
            q = urllib.parse.parse_qs(u.query)
            if (u.scheme != "https" or u.netloc != "www.tiktok.com" or u.path != "/v2/auth/authorize/" or
                q.get("redirect_uri") != [redirect] or q.get("state") != [result["state"]] or
                q.get("response_type") != ["code"] or q.get("scope") != ["video.publish"] or
                q.get("code_challenge_method") != ["S256"] or u.fragment):
                raise ValueError()
        except (ValueError, TypeError):
            raise HostedAuthError("Backend returned an invalid TikTok authorization URL.") from None
        return result

    def complete(self, pairing, code, state):
        result = self._request("/v1/oauth/complete", "POST",
            body={"pairing": _handle(pairing), "code": code, "state": _handle(state)})
        if set(result) != {"session", "open_id"} or not isinstance(result["open_id"], str) or not result["open_id"]:
            raise HostedAuthError("Invalid session response.")
        _handle(result["session"])
        return result

    def status(self, session):
        result = self._request("/v1/session", "GET", session=session)
        if set(result) != {"connected", "open_id", "scope"} or result["connected"] is not True:
            raise HostedAuthError("Invalid session status.")
        return result

    def disconnect(self, session):
        result = self._request("/v1/session", "DELETE", session=session)
        if result.get("connected") is not False:
            raise HostedAuthError("Hosted session disconnect failed.")
        return result

    def save_session(self, session):
        try:
            keyring.set_password(SERVICE, self.origin, _handle(session))
        except Exception:
            raise HostedAuthError("Could not store the hosted session securely.") from None

    def load_session(self):
        try:
            return keyring.get_password(SERVICE, self.origin)
        except Exception:
            return None

    def clear_session(self):
        try:
            keyring.delete_password(SERVICE, self.origin)
        except keyring.errors.PasswordDeleteError:
            pass

class HostedDesktopOAuth:
    def __init__(self, client):
        self.client = client
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._server = None
        self._thread = None
        self._grant = None
        self._result = None

    def start(self, pilot_key):
        if self._server is not None or self._grant is not None:
            raise HostedAuthError("Use a new authorization flow.")
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                q = urllib.parse.parse_qs(u.query)
                grant = owner._grant
                state = q.get("state", [""])[0]
                if (u.path != "/callback/" or self.headers.get("Host") != owner.host or
                        not grant or not state.isascii() or not secrets.compare_digest(state, grant["state"])):
                    self.send_error(400)
                    return
                code = q.get("code", [""])[0]
                error = q.get("error", [""])[0]
                if (not code or len(code) > 4096) and not error:
                    self.send_error(400)
                    return
                with owner._lock:
                    if owner._result is not None:
                        self.send_error(409)
                        return
                    owner._result = {"code": code, "denied": bool(error)}
                    owner._event.set()
                body = b"VODRIFT received the authorization response. Return to the app."
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_args):
                pass

        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self._server.daemon_threads = True
            self.host = "127.0.0.1:" + str(self._server.server_port)
            self.redirect_uri = "http://" + self.host + "/callback/"
            self._grant = self.client.start(self.redirect_uri, pilot_key)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return self._grant["authorization_url"]
        except BaseException:
            self.close()
            raise

    def finish(self, *, timeout=180, cancel_event=None):
        if self._server is None or self._grant is None:
            raise HostedAuthError("Start authorization first.")
        try:
            deadline = time.monotonic() + timeout
            while not self._event.is_set():
                if cancel_event is not None and cancel_event.is_set():
                    raise HostedAuthError("Authorization cancelled.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise HostedAuthError("Authorization timed out.")
                self._event.wait(min(remaining, 0.2))
            if self._result["denied"]:
                raise HostedAuthError("TikTok authorization was declined.")
            result = self.client.complete(self._grant["pairing"], self._result["code"], self._grant["state"])
            self.client.save_session(result["session"])
            return {"open_id": result["open_id"], "connected": True}
        finally:
            self.close()

    def close(self):
        if self._server is not None:
            if self._thread is not None and self._thread.is_alive():
                self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._server = None
        self._thread = None
