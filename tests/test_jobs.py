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

    def test_checkpoint_does_not_overwrite_job_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("render")
            queue.start(job_id)
            queue.update_progress(job_id, 37, "Rendering scene 2")
            queue.checkpoint(job_id, "scene_complete", {"scene": 2, "frame": 900})
            item = queue.list_jobs()[0]
            self.assertEqual(item["message"], "Rendering scene 2")
            self.assertEqual(item["checkpoint"], {
                "name": "scene_complete", "data": {"scene": 2, "frame": 900}
            })
            claimed = queue.claim_next()
            self.assertIsNone(claimed)

    def test_checkpoint_rejects_non_json_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("render")
            queue.start(job_id)
            with self.assertRaises(JobError):
                queue.checkpoint(job_id, "bad", {"not_json": object()})

    def test_checkpoint_column_migrates_existing_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.sqlite3"
            import sqlite3
            db = sqlite3.connect(path)
            try:
                db.execute("""CREATE TABLE jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    creator_id INTEGER,
                    kind TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress REAL NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""")
                db.execute("INSERT INTO jobs(kind) VALUES('legacy')")
                db.commit()
            finally:
                db.close()
            queue = JobQueue(path)
            self.assertEqual(queue.list_jobs()[0]["checkpoint"], None)

    def test_competing_workers_only_claim_a_job_once(self):
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite3"
            queues = [JobQueue(path), JobQueue(path)]
            job_id = queues[0].enqueue("render")
            barrier = threading.Barrier(2)
            results = []
            errors = []

            def claim(queue):
                try:
                    barrier.wait()
                    results.append(queue.claim_next(("render",)))
                except Exception as exc:
                    errors.append(exc)

            workers = [threading.Thread(target=claim, args=(queue,)) for queue in queues]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=5)

            self.assertFalse(errors)
            claimed = [item for item in results if item is not None]
            self.assertEqual(len(claimed), 1)
            self.assertEqual(claimed[0]["id"], job_id)

    def test_invalid_transitions_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = JobQueue(Path(tmp) / "jobs.sqlite3")
            job_id = queue.enqueue("publish")
            with self.assertRaises(JobError):
                queue.complete(job_id)


if __name__ == "__main__":
    unittest.main()
