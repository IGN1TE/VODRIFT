import tempfile
import unittest
from pathlib import Path

from app.services.jobs import JobError, JobQueue


class JobQueueTests(unittest.TestCase):
    def test_lifecycle_and_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("transcribe", {"path": "clip.mp4"}, creator_id=7)
            queue.start(job_id)
            queue.update_progress(job_id, 42, "Transcribing")
            self.assertEqual(queue.list_jobs()[0]["progress"], 42)
            queue.complete(job_id)
            self.assertEqual(queue.list_jobs()[0]["status"], "completed")

    def test_pause_resume_and_crash_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("render")
            queue.start(job_id)
            queue.pause(job_id)
            queue.resume(job_id)
            queue.start(job_id)
            self.assertEqual(queue.recover_interrupted(), 1)
            item = queue.list_jobs()[0]
            self.assertEqual(item["status"], "queued")
            self.assertIn("Recovered", item["message"])


    def test_queued_job_can_be_paused_and_resumed_before_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("render")
            queue.pause_queued(job_id)
            self.assertEqual(queue.list_jobs()[0]["status"], "paused")
            self.assertIsNone(queue.claim_next(("render",)))
            queue.resume(job_id)
            self.assertEqual(queue.claim_next(("render",))["id"], job_id)

    def test_invalid_transitions_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("publish")
            with self.assertRaises(JobError):
                queue.complete(job_id)


if __name__ == "__main__":
    unittest.main()
