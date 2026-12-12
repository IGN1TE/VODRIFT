import unittest
from unittest.mock import patch
from app.integrations.twitch.auth import TwitchAuth, TwitchError

class TwitchPKCETests(unittest.TestCase):
    def test_packaged_client_id_uses_shared_build_environment_value(self):
        from app.integrations.twitch.credentials import default_client_id
        with patch.dict("os.environ", {"VODRIFT_TWITCH_CLIENT_ID": "shared-public-client-id"}):
            self.assertEqual(default_client_id(), "shared-public-client-id")

    def test_challenge_is_url_safe_and_deterministic(self):
        challenge = TwitchAuth._challenge("test-verifier")
        self.assertEqual(challenge, TwitchAuth._challenge("test-verifier"))
        self.assertNotIn("=", challenge)
        self.assertNotIn("+", challenge)
        self.assertNotIn("/", challenge)

    def test_expired_authorization_returns_actionable_error(self):
        auth = TwitchAuth("client-id")
        auth._expired = True
        with self.assertRaisesRegex(TwitchError, "timed out"):
            auth.finish_if_ready()

    def test_token_exchange_failure_still_closes_callback_server(self):
        from unittest.mock import patch
        auth = TwitchAuth("client-id")
        auth._code = "authorization-code"
        with patch.object(auth, "_post", side_effect=TwitchError("token exchange failed")):
            with self.assertRaisesRegex(TwitchError, "token exchange failed"):
                auth.finish_if_ready()
        self.assertIsNone(auth._server)

if __name__ == "__main__":
    unittest.main()
