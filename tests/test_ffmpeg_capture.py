"""Tests for FFmpeg live-capture command construction."""
import tempfile
import unittest
from pathlib import Path

from app.services.ffmpeg_capture import build_capture_command


class FFmpegCaptureCommandTests(unittest.TestCase):
    def test_builds_shell_free_segment_muxer_command(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            listing = root / "segments.csv"
            command = build_capture_command("ffmpeg.exe", ["-f", "dshow", "-i", "video=OBS"],
                                            root, 5, listing)
            self.assertEqual(command[0], "ffmpeg.exe")
            self.assertIn("-segment_time", command)
            self.assertIn("-segment_list_type", command)
            self.assertIn("matroska", command)
            self.assertEqual(command[-1], str(root / "capture-%06d.mkv"))
            self.assertNotIn("shell", command)

    def test_rejects_missing_or_invalid_input_args(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(ValueError):
                build_capture_command("ffmpeg", [], root, 5, root / "list.csv")
            with self.assertRaises(ValueError):
                build_capture_command("ffmpeg", ["-i", ""], root, 5, root / "list.csv")

    def test_rejects_unbounded_segment_duration(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for value in (1, 61):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    build_capture_command("ffmpeg", ["-i", "input"], root, value,
                                          root / "list.csv")


if __name__ == "__main__":
    unittest.main()
