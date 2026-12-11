"""Tests for FFmpeg live-capture command construction."""
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
import time
import threading
from concurrent.futures import ThreadPoolExecutor

from app.services.ffmpeg_capture import build_capture_command, export_saved_moment, LiveCaptureError, FFmpegLiveCapture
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


    def test_concurrent_segment_indexing_notifies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            buffer = RollingCaptureBuffer(root)
            segment = root / 'capture-000001.mkv'
            segment.write_bytes(b'captured-media')
            listing = root / 'capture-segments.csv'
            listing.write_text(f'{segment},0.0,5.0\\n', encoding='utf-8')
            seen = []
            capture = FFmpegLiveCapture(buffer, ['-i', 'rtmp://127.0.0.1/live'],
                                        ffmpeg_path='ffmpeg', on_segment=seen.append)
            capture.list_path = listing
            original_add = buffer.add_segment

            def slow_add(*args, **kwargs):
                time.sleep(0.05)
                return original_add(*args, **kwargs)

            barrier = threading.Barrier(3)
            def index():
                barrier.wait()
                capture._index_completed_segments()

            with patch.object(buffer, 'add_segment', side_effect=slow_add):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(index) for _ in range(2)]
                    barrier.wait()
                    for future in futures:
                        future.result(timeout=3)

            self.assertEqual(len(buffer.segments), 1)
            self.assertEqual(len(seen), 1)

    def test_capture_monitor_indexes_completed_ffmpeg_csv_segments(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            buffer = RollingCaptureBuffer(root)
            segment = root / 'capture-000001.mkv'
            segment.write_bytes(b'captured-media')
            listing = root / 'capture-segments.csv'
            listing.write_text(f'{segment},0.0,5.0\n', encoding='utf-8')
            seen = []
            capture = FFmpegLiveCapture(buffer, ['-i', 'rtmp://127.0.0.1/live'],
                                        ffmpeg_path='ffmpeg', on_segment=seen.append)
            capture.list_path = listing
            capture._started_at = time.monotonic()
            capture._index_completed_segments()
            self.assertEqual(len(buffer.segments), 1)
            self.assertEqual(seen[0].filename, segment.name)
            moment = capture.save_recent_moment(4, 'test moment')
            self.assertEqual(buffer.moments[0].moment_id, moment.moment_id)

if __name__ == "__main__":
    unittest.main()
