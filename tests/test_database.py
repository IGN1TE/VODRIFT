"""Tests for VODRIFT's local metadata store."""
import tempfile
import unittest
from pathlib import Path
from app.services.database import Database

class DatabaseTests(unittest.TestCase):
    def test_add_list_and_remove_vod(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "test.sqlite3")
            item_id = db.add_vod("Sample stream", Path(folder) / "sample.mp4", 12.5)
            rows = db.list_vods()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Sample stream")
            self.assertEqual(rows[0]["duration_seconds"], 12.5)
            self.assertTrue(db.remove_vod(item_id))
            self.assertEqual(db.list_vods(), [])

if __name__ == "__main__":
    unittest.main()
