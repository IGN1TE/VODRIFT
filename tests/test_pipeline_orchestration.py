import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from app.engine.highlights import Highlight
from app.pipeline import PipelineError, create_daily_clip_batch
from app.publishing.queue import PublishingQueue

class PipelineOrchestrationTests(unittest.TestCase):
    def test_creates_two_vertical_clips_and_requires_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "stream.mp4"
            source.write_bytes(b"source")
            output = root / "clips"
            queue = PublishingQueue(root / "queue.sqlite3")
            candidates = [
                Highlight(10, 40, 92, "audio peak"),
                Highlight(80, 110, 85, "sustained audio"),
            ]
            def fake_render(_source, destination, *_args, **_kwargs):
                Path(destination).write_bytes(b"rendered")
                return Path(destination)
            with patch("app.pipeline.analyze_audio", return_value=candidates), \
                 patch("app.pipeline.render_vertical_clip", side_effect=fake_render):
                result = create_daily_clip_batch(source, output, queue, date(2027, 2, 1), "America/St_Johns")
            self.assertEqual(len(result), 2)
            self.assertTrue(all(item["approval_required"] for item in result))
            self.assertEqual({item["status"] for item in queue.list_items()}, {"pending_approval"})

    def test_does_not_schedule_if_fewer_than_two_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "stream.mp4"
            source.write_bytes(b"source")
            queue = PublishingQueue(root / "queue.sqlite3")
            with patch("app.pipeline.analyze_audio", return_value=[Highlight(1, 20, 90, "peak")]):
                with self.assertRaises(PipelineError):
                    create_daily_clip_batch(source, root / "clips", queue,
                                            date(2027, 2, 1), "UTC")
            self.assertEqual(queue.list_items(), [])

if __name__ == "__main__":
    unittest.main()
