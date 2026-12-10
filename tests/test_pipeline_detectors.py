import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.engine.detectors import Detection
from app.engine.detector_adapters import DetectorAdapter, DetectorCapability, DetectorRegistry
from app.pipeline import create_daily_clip_batch


class FixtureVisionAdapter(DetectorAdapter):
    name = "fixture_vision"
    version = "test-1"
    capability = DetectorCapability(("kill",), ("video",))

    def detect(self, media_path, context=None):
        return [Detection(5, 12, "kill", 0.95, "fixture event", "fixture_model")]


class PipelineDetectorIntegrationTests(unittest.TestCase):
    def test_registry_evidence_changes_ranking_and_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"source")
            registry = DetectorRegistry()
            registry.register(FixtureVisionAdapter())
            candidates = [
                SimpleNamespace(start_seconds=0, end_seconds=20, score=70.0, reason="audio"),
                SimpleNamespace(start_seconds=40, end_seconds=60, score=90.0, reason="audio"),
            ]
            with patch("app.pipeline.analyze_audio", return_value=candidates), \
                 patch("app.pipeline.render_vertical_clip", side_effect=lambda source, dest, *args, **kwargs: Path(dest).write_bytes(b"rendered")), \
                 patch("app.pipeline.schedule_two_daily", return_value=[1, 2]):
                clips = create_daily_clip_batch(
                    source, root / "out", object(), date(2026, 12, 10), "UTC",
                    detector_registry=registry,
                )
            self.assertEqual(len(clips), 2)
            self.assertEqual(clips[0]["start_seconds"], 0)
            self.assertEqual(clips[0]["detector_status"], {"unavailable": [], "errors": {}})
            self.assertEqual(clips[0]["adaptive_recipe"]["zoom"], "emphasis")
            self.assertGreater(clips[0]["score"], clips[1]["score"])


if __name__ == "__main__":
    unittest.main()
