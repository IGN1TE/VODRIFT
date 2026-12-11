import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app import config
from app.services.database import Database
from app.services.folder_watcher import FolderWatcher


class WatchedFolderSettingsTests(unittest.TestCase):
    def test_watched_folder_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_dir = Path(tmp)
            config_path = config_dir / "settings.json"
            settings = {
                **config.DEFAULT_SETTINGS,
                "watch_folders_enabled": True,
                "watched_folders": [str(config_dir / "captures")],
                "folder_watch_interval_seconds": 90,
            }
            with patch.object(config, "APP_DIR", config_dir), patch.object(config, "CONFIG_PATH", config_path):
                config.save_settings(settings)
                loaded = config.load_settings()

            self.assertTrue(loaded["watch_folders_enabled"])
            self.assertEqual(loaded["watched_folders"], [str(config_dir / "captures")])
            self.assertEqual(loaded["folder_watch_interval_seconds"], 90)

    def test_watcher_waits_for_recording_to_stabilize_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "capture.mp4"
            source.write_bytes(b"partial recording")
            db = Database(root / "library.sqlite3")
            watcher = FolderWatcher(db, [root], interval_seconds=5)

            with patch("app.services.folder_watcher.probe_duration", return_value=12.0):
                first = watcher.scan_once()
                self.assertEqual(first[str(root)], [])
                self.assertEqual(db.list_vods(), [])

                # A changing file is still being written and must not be imported.
                source.write_bytes(b"recording is still growing")
                second = watcher.scan_once()
                self.assertEqual(second[str(root)], [])
                self.assertEqual(db.list_vods(), [])

                # The next unchanged observation confirms the recording is complete.
                third = watcher.scan_once()

            self.assertEqual(len(third[str(root)]), 1)
            self.assertEqual(len(db.list_vods()), 1)
            self.assertEqual(source.read_bytes(), b"recording is still growing")

    def test_watcher_scans_immediately_and_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "capture.mp4"
            source.write_bytes(b"source recording")
            db = Database(root / "library.sqlite3")
            scanned = threading.Event()
            results = []

            def on_scan(result):
                results.append(result)
                scanned.set()

            watcher = FolderWatcher(db, [root], interval_seconds=5, on_scan=on_scan)
            with patch("app.services.folder_watcher.probe_duration", return_value=12.0):
                watcher.start(scan_immediately=True)
                self.assertTrue(scanned.wait(3), "initial watched-folder scan did not complete")
                watcher.stop(timeout=2)

            self.assertFalse(watcher.running)
            self.assertEqual(len(db.list_vods()), 0)
            self.assertEqual(source.read_bytes(), b"source recording")
            self.assertEqual(len(results), 1)


if __name__ == "__main__":
    unittest.main()
