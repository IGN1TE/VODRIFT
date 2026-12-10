import tempfile
import unittest
from pathlib import Path
from app.services.media import VIDEO_SUFFIXES, is_video_file, probe_duration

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

    def test_probe_missing_media_returns_none(self):
        self.assertIsNone(probe_duration(Path("/definitely/not/a/real/file.mp4")))

if __name__ == "__main__":
    unittest.main()
