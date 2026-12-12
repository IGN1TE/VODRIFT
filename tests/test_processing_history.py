import tempfile
import unittest
from pathlib import Path

from app.services.database import Database


class ProcessingHistoryTests(unittest.TestCase):
    def test_twitch_metadata_and_processing_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "vodrift.sqlite3")
            vod_id = db.add_twitch_vod({
                "id": "12345", "title": "Ranked clutch", "url": "https://twitch.tv/videos/12345",
                "thumbnail_url": "https://example.invalid/thumb.jpg",
                "created_at": "2026-12-10T10:00:00Z", "duration": "1h2m3s", "language": "en",
                "view_count": 250, "user_name": "creator",
            })
            item = db.get_vod(vod_id)
            self.assertEqual(item["external_id"], "12345")
            self.assertEqual(item["view_count"], 250)
            self.assertEqual(item["duration_seconds"], 3723)
            self.assertEqual(item["broadcaster_name"], "creator")
            history_id = db.record_processing(vod_id, "highlight_analysis", "completed", "3 candidates")
            history = db.list_processing_history(vod_id)
            self.assertEqual(history[0]["id"], history_id)
            self.assertEqual(history[0]["details"], "3 candidates")
            self.assertEqual(db.get_vod(vod_id)["processing_status"], "completed")

    def test_library_search_matches_twitch_broadcaster_and_language_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "vodrift.sqlite3")
            vod_id = db.add_twitch_vod({
                "id": "98765", "title": "Late night stream",
                "user_name": "PixelPilot", "language": "en",
            })
            self.assertEqual([item["id"] for item in db.list_vods("PixelPilot")], [vod_id])
            self.assertEqual([item["id"] for item in db.list_vods("98765")], [vod_id])
            self.assertEqual([item["id"] for item in db.list_vods("en")], [vod_id])

    def test_twitch_duration_is_parsed_and_missing_refresh_preserves_known_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "vodrift.sqlite3")
            vod_id = db.add_twitch_vod({"id": "77", "title": "Stream", "duration": "2h5m"})
            self.assertEqual(db.get_vod(vod_id)["duration_seconds"], 7500)
            db.add_twitch_vod({"id": "77", "title": "Stream renamed"})
            self.assertEqual(db.get_vod(vod_id)["duration_seconds"], 7500)

    def test_twitch_vod_upsert_does_not_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "vodrift.sqlite3")
            first = db.add_twitch_vod({"id": "9", "title": "Old"})
            second = db.add_twitch_vod({"id": "9", "title": "New", "view_count": 10})
            self.assertEqual(first, second)
            self.assertEqual(len(db.list_vods()), 1)
            self.assertEqual(db.get_vod(first)["title"], "New")


if __name__ == "__main__":
    unittest.main()
