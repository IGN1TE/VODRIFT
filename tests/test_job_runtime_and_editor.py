import tempfile, unittest
from pathlib import Path
from app.services.jobs import JobQueue, JobError
from app.editor.vertical import EditError, layered_filter_graph

class JobRuntimeTests(unittest.TestCase):
 def test_atomic_claim_checkpoint_and_retry(self):
  with tempfile.TemporaryDirectory() as d:
   q=JobQueue(Path(d)/"jobs.db"); first=q.enqueue("render",{"source":"a"})
   claimed=q.claim_next(("render",)); self.assertEqual(claimed["id"],first)
   self.assertEqual(claimed["attempts"],1)
   q.checkpoint(first,"rendered_segment",{"seconds":30})
   q.fail(first,"temporary failure"); q.retry(first)
   self.assertEqual(q.list_jobs()[0]["status"],"queued")
   self.assertEqual(q.claim_next()["id"],first)
 def test_checkpoint_requires_running_job(self):
  with tempfile.TemporaryDirectory() as d:
   q=JobQueue(Path(d)/"jobs.db"); job=q.enqueue("render")
   with self.assertRaises(JobError): q.checkpoint(job,"start")

class LayeredEditorTests(unittest.TestCase):
 def test_floating_layout_contains_background_and_facecam_overlay(self):
  graph=layered_filter_graph(layout="floating",background="blur")
  self.assertIn("boxblur",graph); self.assertIn("[1:v]",graph); self.assertIn("overlay=",graph)
 def test_split_layout_and_validation(self):
  graph=layered_filter_graph(layout="split",background="solid")
  self.assertIn("color=c=black",graph); self.assertIn("[face]",graph)
  with self.assertRaises(EditError): layered_filter_graph(layout="circle")
  with self.assertRaises(EditError): layered_filter_graph(width=1079)

if __name__=="__main__": unittest.main()
