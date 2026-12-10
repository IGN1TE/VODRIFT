import tempfile, unittest
from pathlib import Path
from app.services.jobs import JobQueue
from app.services.job_worker import JobWorker

class JobWorkerTests(unittest.TestCase):
 def test_registered_handler_completes_and_checkpoints(self):
  with tempfile.TemporaryDirectory() as d:
   queue=JobQueue(Path(d)/"jobs.db")
   seen=[]
   def render(job,ctx):
    ctx.progress(40,"rendering")
    ctx.checkpoint("segment",{"seconds":12})
    seen.append(job["payload"]["source"])
    return "Rendered"
   job_id=queue.enqueue("render",{"source":"vod.mp4"})
   worker=JobWorker(queue,{"render":render})
   self.assertTrue(worker.run_once())
   item=next(x for x in queue.list_jobs() if x["id"]==job_id)
   self.assertEqual(item["status"],"completed")
   self.assertEqual(item["progress"],100)
   self.assertEqual(seen,["vod.mp4"])
 def test_handler_error_is_recorded_and_worker_continues(self):
  with tempfile.TemporaryDirectory() as d:
   queue=JobQueue(Path(d)/"jobs.db")
   job_id=queue.enqueue("broken")
   worker=JobWorker(queue,{"broken":lambda job,ctx: (_ for _ in ()).throw(RuntimeError("boom"))})
   self.assertTrue(worker.run_once())
   item=next(x for x in queue.list_jobs() if x["id"]==job_id)
   self.assertEqual(item["status"],"failed")
   self.assertIn("boom",item["message"])
 def test_unknown_job_kind_is_not_claimed(self):
  with tempfile.TemporaryDirectory() as d:
   queue=JobQueue(Path(d)/"jobs.db"); job_id=queue.enqueue("unknown")
   worker=JobWorker(queue,{"render":lambda job,ctx:None})
   self.assertFalse(worker.run_once())
   self.assertEqual(queue.list_jobs()[0]["status"],"queued")
