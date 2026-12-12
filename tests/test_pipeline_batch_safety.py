import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.pipeline import create_daily_clip_batch, PipelineError
from app.publishing.queue import QueueError
from app.services.job_worker import JobCancelled


class PipelineBatchSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "stream.mp4"
        self.source.write_bytes(b"source")
        self.output = self.root / "clips"

    def tearDown(self):
        self.temp.cleanup()

    def candidates(self):
        return [
            SimpleNamespace(start_seconds=0, end_seconds=20, score=90.0, reason="peak"),
            SimpleNamespace(start_seconds=40, end_seconds=60, score=80.0, reason="peak"),
        ]

    def render_file(self, source, destination, *args, **kwargs):
        Path(destination).write_bytes(b"valid-render")

    def run_pipeline(self, render, schedule=None, on_progress=None):
        with (
            patch("app.pipeline.analyze_audio", return_value=self.candidates()),
            patch("app.pipeline.render_vertical_clip", side_effect=render),
            patch("app.pipeline.schedule_two_daily", side_effect=schedule, return_value=[1, 2]),
        ):
            return create_daily_clip_batch(
                self.source, self.output, object(), date(2026, 12, 10), "UTC",
                on_progress=on_progress,
            )

    def test_existing_clip_is_never_overwritten(self):
        self.output.mkdir()
        existing = self.output / "stream_vertical_2026-12-10_1.mp4"
        existing.write_bytes(b"keep-this")
        clips = self.run_pipeline(self.render_file)
        self.assertEqual(existing.read_bytes(), b"keep-this")
        self.assertTrue(Path(clips[0]["path"]).name.endswith("_2.mp4"))

    def test_failed_second_render_removes_first_partial_output(self):
        calls = 0

        def fail_second(source, destination, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                Path(destination).write_bytes(b"first")
                return
            raise OSError("encoder failed")

        with self.assertRaisesRegex(PipelineError, "candidate 2"):
            self.run_pipeline(fail_second)
        self.assertEqual(list(self.output.glob("*.mp4")), [])

    def test_empty_render_is_rejected(self):
        def empty(source, destination, *args, **kwargs):
            Path(destination).touch()

        with self.assertRaisesRegex(PipelineError, "usable file"):
            self.run_pipeline(empty)
        self.assertEqual(list(self.output.glob("*.mp4")), [])

    def test_shutdown_after_first_render_removes_all_daily_outputs(self):
        progress = []

        def stop_after_first(value, message):
            progress.append((value, message))
            if value == 65:
                raise JobCancelled("shutdown requested")

        with self.assertRaises(JobCancelled):
            self.run_pipeline(self.render_file, on_progress=stop_after_first)
        self.assertEqual(list(self.output.glob("*.mp4")), [])

    def test_shutdown_before_queueing_removes_both_daily_outputs(self):
        def stop_before_queue(value, message):
            if value == 95:
                raise JobCancelled("shutdown requested")

        with self.assertRaises(JobCancelled):
            self.run_pipeline(self.render_file, on_progress=stop_before_queue)
        self.assertEqual(list(self.output.glob("*.mp4")), [])

    def test_queue_failure_removes_unqueued_renders(self):
        def fail_schedule(*args, **kwargs):
            raise QueueError("queue unavailable")

        with self.assertRaisesRegex(PipelineError, "queue unavailable"):
            self.run_pipeline(self.render_file, schedule=fail_schedule)
        self.assertEqual(list(self.output.glob("*.mp4")), [])


if __name__ == "__main__":
    unittest.main()
