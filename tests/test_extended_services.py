import tempfile, unittest
from datetime import datetime,timezone
from pathlib import Path
from app.engine.detectors import Detection, chat_spike_detections, merge_detections
from app.services.analytics import AnalyticsStore
from app.services.audit import AuditLog
from app.services.compilations import CompilationClip,build_compilation_manifest
from app.services.plugin_registry import PluginManifest,PluginRegistry
from app.services.resource_guard import processing_limits,require_free_space,ResourceError

class ExtendedServicesTests(unittest.TestCase):
 def test_chat_spike_and_evidence_preservation(self):
  messages=[{"offset_seconds":float(i*6),"text":"chat"} for i in range(10)]
  messages += [{"offset_seconds":58+i*.15,"text":"wow"} for i in range(10)]
  found=chat_spike_detections(messages,window_seconds=3,minimum_messages=5)
  self.assertTrue(found); self.assertEqual(found[0].kind,"chat_spike")
  merged=merge_detections([[found[0]]]); self.assertEqual(merged[0]["signals"][0]["source"],"twitch_chat")
 def test_chat_spike_ignores_bad_timestamps(self):
  self.assertEqual(chat_spike_detections([{"timestamp":"bad"}]),[])
 def test_analytics_keeps_provenance_and_leaderboard(self):
  with tempfile.TemporaryDirectory() as d:
   store=AnalyticsStore(Path(d)/"a.db")
   store.record(1,"tiktok","views",12,"manual_import",datetime.now(timezone.utc))
   self.assertEqual(store.leaderboard()[0]["value"],12)
   self.assertEqual(store.history(1)[0]["source"],"manual_import")
 def test_audit_log_records_events(self):
  with tempfile.TemporaryDirectory() as d:
   log=AuditLog(Path(d)/"audit.db"); log.record("clip_approved",{"id":3})
   self.assertEqual(log.list_events()[0]["event"],"clip_approved")
 def test_compilation_manifest_is_repeatable_in_shape(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); clip=root/"a.mp4"; clip.write_bytes(b"clip")
   out=build_compilation_manifest([CompilationClip(clip,0,4)],root/"manifest.txt",title="Weekly")
   self.assertIn('"duration": 4',out.read_text())
 def test_plugin_permissions_are_explicit(self):
  registry=PluginRegistry(); manifest=PluginManifest("demo","1.0",frozenset({"read_library"}),"demo:run")
  registry.register(manifest); self.assertTrue(registry.authorize("demo","read_library"))
  self.assertFalse(registry.authorize("demo","publish"))
  with self.assertRaises(ValueError):
   registry.register(PluginManifest("bad","1",frozenset({"admin"}),"bad:run"))
 def test_resource_profiles_and_disk_guard(self):
  self.assertEqual(processing_limits("lite",{"logical_cores":8})["parallel_jobs"],1)
  with tempfile.TemporaryDirectory() as d:
   self.assertGreater(require_free_space(Path(d),required_bytes=1,reserve_bytes=0),0)
   with self.assertRaises(ResourceError): require_free_space(Path(d),required_bytes=10**30)
