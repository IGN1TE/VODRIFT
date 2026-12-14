import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.integrations.twitch.client import TwitchClient
from app.integrations.twitch.downloader import (
    download_owned_archive, VodDownloadError, VodDownloadCancelled,
)


class TwitchDownloadTests(unittest.TestCase):
    def test_verify_rejects_other_broadcaster_and_nonpublic_archive(self):
        client = TwitchClient("client")
        client.validate = Mock(return_value={"user_id": "42"})
        client._request = Mock()
        with patch("app.integrations.twitch.client.load_tokens", return_value=("token", None)):
            for record in [
                {"id": "123", "user_id": "43", "type": "archive", "viewable": "public"},
                {"id": "123", "user_id": "42", "type": "archive", "viewable": "private"},
                {"id": "123", "user_id": "42", "type": "highlight", "viewable": "public"},
            ]:
                client._request.return_value = {"data": [record]}
                with self.assertRaises(RuntimeError):
                    client.verify_owned_archive("123")
            record = {"id": "123", "user_id": "42", "type": "archive", "viewable": "public"}
            client._request.return_value = {"data": [record]}
            self.assertEqual(client.verify_owned_archive("123"), record)

    def test_download_success_failure_and_cancel(self):
        for scenario in ("success", "failed", "cancelled", "oversize", "truncated"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp).resolve()
                client = Mock()
                client.verify_owned_archive.return_value = {"duration": "1m40s"}
                events = []
                stop = [False]

                class FakeDownloader:
                    def __init__(self, options):
                        self.options = options
                    def __enter__(self):
                        return self
                    def __exit__(self, *args):
                        pass
                    def download(self, urls):
                        self.urls = urls
                        output = Path(self.options["outtmpl"].replace("%(ext)s", "mp4"))
                        output.write_bytes(b"video")
                        if scenario == "cancelled":
                            stop[0] = True
                        self.options["progress_hooks"][0]({
                            "downloaded_bytes": 5,
                            "total_bytes": 1000 if scenario == "oversize" else 5,
                        })
                        return 1 if scenario == "failed" else 0

                with patch("app.integrations.twitch.downloader.shutil.which", return_value="ffmpeg"), \
                     patch("app.integrations.twitch.downloader.shutil.disk_usage", return_value=Mock(free=10 * 1024**3)), \
                     patch("app.integrations.twitch.downloader.probe_duration", return_value=50.0 if scenario == "truncated" else 100.0):
                    kwargs = dict(downloader_factory=FakeDownloader, cancelled=lambda: stop[0],
                                  on_progress=events.append, max_bytes=100)
                    if scenario == "success":
                        path, duration = download_owned_archive(client, "123", folder, **kwargs)
                        self.assertEqual(path, folder / "twitch_123.mp4")
                        self.assertEqual(duration, 100.0)
                        self.assertTrue(path.is_file())
                        self.assertEqual(events[0]["downloaded_bytes"], 5)
                        self.assertEqual(list(folder.iterdir()), [path])
                    else:
                        error = VodDownloadCancelled if scenario == "cancelled" else VodDownloadError
                        with self.assertRaises(error):
                            download_owned_archive(client, "123", folder, **kwargs)
                        self.assertEqual(list(folder.iterdir()), [])
                    client.verify_owned_archive.assert_called_once_with("123")


if __name__ == "__main__":
    unittest.main()
