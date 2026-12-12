import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.database import Database
from app.services.importer import discover_videos, import_folder


class ImporterTests(unittest.TestCase):
    def test_discover_supported_files_and_ignore_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.mp4").write_bytes(b"video")
            (root / "notes.txt").write_text("ignore")
            (root / "b.MKV").write_bytes(b"video")
            self.assertEqual([p.name for p in discover_videos(root)], ["a.mp4", "b.MKV"])

    def test_import_folder_is_idempotent_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "stream.mp4"
            source.write_bytes(b"original")
            db = Database(root / "db.sqlite3")
            with patch("app.services.importer.probe_duration", return_value=12.5):
                first = import_folder(db, root)
                second = import_folder(db, root)
            self.assertEqual(first, second)
            self.assertEqual(len(db.list_vods()), 1)
            self.assertEqual(source.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
