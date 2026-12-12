"""Tests for the manual social-video export workflow."""
import tempfile
import unittest
from pathlib import Path

from app.publishing.exporter import export_approved_clips
from app.publishing.queue import PublishingQueue, QueueError


class ApprovedClipExportTests(unittest.TestCase):
    def test_exports_only_approved_clips_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"finished video")
            queue = PublishingQueue(root / "queue.sqlite3")
            pending = queue.enqueue(source, "not approved", "UTC")
            approved = queue.enqueue(source, "Funny clutch moment!", "UTC")
            queue.approve(approved)

            exported = export_approved_clips(queue, root / "TikTok Uploads")

            self.assertEqual(len(exported), 1)
            self.assertIn("funny-clutch-moment", exported[0].name)
            self.assertEqual(exported[0].read_bytes(), b"finished video")
            self.assertEqual(source.read_bytes(), b"finished video")
            self.assertEqual(queue.list_items()[0]["status"], "approved")
            self.assertEqual(queue.list_items()[1]["status"], "pending_approval")

    def test_repeat_export_is_idempotent_for_unchanged_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"same")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(source, timezone="UTC")
            queue.approve(item_id)
            destination = root / "TikTok Uploads"

            first = export_approved_clips(queue, destination)
            second = export_approved_clips(queue, destination)

            self.assertEqual(first, second)
            self.assertEqual(len(list(destination.glob("*.mp4"))), 1)

    def test_requires_approved_clips(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            queue.enqueue(source, timezone="UTC")
            with self.assertRaises(QueueError):
                export_approved_clips(queue, root / "TikTok Uploads")


    def test_repeat_export_versions_changed_file_even_when_size_is_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"first")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(source, "same clip", "UTC")
            queue.approve(item_id)
            destination = root / "TikTok Uploads"

            first = export_approved_clips(queue, destination)
            source.write_bytes(b"other")
            second = export_approved_clips(queue, destination)

            self.assertEqual(first[0].stat().st_size, second[0].stat().st_size)
            self.assertNotEqual(first[0], second[0])
            self.assertEqual(first[0].read_bytes(), b"first")
            self.assertEqual(second[0].read_bytes(), b"other")

if __name__ == "__main__":
    unittest.main()
