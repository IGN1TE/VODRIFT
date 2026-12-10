import unittest
from pathlib import Path
from app.engine.clipping import ClipError, render_clip

class ClipTests(unittest.TestCase):
    def test_missing_source_fails_cleanly(self):
        with self.assertRaises(ClipError):
            render_clip(Path("/not/a/real/video.mp4"), Path("/tmp/out.mp4"), 0, 5)

    def test_invalid_duration_fails_cleanly(self):
        with self.assertRaises(ClipError):
            render_clip(Path("/not/a/real/video.mp4"), Path("/tmp/out.mp4"), 0, 0)

if __name__ == "__main__":
    unittest.main()
