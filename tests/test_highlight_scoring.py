import unittest

from app.engine.detectors import Detection
from app.engine.highlight_scoring import rank_highlights


class HighlightScoringTests(unittest.TestCase):
    def test_chat_evidence_boosts_score_and_explains_why(self):
        candidates = [
            {"start_seconds": 10, "end_seconds": 30, "score": 80, "reason": "audio peak"},
            {"start_seconds": 40, "end_seconds": 60, "score": 90, "reason": "loud section"},
        ]
        evidence = [Detection(15, 20, "chat_spike", 0.9, "chat burst", "twitch_chat")]
        ranked = rank_highlights(candidates, evidence)
        self.assertEqual(ranked[0]["start_seconds"], 10)
        self.assertEqual(ranked[0]["score_breakdown"]["evidence_contributions"]["chat_spike"], 10.8)
        self.assertTrue(any("chat_spike" in reason for reason in ranked[0]["ranking_reasons"]))
        self.assertEqual(ranked[0]["rank_score"], 70.8)

    def test_unmatched_evidence_does_not_change_score(self):
        candidate = {"start_seconds": 0, "end_seconds": 10, "score": 60}
        evidence = [Detection(20, 25, "chat_spike", 1, "elsewhere", "twitch_chat")]
        ranked = rank_highlights([candidate], evidence)
        self.assertEqual(ranked[0]["rank_score"], 45.0)
        self.assertEqual(ranked[0]["score_breakdown"]["evidence_total"], 0)

    def test_creator_weights_are_bounded_and_applied(self):
        candidate = {"start_seconds": 0, "end_seconds": 10, "score": 50}
        evidence = [Detection(1, 2, "clutch", 0.5, "model output", "vision_model")]
        ranked = rank_highlights([candidate], evidence, {"signal_weights": {"gameplay_event": 20}})
        self.assertEqual(ranked[0]["score_breakdown"]["evidence_contributions"]["gameplay_event"], 10)
        with self.assertRaises(ValueError):
            rank_highlights([candidate], evidence, {"signal_weights": {"gameplay_event": 26}})

    def test_invalid_candidate_is_rejected(self):
        with self.assertRaises(ValueError):
            rank_highlights([{"start_seconds": 3, "end_seconds": 2, "score": 50}])

    def test_visual_activity_evidence_adds_its_own_explainable_boost(self):
        candidate = {"start_seconds": 0, "end_seconds": 10, "score": 60}
        evidence = [Detection(2, 5, "visual_activity", 0.5, "high frame change", "ffmpeg")]
        ranked = rank_highlights([candidate], evidence)
        self.assertEqual(ranked[0]["score_breakdown"]["evidence_contributions"]["visual_activity"], 4.0)
        self.assertTrue(any("visual_activity" in reason for reason in ranked[0]["ranking_reasons"]))

    def test_scene_transition_is_a_weak_supporting_signal(self):
        candidate = {"start_seconds": 10, "end_seconds": 30, "score": 60}
        evidence = [Detection(18, 22, "scene_change", 0.6, "adaptive scene transition", "pyscenedetect")]
        ranked = rank_highlights([candidate], evidence)
        self.assertEqual(ranked[0]["score_breakdown"]["evidence_contributions"]["scene_change"], 1.8)
        self.assertTrue(any("scene_change" in reason for reason in ranked[0]["ranking_reasons"]))


if __name__ == "__main__":
    unittest.main()
