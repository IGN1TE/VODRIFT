from pathlib import Path
import unittest

from app.services.creator_profiles import CreatorProfileStore


class CreatorProfileTests(unittest.TestCase):
    def test_profiles_round_trip_and_preference_merge(self):
        with __import__("tempfile").TemporaryDirectory() as folder:
            store = CreatorProfileStore(Path(folder) / "creator.sqlite3")
            profile = store.save_profile("creator-a", "Streamer A",
                                         {"caption_style": "minimal", "facecam": True})
            self.assertEqual(profile["preferences"]["caption_style"], "minimal")
            updated = store.update_preferences(
                "creator-a", {"facecam": False, "safe_area": "top"})
            self.assertEqual(updated["preferences"], {
                "caption_style": "minimal", "facecam": False, "safe_area": "top"
            })
            self.assertIsNone(store.get_profile("missing"))

    def test_feedback_is_persisted_and_creator_scoped(self):
        with __import__("tempfile").TemporaryDirectory() as folder:
            store = CreatorProfileStore(Path(folder) / "creator.sqlite3")
            store.save_profile("a", "A")
            store.save_profile("b", "B")
            feedback_id = store.record_feedback(
                "a", "clip-42", "rejected", reason="No clear payoff",
                details={"detector": "audio_peak", "confidence": 0.71})
            self.assertGreater(feedback_id, 0)
            events = store.list_feedback("a")
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["clip_id"], "clip-42")
            self.assertEqual(events[0]["details"]["detector"], "audio_peak")
            self.assertEqual(store.list_feedback("b"), [])

    def test_feedback_requires_profile_and_valid_rating(self):
        with __import__("tempfile").TemporaryDirectory() as folder:
            store = CreatorProfileStore(Path(folder) / "creator.sqlite3")
            with self.assertRaises(Exception):
                store.record_feedback("unknown", "clip", "accepted")
            store.save_profile("a", "A")
            with self.assertRaises(ValueError):
                store.record_feedback("a", "clip", "rating", rating=8)
            with self.assertRaises(ValueError):
                store.save_profile("a", "A", {"bad": float("nan")})

    def test_feedback_limit_is_bounded(self):
        with __import__("tempfile").TemporaryDirectory() as folder:
            store = CreatorProfileStore(Path(folder) / "creator.sqlite3")
            store.save_profile("a", "A")
            with self.assertRaises(ValueError):
                store.list_feedback("a", limit=0)


if __name__ == "__main__":
    unittest.main()
