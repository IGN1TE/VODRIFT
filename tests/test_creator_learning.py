import tempfile
import unittest
from pathlib import Path

from app.services.creator_profiles import CreatorProfileStore
from app.services.creator_learning import CreatorLearningService


class CreatorLearningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.profiles = CreatorProfileStore(Path(self.temp.name) / "db.sqlite")
        self.profiles.save_profile("one", "One", {"signal_weights": {"chat_spike": 12}})
        self.profiles.save_profile("two", "Two")
        self.learning = CreatorLearningService(self.profiles)

    def tearDown(self):
        self.temp.cleanup()

    def test_insufficient_feedback_does_not_change_proposal(self):
        self.profiles.record_feedback("one", "c1", "accepted", details={"signal_category": "chat_spike"})
        result = self.learning.recommend_signal_weights("one")
        self.assertEqual(result["signal_weights"]["chat_spike"]["proposed"], 12)
        self.assertEqual(result["signal_weights"]["chat_spike"]["status"], "insufficient_feedback")
        self.assertFalse(result["applied"])

    def test_balanced_feedback_proposes_bounded_increase(self):
        for index in range(3):
            self.profiles.record_feedback("one", f"c{index}", "accepted", details={"signal_category": "chat_spike"})
        result = self.learning.recommend_signal_weights("one")
        self.assertEqual(result["signal_weights"]["chat_spike"]["proposed"], 13)
        self.assertEqual(self.profiles.get_profile("one")["preferences"]["signal_weights"]["chat_spike"], 12)

    def test_rejections_reduce_weight_and_explicit_apply_persists(self):
        for index in range(3):
            self.profiles.record_feedback("one", f"c{index}", "rejected", details={"signal_category": "gameplay_event"})
        result = self.learning.recommend_signal_weights("one")
        self.assertEqual(result["signal_weights"]["gameplay_event"]["proposed"], 15)
        applied = self.learning.apply_recommendations("one", result)
        self.assertTrue(applied["applied"])
        self.assertEqual(applied["preferences"]["signal_weights"]["gameplay_event"], 15)

    def test_creator_isolation_and_invalid_apply(self):
        for index in range(3):
            self.profiles.record_feedback("one", f"c{index}", "accepted", details={"signal_category": "facecam_reaction"})
        result = self.learning.recommend_signal_weights("one")
        with self.assertRaises(ValueError):
            self.learning.apply_recommendations("two", result)

    def test_unknown_feedback_signal_is_ignored(self):
        for index in range(5):
            self.profiles.record_feedback("one", f"c{index}", "accepted", details={"signal_category": "unknown"})
        result = self.learning.recommend_signal_weights("one")
        self.assertEqual(result["signal_weights"]["chat_spike"]["samples"], 0)


if __name__ == "__main__":
    unittest.main()
