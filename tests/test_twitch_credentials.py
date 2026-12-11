import os
import unittest
from unittest.mock import patch

from app.integrations.twitch.credentials import default_client_id


class TwitchCredentialResolutionTests(unittest.TestCase):
    def test_environment_client_id_is_trimmed(self):
        with patch.dict(os.environ, {"VODRIFT_TWITCH_CLIENT_ID": "  public-id  "}):
            self.assertEqual(default_client_id(), "public-id")

    def test_missing_client_id_is_empty_for_local_development(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(default_client_id(), "")


if __name__ == "__main__":
    unittest.main()
