import math
import unittest

from app.engine.detectors import Detection, merge_detections


class DetectionSchemaTests(unittest.TestCase):
    def test_detection_round_trips_versioned_evidence(self):
        original = Detection(
            12.5, 18.0, "gameplay_event", 0.91, "model observed a likely event",
            "vision_detector", detector_version="2.1", metadata={"game": "example"},
        )
        restored = Detection.from_dict(original.to_dict())
        self.assertEqual(restored, original)
        self.assertEqual(original.to_dict()["schema_version"], 1)

    def test_unknown_schema_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported detection schema"):
            Detection.from_dict({"schema_version": 99})

    def test_non_finite_confidence_is_rejected(self):
        with self.assertRaises(ValueError):
            Detection(0, 1, "event", math.nan, "evidence", "test")

    def test_merge_preserves_detector_version_and_metadata(self):
        item = Detection(1, 3, "reaction", 0.8, "facecam movement", "vision", "3", {"camera": "cam1"})
        merged = merge_detections([[item]])
        signal = merged[0]["signals"][0]
        self.assertEqual(signal["detector_version"], "3")
        self.assertEqual(signal["metadata"], {"camera": "cam1"})


if __name__ == "__main__":
    unittest.main()
