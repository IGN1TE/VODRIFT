"""Tests for bounded live-capture segment retention and recovery."""
import tempfile
import unittest
from pathlib import Path

from app.services.live_capture import CaptureBufferError, RollingCaptureBuffer


class RollingCaptureBufferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def segment(self, name, size=4):
        path = self.root / name
        path.write_bytes(b"x" * size)
        return path

    def test_retains_only_configured_duration(self):
        buffer = RollingCaptureBuffer(self.root, max_duration_seconds=10, max_bytes=100)
        buffer.add_segment(self.segment("one.mkv"), 0, 5)
        buffer.add_segment(self.segment("two.mkv"), 5, 10)
        buffer.add_segment(self.segment("three.mkv"), 10, 15)
        self.assertEqual([item.segment_id for item in buffer.segments], ["two", "three"])
        self.assertFalse((self.root / "one.mkv").exists())

    def test_saved_moment_pins_segments_across_restart(self):
        buffer = RollingCaptureBuffer(self.root, max_duration_seconds=10, max_bytes=100)
        buffer.add_segment(self.segment("one.mkv"), 0, 5)
        moment = buffer.save_moment(1, 4, "clutch")
        buffer.add_segment(self.segment("two.mkv"), 5, 10)
        recovered = RollingCaptureBuffer(self.root, max_duration_seconds=10, max_bytes=100)
        self.assertEqual([p.name for p in recovered.moment_paths(moment.moment_id)], ["one.mkv"])
        self.assertEqual(recovered.moments[0].label, "clutch")

    def test_hard_byte_limit_rejects_new_segment_when_saved_segment_is_pinned(self):
        buffer = RollingCaptureBuffer(self.root, max_duration_seconds=100, max_bytes=5)
        buffer.add_segment(self.segment("one.mkv", 4), 0, 1)
        buffer.save_moment(0, 1)
        with self.assertRaises(CaptureBufferError):
            buffer.add_segment(self.segment("two.mkv", 4), 1, 2)
        self.assertEqual(buffer.bytes_used, 4)
        self.assertFalse((self.root / "two.mkv").exists())

    def test_unindexed_partial_segment_is_removed_on_recovery(self):
        buffer = RollingCaptureBuffer(self.root)
        buffer.add_segment(self.segment("valid.mkv"), 0, 1)
        self.segment("partial.tmp")
        recovered = RollingCaptureBuffer(self.root)
        self.assertTrue((self.root / "valid.mkv").exists())
        self.assertFalse((self.root / "partial.tmp").exists())
        self.assertEqual(len(recovered.segments), 1)

    def test_rejects_path_outside_buffer(self):
        buffer = RollingCaptureBuffer(self.root)
        outside = self.root.parent / "outside.mkv"
        outside.write_bytes(b"x")
        try:
            with self.assertRaises(CaptureBufferError):
                buffer.add_segment(outside, 0, 1)
        finally:
            outside.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
