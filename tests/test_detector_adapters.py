import unittest

from app.engine.detectors import Detection
from app.engine.detector_adapters import (
    DetectorAdapter,
    DetectorCapability,
    DetectorRegistry,
)


class FixtureAdapter(DetectorAdapter):
    name = "fixture_game_events"
    version = "0.1"
    capability = DetectorCapability(
        ("gameplay_event", "kill"), ("video",), description="Deterministic test fixture"
    )

    def detect(self, media_path, context=None):
        return [Detection(4, 6, "kill", 0.7, "fixture evidence", "fixture")]


class UnavailableAdapter(FixtureAdapter):
    name = "optional_model"
    def is_available(self):
        return False


class BrokenAdapter(FixtureAdapter):
    name = "broken"
    def detect(self, media_path, context=None):
        raise RuntimeError("model failed to load")


class InvalidAdapter(FixtureAdapter):
    name = "invalid"
    def detect(self, media_path, context=None):
        return ["not a detection"]


class DetectorAdapterTests(unittest.TestCase):
    def setUp(self):
        self.registry = DetectorRegistry()

    def test_capabilities_do_not_execute_or_load_models(self):
        adapter = FixtureAdapter()
        self.registry.register(adapter)
        self.assertEqual(
            self.registry.capabilities()["fixture_game_events"]["event_kinds"],
            ["gameplay_event", "kill"],
        )

    def test_detection_is_sorted_and_gets_adapter_provenance(self):
        self.registry.register(FixtureAdapter())
        batch = self.registry.run("sample.mp4")
        self.assertEqual(len(batch.detections), 1)
        detection = batch.detections[0]
        self.assertEqual(detection.metadata["adapter_name"], "fixture_game_events")
        self.assertEqual(detection.metadata["adapter_version"], "0.1")

    def test_unavailable_adapter_is_reported_without_error(self):
        self.registry.register(UnavailableAdapter())
        batch = self.registry.run("sample.mp4")
        self.assertEqual(batch.unavailable, ("optional_model",))
        self.assertFalse(batch.errors)

    def test_adapter_failure_is_isolated(self):
        self.registry.register(BrokenAdapter())
        self.registry.register(FixtureAdapter())
        batch = self.registry.run("sample.mp4")
        self.assertIn("broken", batch.errors)
        self.assertEqual(len(batch.detections), 1)

    def test_invalid_output_is_reported(self):
        self.registry.register(InvalidAdapter())
        batch = self.registry.run("sample.mp4")
        self.assertIn("non-Detection", batch.errors["invalid"])

    def test_duplicate_and_unknown_names_are_rejected(self):
        self.registry.register(FixtureAdapter())
        with self.assertRaises(ValueError):
            self.registry.register(FixtureAdapter())
        with self.assertRaises(ValueError):
            self.registry.run("sample.mp4", names=["missing"])

    def test_empty_media_path_is_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.run(" ")


if __name__ == "__main__":
    unittest.main()
