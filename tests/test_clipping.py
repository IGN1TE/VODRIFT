import unittest
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch, Mock
from app.engine.clipping import ClipError, render_clip

class ClipTests(unittest.TestCase):
    def test_missing_source_fails_cleanly(self):
        with self.assertRaises(ClipError):
            render_clip(Path("/not/a/real/video.mp4"), Path("/tmp/out.mp4"), 0, 5)

    def test_invalid_duration_fails_cleanly(self):
        with self.assertRaises(ClipError):
            render_clip(Path("/not/a/real/video.mp4"), Path("/tmp/out.mp4"), 0, 0)

    def test_non_finite_timing_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            source.write_bytes(b"source")
            for start, duration in ((float("nan"), 5), (0, float("inf")), (float("-inf"), 5)):
                with self.subTest(start=start, duration=duration):
                    with self.assertRaisesRegex(ClipError, "finite numbers"):
                        render_clip(source, Path(temp) / "clip.mp4", start, duration)

    def test_ffmpeg_timeout_becomes_actionable_clip_error(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            source.write_bytes(b"source")
            with patch("app.engine.clipping.ffmpeg_available", return_value=True), \
                 patch("app.engine.clipping.subprocess.run", side_effect=subprocess.TimeoutExpired("ffmpeg", 180)):
                with self.assertRaisesRegex(ClipError, "timed out"):
                    render_clip(source, Path(temp) / "clip.mp4", 0, 5)

    def test_success_requires_nonempty_output_file(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            destination = Path(temp) / "clip.mp4"
            with patch("app.engine.clipping.ffmpeg_available", return_value=True), patch("app.engine.ffmpeg_encoding.ffmpeg_encoder_listing", return_value="libx264"), patch("app.engine.clipping.subprocess.run", return_value=Mock(returncode=0, stderr="")):
                 patch("app.engine.clipping.subprocess.run", return_value=Mock(returncode=0, stderr="")):
                with self.assertRaisesRegex(ClipError, "did not create a usable clip"):
                    render_clip(source, destination, 0, 5)

    def test_success_returns_created_output(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            destination = Path(temp) / "clip.mp4"
            source.write_bytes(b"source")

            def fake_ffmpeg(command, **kwargs):
                if "-encoders" in command:
                    return Mock(returncode=0, stdout="libx264", stderr="")
                Path(command[-1]).write_bytes(b"rendered video")
                return Mock(returncode=0, stdout="", stderr="")

            with patch("app.engine.clipping.ffmpeg_available", return_value=True), \
                 patch("app.engine.clipping.subprocess.run", side_effect=fake_ffmpeg):
                self.assertEqual(render_clip(source, destination, 0, 5), destination)

if __name__ == "__main__":
    unittest.main()
