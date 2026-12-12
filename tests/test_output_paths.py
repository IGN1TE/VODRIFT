import tempfile
import unittest
from pathlib import Path

from app.services.output_paths import unique_output_path


class OutputPathTests(unittest.TestCase):
    def test_returns_original_when_path_is_available(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "clip.mp4"
            self.assertEqual(unique_output_path(path), path)

    def test_preserves_existing_files_and_finds_next_available_name(self):
        with tempfile.TemporaryDirectory() as temp:
            original = Path(temp) / "clip.mp4"
            second = Path(temp) / "clip_2.mp4"
            original.write_bytes(b"keep")
            second.write_bytes(b"also keep")
            self.assertEqual(unique_output_path(original), Path(temp) / "clip_3.mp4")
            self.assertEqual(original.read_bytes(), b"keep")
            self.assertEqual(second.read_bytes(), b"also keep")


if __name__ == "__main__":
    unittest.main()
