import unittest
from unittest.mock import patch
import json

from app.services.updater import _version_tuple, check_for_update, UpdateError, _install_script_text


class UpdaterTests(unittest.TestCase):
    def test_version_parsing(self):
        self.assertGreater(_version_tuple("v1.10.0"), _version_tuple("v1.9.9"))
        self.assertEqual(_version_tuple("0.2.0"), (0, 2, 0, 0))
        self.assertEqual(_version_tuple("v1.2"), _version_tuple("1.2.0.0"))
        self.assertEqual(_version_tuple("1.2.0"), (1, 2, 0, 0))

    @patch("app.services.updater.urllib.request.urlopen")
    def test_latest_release_asset_and_digest(self, mocked):
        release = {
            "tag_name": "v0.3.0", "draft": False, "prerelease": False,
            "html_url": "https://github.com/IGN1TE/VODRIFT/releases/tag/v0.3.0",
            "body": "Release notes",
            "assets": [{
                "name": "VODRIFT-Windows.zip",
                "browser_download_url": "https://github.com/IGN1TE/VODRIFT/releases/download/v0.3.0/VODRIFT-Windows.zip",
                "digest": "sha256:" + "a" * 64,
            }],
        }
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps(release).encode()
        mocked.return_value = Response()
        info = check_for_update("0.2.0")
        self.assertEqual(info.version, "0.3.0")
        self.assertEqual(info.sha256, "a" * 64)

    @patch("app.services.updater.urllib.request.urlopen")
    def test_missing_digest_is_rejected(self, mocked):
        release = {
            "tag_name": "v0.3.0", "draft": False, "prerelease": False,
            "assets": [{
                "name": "VODRIFT-Windows.zip",
                "browser_download_url": "https://github.com/IGN1TE/VODRIFT/releases/download/v0.3.0/VODRIFT-Windows.zip",
            }],
        }
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps(release).encode()
        mocked.return_value = Response()
        with self.assertRaises(UpdateError):
            check_for_update("0.2.0")


if __name__ == "__main__":
    unittest.main()
