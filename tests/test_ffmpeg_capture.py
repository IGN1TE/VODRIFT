"""Tests for FFmpeg live-capture command construction."""
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

from app.services.ffmpeg_capture import build_capture_command, export_saved_moment, LiveCaptureError
from app.services.live_capture import RollingCaptureBuffer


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



    def test_exports_saved_moment_and_cleans_concat_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            buffer = RollingCaptureBuffer(root / 'buffer')
            segment = root / 'buffer' / 'capture-000001.mkv'
            segment.write_bytes(b'segment')
            buffer.add_segment(segment, 0, 5)
            moment = buffer.save_moment(1, 4, 'clutch')
            output = root / 'exports' / 'clutch.mp4'
            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b'mp4')
                self.assertIn('-safe', command)
                self.assertFalse(kwargs.get('shell', True))
                return SimpleNamespace(returncode=0, stderr='')
            with patch('app.services.ffmpeg_capture.subprocess.run', side_effect=fake_run):
                result = export_saved_moment(buffer, moment.moment_id, output, ffmpeg_path='ffmpeg')
            self.assertEqual(result, output.resolve())
            self.assertEqual(result.read_bytes(), b'mp4')
            self.assertEqual(list((root / 'buffer').glob('*.concat.txt')), [])

    def test_failed_export_removes_partial_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            buffer = RollingCaptureBuffer(root / 'buffer')
            segment = root / 'buffer' / 'capture-000001.mkv'
            segment.write_bytes(b'segment')
            buffer.add_segment(segment, 0, 5)
            moment = buffer.save_moment(1, 4)
            output = root / 'failed.mp4'
            def fake_run(command, **kwargs):
                Path(command[-1]).write_bytes(b'partial')
                return SimpleNamespace(returncode=1, stderr='encoding failed')
            with patch('app.services.ffmpeg_capture.subprocess.run', side_effect=fake_run):
                with self.assertRaises(LiveCaptureError):
                    export_saved_moment(buffer, moment.moment_id, output, ffmpeg_path='ffmpeg')
            self.assertFalse(output.exists())

if __name__ == "__main__":
    unittest.main()
