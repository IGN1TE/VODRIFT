import tempfile
import unittest
from pathlib import Path
from app.services.media import VIDEO_SUFFIXES, is_video_file, probe_duration, validate_clip_range

class MediaTests(unittest.TestCase):
    def test_supported_extensions_are_case_insensitive(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "capture.MP4"
            path.touch()
            self.assertTrue(is_video_file(path))
            self.assertFalse(is_video_file(Path(folder) / "missing.mp4"))

    def test_unknown_extension_is_not_video(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "notes.txt"
            path.touch()
            self.assertFalse(is_video_file(path))

    def test_clip_range_accepts_valid_range(self):
        self.assertIsNone(validate_clip_range(12.5, 30, 100))

    def test_clip_range_rejects_negative_start_and_nonpositive_duration(self):
        for start, duration in ((-1, 10), (0, 0), (0, -1)):
            with self.subTest(start=start, duration=duration):
                with self.assertRaises(ValueError):
                    validate_clip_range(start, duration)

    def test_clip_range_rejects_start_at_or_after_end(self):
        with self.assertRaisesRegex(ValueError, "past the end"):
            validate_clip_range(100, 1, 100)

    def test_clip_range_rejects_duration_past_source_end(self):
        with self.assertRaisesRegex(ValueError, "Only 5.00 seconds remain"):
            validate_clip_range(95, 10, 100)

    def test_clip_range_allows_unknown_source_duration(self):
        self.assertIsNone(validate_clip_range(500, 30, None))

    def test_probe_missing_media_returns_none(self):
        self.assertIsNone(probe_duration(Path("/definitely/not/a/real/file.mp4")))

if __name__ == "__main__":
    unittest.main()
