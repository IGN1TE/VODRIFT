import tempfile
import unittest
from datetime import date, time
from pathlib import Path

from app.editor.vertical import EditError, write_srt
from app.publishing.queue import PublishingQueue, QueueError, schedule_two_daily, two_daily_slots
from app.integrations.tiktok.client import TikTokClient, TikTokError

class PipelineTests(unittest.TestCase):
    def test_new_queue_item_requires_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"fake-video")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(video, "hello", "America/St_Johns")
            item = queue.list_items()[0]
            self.assertEqual(item["id"], item_id)
            self.assertEqual(item["status"], "pending_approval")
            self.assertEqual(queue.due_approved(), [])
            with self.assertRaises(QueueError):
                queue.mark_publishing(item_id)

    def test_approval_is_required_before_tiktok_publish_call(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"fake-video")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(video)
            client = TikTokClient(access_token="test-token")
            with self.assertRaises(QueueError):
                client.publish_approved(queue, item_id, "SELF_ONLY")
            self.assertEqual(queue.list_items()[0]["status"], "pending_approval")

    def test_approved_item_can_enter_publishing_state(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"fake-video")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(video)
            queue.approve(item_id)
            queue.mark_publishing(item_id)
            queue.set_publish_id(item_id, "publish-123")
            self.assertEqual(queue.list_items()[0]["status"], "publishing")
            queue.mark_published(item_id)
            self.assertEqual(queue.list_items()[0]["status"], "published")

    def test_two_daily_schedule_creates_two_pending_items(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            videos = [root / "one.mp4", root / "two.mp4"]
            for video in videos:
                video.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            ids = schedule_two_daily(queue, videos, date(2027, 1, 5), "America/St_Johns")
            self.assertEqual(len(ids), 2)
            rows = queue.list_items()
            self.assertEqual({row["status"] for row in rows}, {"pending_approval"})
            slots = sorted(row["scheduled_at"] for row in rows)
            self.assertIn("12:00:00", slots[0])
            self.assertIn("18:00:00", slots[1])

    def test_two_daily_schedule_requires_two_videos(self):
        with self.assertRaises(QueueError):
            two_daily_slots(date(2027, 1, 5), "Not/AZone")
        with tempfile.TemporaryDirectory() as folder:
            queue = PublishingQueue(Path(folder) / "queue.sqlite3")
            with self.assertRaises(QueueError):
                schedule_two_daily(queue, [], date(2027, 1, 5), "UTC")

    def test_srt_writer_formats_caption_timestamps(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_srt([{"start": 1.25, "end": 2.5, "text": "Let's go!"}],
                             Path(folder) / "captions.srt")
            self.assertIn("00:00:01,250 --> 00:00:02,500", path.read_text(encoding="utf-8"))
            self.assertIn("Let's go!", path.read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
