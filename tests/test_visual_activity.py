import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.engine.visual_activity import FfmpegVisualActivityAdapter


class VisualActivityTests(unittest.TestCase):
    def test_detects_sustained_frame_changes_with_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "vod.mp4"
            source.write_bytes(b"fixture")
            size = 96 * 54
            frames = [bytes(size), bytes(size), bytes(size), bytes(size), bytes([255]) * size, bytes(size), bytes([255]) * size, bytes(size), bytes(size), bytes(size)]
            payload = b"".join(frames)
            with patch("app.engine.visual_activity.shutil.which", return_value="ffmpeg"), \
                 patch("app.engine.visual_activity.subprocess.run",
                       return_value=SimpleNamespace(returncode=0, stdout=payload, stderr=b"")):
                results = FfmpegVisualActivityAdapter().detect(str(source))

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].kind, "visual_activity")
            self.assertEqual(results[0].source, "ffmpeg_frame_difference")
            self.assertEqual(results[0].metadata["sample_fps"], 0.5)
            self.assertGreaterEqual(results[0].confidence, 0.35)

    def test_missing_ffmpeg_is_reported_as_unavailable(self):
        with patch("app.engine.visual_activity.shutil.which", return_value=None):
            self.assertFalse(FfmpegVisualActivityAdapter().is_available())

    def test_invalid_sampling_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            FfmpegVisualActivityAdapter(sample_fps=5)


if __name__ == "__main__":
    unittest.main()
