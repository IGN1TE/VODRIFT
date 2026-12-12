import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.editor.vertical import EditError, render_vertical_clip, render_layered_vertical_clip, write_srt


class VerticalRenderTests(unittest.TestCase):
    def test_srt_writer_skips_non_finite_timestamps(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "captions.srt"
            write_srt([
                {"start": float("nan"), "end": 3, "text": "invalid start"},
                {"start": 1, "end": float("inf"), "text": "invalid end"},
                {"start": 2, "end": 3, "text": "valid"},
            ], destination)
            content = destination.read_text(encoding="utf-8")
            self.assertIn("valid", content)
            self.assertNotIn("invalid", content)

    def test_non_finite_timing_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            source.write_bytes(b"source")
            for start, duration in ((float("nan"), 5), (0, float("inf"))):
                with self.subTest(start=start, duration=duration):
                    with self.assertRaisesRegex(EditError, "finite numbers"):
                        render_vertical_clip(source, Path(temp) / "out.mp4", start, duration)

    def test_timeout_is_reported_as_edit_error(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            source.write_bytes(b"source")
            with patch("app.editor.vertical.shutil.which", return_value="ffmpeg"), \
                 patch("app.editor.vertical.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("ffmpeg", 240)):
                with self.assertRaisesRegex(EditError, "timed out"):
                    render_vertical_clip(source, Path(temp) / "out.mp4", 0, 5)

    def test_empty_output_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.mp4"
            source.write_bytes(b"source")
            with patch("app.editor.vertical.shutil.which", return_value="ffmpeg"), \
                 patch("app.engine.ffmpeg_encoding.ffmpeg_encoder_listing", return_value="libx264"), \\
                 patch("app.editor.vertical.subprocess.run",
                       return_value=Mock(returncode=0, stderr="")):
                with self.assertRaisesRegex(EditError, "could not render"):
                    render_vertical_clip(source, Path(temp) / "out.mp4", 0, 5)

    def test_layered_render_timeout_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            gameplay = Path(temp) / "game.mp4"
            facecam = Path(temp) / "facecam.mp4"
            gameplay.write_bytes(b"game")
            facecam.write_bytes(b"face")
            with patch("app.editor.vertical.shutil.which", return_value="ffmpeg"), \
                 patch("app.editor.vertical.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("ffmpeg", 240)):
                with self.assertRaisesRegex(EditError, "timed out"):
                    render_layered_vertical_clip(
                        gameplay, facecam, Path(temp) / "out.mp4", 0, 5
                    )


if __name__ == "__main__":
    unittest.main()
