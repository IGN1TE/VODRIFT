import sys
import types
import unittest
from unittest.mock import patch

from app.engine.scenedetect_adapter import PySceneDetectAdapter


class FakeTimecode:
    def __init__(self, seconds):
        self.seconds = seconds

    def get_seconds(self):
        return self.seconds


class PySceneDetectAdapterTests(unittest.TestCase):
    def _fake_module(self, scenes):
        calls = {}

        class FakeVideo:
            pass

        class FakeSceneManager:
            def add_detector(self, detector):
                calls["detector"] = detector

            def detect_scenes(self, video):
                calls["video"] = video

            def get_scene_list(self):
                return scenes

        class FakeAdaptiveDetector:
            def __init__(self, **kwargs):
                calls["detector_kwargs"] = kwargs

        module = types.ModuleType("scenedetect")
        module.open_video = lambda path: FakeVideo()
        module.SceneManager = FakeSceneManager
        module.AdaptiveDetector = FakeAdaptiveDetector
        return module, calls

    def test_scene_cuts_become_timestamped_evidence_intervals(self):
        scenes = [
            (FakeTimecode(0), FakeTimecode(12)),
            (FakeTimecode(12), FakeTimecode(24)),
            (FakeTimecode(24), FakeTimecode(40)),
        ]
        module, calls = self._fake_module(scenes)
        with patch.dict(sys.modules, {"scenedetect": module}):
            detections = PySceneDetectAdapter().detect("vod.mp4")

        self.assertEqual([(d.start_seconds, d.end_seconds) for d in detections], [(10.0, 14.0), (22.0, 26.0)])
        self.assertEqual([d.kind for d in detections], ["scene_change", "scene_change"])
        self.assertTrue(all(d.source == "pyscenedetect_adaptive" for d in detections))
        self.assertEqual(calls["detector_kwargs"]["min_scene_len"], 15)

    def test_first_scene_start_is_not_misreported_as_a_cut(self):
        module, _ = self._fake_module([
            (FakeTimecode(0), FakeTimecode(30)),
        ])
        with patch.dict(sys.modules, {"scenedetect": module}):
            detections = PySceneDetectAdapter().detect("vod.mp4")
        self.assertEqual(detections, [])

    def test_short_videos_return_no_scene_evidence(self):
        module, _ = self._fake_module([])
        with patch.dict(sys.modules, {"scenedetect": module}):
            detections = PySceneDetectAdapter().detect("vod.mp4")
        self.assertEqual(detections, [])

    def test_unavailable_optional_dependency_is_reported(self):
        adapter = PySceneDetectAdapter()
        with patch("app.engine.scenedetect_adapter.importlib.util.find_spec", return_value=None):
            self.assertFalse(adapter.is_available())


if __name__ == "__main__":
    unittest.main()
