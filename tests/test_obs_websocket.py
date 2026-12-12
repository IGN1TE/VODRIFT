import base64
import hashlib
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.integrations.obs_websocket import OBSWebSocketClient, OBSWebSocketError


class FakeSocket:
    def __init__(self, messages):
        self.messages = list(messages)
        self.sent = []
        self.closed = False

    def recv(self):
        return self.messages.pop(0)

    def send(self, message):
        self.sent.append(json.loads(message))

    def close(self):
        self.closed = True


def message(op, data):
    return json.dumps({"op": op, "d": data})


class OBSWebSocketTests(unittest.TestCase):
    def test_request_connects_identifies_and_returns_response(self):
        sock = FakeSocket([
            message(0, {"rpcVersion": 1}),
            message(2, {"negotiatedRpcVersion": 1}),
            message(7, {"requestId": "ignored", "requestStatus": {"result": True}}),
        ])
        # The response request ID is generated at runtime, so build it after send.
        def create_connection(*args, **kwargs):
            original_send = sock.send
            def send(payload):
                item = json.loads(payload)
                original_send(payload)
                if item.get("op") == 6:
                    sock.messages[-1] = message(7, {
                        "requestId": item["d"]["requestId"],
                        "requestStatus": {"result": True},
                        "responseData": {"obsVersion": "31.0.0"},
                    })
            sock.send = send
            return sock
        fake_module = SimpleNamespace(create_connection=create_connection)
        with patch.dict(sys.modules, {"websocket": fake_module}):
            result = OBSWebSocketClient().get_version()
        self.assertEqual(result["obsVersion"], "31.0.0")
        self.assertTrue(sock.closed)
        self.assertEqual(sock.sent[0]["op"], 1)
        self.assertEqual(sock.sent[1]["d"]["requestType"], "GetVersion")

    def test_authenticated_connection_uses_obs_challenge_response(self):
        salt, challenge, password = "salt", "challenge", "secret"
        secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
        expected = base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()
        sock = FakeSocket([
            message(0, {"authentication": {"salt": salt, "challenge": challenge}}),
            message(2, {"negotiatedRpcVersion": 1}),
        ])
        def create_connection(*args, **kwargs):
            def send(payload):
                item = json.loads(payload)
                sock.sent.append(item)
                if item.get("op") == 6:
                    sock.messages.append(message(7, {
                        "requestId": item["d"]["requestId"],
                        "requestStatus": {"result": True},
                        "responseData": {"outputActive": True},
                    }))
            sock.send = send
            return sock
        with patch.dict(sys.modules, {"websocket": SimpleNamespace(create_connection=create_connection)}):
            result = OBSWebSocketClient(password=password).get_record_status()
        self.assertEqual(result, {"outputActive": True})
        self.assertEqual(sock.sent[0]["d"]["authentication"], expected)

    def test_obs_rejection_is_reported(self):
        sock = FakeSocket([
            message(0, {}),
            message(2, {}),
        ])
        def create_connection(*args, **kwargs):
            def send(payload):
                item = json.loads(payload)
                sock.sent.append(item)
                if item.get("op") == 6:
                    sock.messages.append(message(7, {
                        "requestId": item["d"]["requestId"],
                        "requestStatus": {"result": False, "comment": "Replay buffer is disabled"},
                    }))
            sock.send = send
            return sock
        with patch.dict(sys.modules, {"websocket": SimpleNamespace(create_connection=create_connection)}):
            with self.assertRaisesRegex(OBSWebSocketError, "Replay buffer is disabled"):
                OBSWebSocketClient().save_replay_buffer()

    def test_invalid_host_and_port_are_rejected(self):
        with self.assertRaises(ValueError):
            OBSWebSocketClient(host="ws://example.com")
        with self.assertRaises(ValueError):
            OBSWebSocketClient(port=70000)


if __name__ == "__main__":
    unittest.main()
