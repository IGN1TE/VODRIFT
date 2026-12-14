"""Restricted staging WSGI API. No posting routes or public signup."""
from __future__ import annotations
import json
import secrets
import os
from pathlib import Path
from backend.pairing import PairingStore, PairingError
from backend.tiktok_oauth import OAuth, OAuthError
from backend.token_vault import TokenVault, VaultError

MAX_BODY = 8192

class StagingAPI:
    def __init__(self, oauth, pairings, vault, pilot_key):
        if not isinstance(pilot_key, str) or len(pilot_key) < 32 or not pilot_key.isascii():
            raise ValueError("Configure a random staging pilot key of at least 32 characters.")
        self.oauth = oauth
        self.pairings = pairings
        self.vault = vault
        self.pilot_key = pilot_key

    @staticmethod
    def _json(environ, keys):
        if environ.get("CONTENT_TYPE", "").split(";")[0].lower() != "application/json":
            raise ValueError("Expected JSON.")
        try:
            size = int(environ.get("CONTENT_LENGTH", ""))
        except ValueError:
            raise ValueError("Content length required.") from None
        if size <= 0 or size > MAX_BODY:
            raise ValueError("Invalid request size.")
        raw = environ["wsgi.input"].read(size)
        if len(raw) != size:
            raise ValueError("Incomplete request.")
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            raise ValueError("Invalid JSON.") from None
        if not isinstance(body, dict) or set(body) != set(keys) or any(not isinstance(v, str) for v in body.values()):
            raise ValueError("Invalid request fields.")
        return body

    @staticmethod
    def _bearer(environ):
        header = environ.get("HTTP_AUTHORIZATION", "")
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "bearer" or not value:
            raise VaultError("Session authorization required.")
        return value

    def _route(self, environ):
        route = (environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"))
        if environ.get("QUERY_STRING"):
            return "400 Bad Request", {"error": "Query strings are not accepted."}
        if route == ("GET", "/health"):
            return "200 OK", {"status": "ok", "mode": "staging"}
        if route == ("POST", "/v1/oauth/start"):
            supplied = environ.get("HTTP_X_VODRIFT_PILOT_KEY", "")
            if not isinstance(supplied, str) or not supplied.isascii() or not secrets.compare_digest(supplied, self.pilot_key):
                return "403 Forbidden", {"error": "Staging access required."}
            body = self._json(environ, ["redirect_uri"])
            grant = self.oauth.begin(body["redirect_uri"])
            handle = self.pairings.issue(grant)
            return "200 OK", {"pairing": handle, "authorization_url": grant.url, "state": grant.state}
        if route == ("POST", "/v1/oauth/complete"):
            body = self._json(environ, ["pairing", "code", "state"])
            grant = self.pairings.consume(body["pairing"], body["state"])
            bundle = self.oauth.exchange(grant, body["code"], body["state"])
            session = self.vault.create(bundle)
            return "200 OK", {"session": session, "open_id": bundle["open_id"]}
        if route == ("GET", "/v1/session"):
            bundle = self.vault.get(self._bearer(environ), refresh=self.oauth.refresh)
            return "200 OK", {"connected": True, "open_id": bundle["open_id"], "scope": bundle["scope"]}
        if route == ("DELETE", "/v1/session"):
            self.vault.delete(self._bearer(environ))
            return "200 OK", {"connected": False, "provider_revoked": False}
        return "404 Not Found", {"error": "Unknown endpoint."}

    def __call__(self, environ, start_response):
        try:
            status, payload = self._route(environ)
        except VaultError:
            status, payload = "401 Unauthorized", {"error": "Reconnect your account."}
        except (OAuthError, PairingError, ValueError):
            status, payload = "400 Bad Request", {"error": "Invalid or expired request. Restart authorization if needed."}
        except Exception:
            status, payload = "503 Service Unavailable", {"error": "Service unavailable."}
        body = json.dumps(payload).encode("utf-8")
        start_response(status, [("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff")])
        return [body]

def create_app():
    if os.environ.get("VODRIFT_BACKEND_MODE") != "staging":
        raise RuntimeError("Only explicitly configured staging mode is supported.")
    root = Path(os.environ["VODRIFT_DATA_DIRECTORY"])
    if not root.is_dir():
        raise RuntimeError("Mount a private persistent data directory first.")
    key = os.environ["VODRIFT_VAULT_KEY"].encode("ascii")
    return StagingAPI(OAuth(os.environ["TIKTOK_CLIENT_KEY"], os.environ["TIKTOK_CLIENT_SECRET"]),
        PairingStore(root / "pairings.sqlite3", key), TokenVault(root / "tokens.sqlite3", key),
        os.environ["VODRIFT_PILOT_KEY"])
