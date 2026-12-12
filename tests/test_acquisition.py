import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.services.acquisition import scan_watched_folders, sync_twitch_vods
from app.services.database import Database
from app.services.folder_watcher import FolderWatcher


class AcquisitionTests(unittest.TestCase):
    def test_twitch_sync_upserts_metadata_without_downloading_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "db.sqlite3")
            record = {
                "id": "12345", "title": "Stream archive", "url": "https://twitch.tv/videos/12345",
                "thumbnail_url": "https://example.invalid/thumb.jpg", "created_at": "2026-12-10T10:00:00Z",
                "language": "en", "view_count": 42, "user_name": "creator",
            }
            client = Mock()
            client.get_my_vods.return_value = [record]
            first = sync_twitch_vods(client, db)
            second = sync_twitch_vods(client, db)
            self.assertEqual(first, second)
            self.assertEqual(len(db.list_vods()), 1)
            vod = db.get_vod(first[0])
            self.assertEqual(vod["source"], "twitch")
            self.assertEqual(vod["external_id"], "12345")
            self.assertTrue(vod["file_path"].startswith("twitch://"))
            self.assertEqual(vod["view_count"], 42)
            client.get_my_vods.assert_called_with(limit=50)

    def test_twitch_sync_rejects_unreasonable_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                sync_twitch_vods(Mock(), Database(Path(tmp) / "db.sqlite3"), limit=0)

    def test_watched_folder_scan_is_idempotent_and_keeps_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "capture.mp4"
            source.write_bytes(b"original bytes")
            db = Database(root / "db.sqlite3")
            with patch("app.services.importer.probe_duration", return_value=30.0):
                first = scan_watched_folders(db, [root])
                second = scan_watched_folders(db, [root])
            self.assertEqual(first, second)
            self.assertEqual(len(db.list_vods()), 1)
            self.assertEqual(source.read_bytes(), b"original bytes")

    def test_folder_watcher_scan_once_and_interval_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.mp4").write_bytes(b"clip")
            db = Database(root / "db.sqlite3")
            with patch("app.services.folder_watcher.probe_duration", return_value=5.0):
                watcher = FolderWatcher(db, [root], interval_seconds=5)
                # First observation records the file signature; second confirms stability.
                watcher.scan_once()
                result = watcher.scan_once()
            self.assertEqual(len(result[str(root)]), 1)
            with self.assertRaises(ValueError):
                FolderWatcher(db, [root], interval_seconds=1)


if __name__ == "__main__":
    unittest.main()
