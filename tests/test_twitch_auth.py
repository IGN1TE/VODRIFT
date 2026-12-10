import unittest
from app.integrations.twitch.auth import TwitchAuth

class TwitchPKCETests(unittest.TestCase):
    def test_challenge_is_url_safe_and_deterministic(self):
        challenge = TwitchAuth._challenge("test-verifier")
        self.assertEqual(challenge, TwitchAuth._challenge("test-verifier"))
        self.assertNotIn("=", challenge)
        self.assertNotIn("+", challenge)
        self.assertNotIn("/", challenge)

if __name__ == "__main__":
    unittest.main()
