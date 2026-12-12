"""OBS Studio WebSocket v5 helpers for recording and replay-buffer controls."""
from __future__ import annotations

import base64
import hashlib
import json
import uuid
from typing import Any


class OBSWebSocketError(RuntimeError):
    """Raised when OBS is unreachable or rejects a WebSocket request."""


def _authentication(password: str, salt: str, challenge: str) -> str:
    secret = base64.b64encode(hashlib.sha256((password + salt).encode("utf-8")).digest()).decode("ascii")
    return base64.b64encode(hashlib.sha256((secret + challenge).encode("utf-8")).digest()).decode("ascii")


class OBSWebSocketClient:
    """Small, request-scoped OBS WebSocket v5 client.

    Each operation opens a fresh authenticated connection, sends one request and
    closes it. This avoids keeping a stale socket alive across sleep/network changes.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 4455, password: str = "", timeout: float = 8):
        host = str(host).strip()
        if not host or any(char in host for char in "/\\\r\n"):
            raise ValueError("Enter a valid OBS WebSocket host name or IP address.")
        if not 1 <= int(port) <= 65535:
            raise ValueError("OBS WebSocket port must be between 1 and 65535.")
        if timeout <= 0:
            raise ValueError("OBS WebSocket timeout must be positive.")
        self.host, self.port, self.password, self.timeout = host, int(port), str(password), float(timeout)

    def request(self, request_type: str, request_data: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            import websocket
        except ImportError as exc:
            raise OBSWebSocketError("OBS controls require websocket-client. Reinstall or update VODRIFT.") from exc

        socket = None
        try:
            socket = websocket.create_connection(
                f"ws://{self.host}:{self.port}",
                timeout=self.timeout,
                enable_multithread=True,
            )
            hello = json.loads(socket.recv())
            if hello.get("op") != 0:
                raise OBSWebSocketError("OBS returned an invalid WebSocket hello message.")
            hello_data = hello.get("d") or {}
            auth_data = hello_data.get("authentication")
            identify: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
            if auth_data:
                if not self.password:
                    raise OBSWebSocketError("OBS requires a WebSocket password. Enter it in VODRIFT.")
                identify["authentication"] = _authentication(
                    self.password, str(auth_data.get("salt", "")), str(auth_data.get("challenge", ""))
                )
            socket.send(json.dumps({"op": 1, "d": identify}))
            identified = json.loads(socket.recv())
            if identified.get("op") != 2:
                raise OBSWebSocketError("OBS did not complete WebSocket authentication.")

            request_id = uuid.uuid4().hex
            socket.send(json.dumps({
                "op": 6,
                "d": {
                    "requestType": str(request_type),
                    "requestId": request_id,
                    "requestData": request_data or {},
                },
            }))
            while True:
                response = json.loads(socket.recv())
                if response.get("op") != 7:
                    continue
                data = response.get("d") or {}
                if data.get("requestId") != request_id:
                    continue
                status = data.get("requestStatus") or {}
                if not status.get("result"):
                    comment = str(status.get("comment") or "OBS rejected the request.")
                    raise OBSWebSocketError(f"{request_type} failed: {comment}")
                return data.get("responseData") or {}
        except OBSWebSocketError:
            raise
        except Exception as exc:
            raise OBSWebSocketError(f"Could not communicate with OBS: {exc}") from exc
        finally:
            if socket is not None:
                try:
                    socket.close()
                except Exception:
                    pass

    def get_version(self) -> dict[str, Any]:
        return self.request("GetVersion")

    def get_record_status(self) -> dict[str, Any]:
        return self.request("GetRecordStatus")

    def start_recording(self) -> dict[str, Any]:
        return self.request("StartRecord")

    def stop_recording(self) -> dict[str, Any]:
        return self.request("StopRecord")

    def save_replay_buffer(self) -> dict[str, Any]:
        return self.request("SaveReplayBuffer")
