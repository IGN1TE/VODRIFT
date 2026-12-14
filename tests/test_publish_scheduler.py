"""Approval-first scheduling and duplicate-submission regression tests."""
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from app.integrations.tiktok.client import TikTokClient, TikTokError
from app.publishing.queue import PublishingQueue, QueueError
from app.services.publish_scheduler import run_due_once
from app.publishing.runner import submit_due_approved


class PublishSchedulerTests(unittest.TestCase):
    def test_scheduler_submits_only_due_approved_items(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            now = datetime.now(timezone.utc)
            due_id = queue.enqueue(video, timezone="UTC", scheduled_at=now - timedelta(minutes=1))
            pending_id = queue.enqueue(video, timezone="UTC", scheduled_at=now - timedelta(minutes=1))
            future_id = queue.enqueue(video, timezone="UTC", scheduled_at=now + timedelta(hours=1))
            queue.approve(due_id)
            queue.approve(future_id)

            client = Mock()
            client.publish_approved.return_value = "publish-123"
            result = run_due_once(queue, client, "SELF_ONLY", now=now)

            self.assertEqual(result.submitted, [{"item_id": due_id, "publish_id": "publish-123"}])
            self.assertEqual(result.failed, [])
            client.publish_approved.assert_called_once_with(queue, due_id, "SELF_ONLY")
            states = {row["id"]: row["status"] for row in queue.list_items()}
            self.assertEqual(states[due_id], "approved")
            self.assertEqual(states[future_id], "approved")
            self.assertEqual(states[pending_id], "pending_approval")

    def test_concurrent_publish_attempts_claim_approved_item_only_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(video, timezone="UTC",
                                    scheduled_at=datetime.now(timezone.utc) - timedelta(minutes=1))
            queue.authorize_tiktok(item_id, "creator-1", "SELF_ONLY")
            client = TikTokClient(access_token="test-token", account_id="creator-1")
            barrier = threading.Barrier(2)
            original_list = queue.list_items

            def synchronized_list(status=None):
                rows = original_list(status)
                if status == "approved":
                    barrier.wait(timeout=3)
                return rows

            def creator_info():
                self.assertEqual(
                    next(row for row in original_list() if row["id"] == item_id)["status"],
                    "publishing",
                )
                raise TikTokError("simulated creator-info failure")

            errors = []

            def attempt():
                try:
                    client.publish_approved(queue, item_id, "SELF_ONLY")
                except Exception as exc:
                    errors.append(exc)

            with patch.object(queue, "list_items", side_effect=synchronized_list), \
                 patch.object(client, "creator_info", side_effect=creator_info) as info:
                threads = [threading.Thread(target=attempt) for _ in range(2)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=5)
                self.assertTrue(all(not thread.is_alive() for thread in threads))
                self.assertEqual(info.call_count, 1)

            self.assertEqual(len(errors), 2)
            self.assertTrue(any(isinstance(exc, QueueError) for exc in errors))
            self.assertTrue(any(isinstance(exc, TikTokError) for exc in errors))
            final = next(row for row in queue.list_items() if row["id"] == item_id)
            self.assertEqual(final["status"], "failed")
            self.assertIn("simulated", final["last_error"])


    def test_scheduler_requires_account_specific_upload_consent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            now = datetime.now(timezone.utc)
            ids = [queue.enqueue(video, scheduled_at=now - timedelta(minutes=1)) for _ in range(3)]
            queue.approve(ids[0])
            queue.authorize_tiktok(ids[1], "other-account", "SELF_ONLY")
            queue.authorize_tiktok(ids[2], "creator-1", "SELF_ONLY")
            client = Mock(account_id="creator-1")
            client.publish_approved.return_value = "remote"
            result = submit_due_approved(queue, client, "PUBLIC_TO_EVERYONE", now)
            client.publish_approved.assert_called_once_with(queue, ids[2], "SELF_ONLY")
            self.assertEqual(len(result), 1)

    def test_upload_combines_trailing_bytes_into_last_chunk(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.write_bytes(b"0123456789abcdefg")
            response = Mock()
            response.status = 206
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            with patch("app.integrations.tiktok.client.urllib.request.urlopen", return_value=response) as upload:
                TikTokClient._upload_file(video, "https://upload.example/video", 6)
            requests = [call.args[0] for call in upload.call_args_list]
            self.assertEqual([len(request.data) for request in requests], [6, 11])
            self.assertEqual(requests[-1].get_header("Content-range"), "bytes 6-16/17")

    def test_upload_failure_retains_remote_publish_id(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / "clip.mp4"
            video.write_bytes(b"video")
            queue = PublishingQueue(root / "queue.sqlite3")
            item_id = queue.enqueue(video)
            queue.authorize_tiktok(item_id, "creator-1", "SELF_ONLY")
            client = TikTokClient(access_token="test-token", account_id="creator-1")
            client.creator_info = Mock(return_value={"privacy_level_options": ["SELF_ONLY"]})
            client._json_request = Mock(return_value={"data": {"publish_id": "remote-id", "upload_url": "https://upload.example/video"}})
            client._upload_file = Mock(side_effect=TikTokError("temporary upload error"))
            with self.assertRaises(TikTokError):
                client.publish_approved(queue, item_id, "SELF_ONLY")
            row = queue.list_items()[0]
            self.assertEqual(row["publish_id"], "remote-id")
            self.assertEqual(row["status"], "publishing")
            payload = client._json_request.call_args.args[1]["source_info"]
            self.assertEqual(payload["chunk_size"], 5)
            self.assertEqual(payload["total_chunk_count"], 1)

    def test_upload_rejects_file_truncated_during_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.write_bytes(b"short")
            response = Mock()
            response.status = 200
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            with patch("app.integrations.tiktok.client.Path.stat", return_value=Mock(st_size=10)), \
                 patch("app.integrations.tiktok.client.urllib.request.urlopen", return_value=response):
                with self.assertRaisesRegex(TikTokError, "sent 5 of 10 bytes"):
                    TikTokClient._upload_file(video, "https://upload.example/video", 10)

if __name__ == "__main__":
    unittest.main()
