import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path

from app.services.job_handlers import daily_clip_pipeline_handler, manual_clip_render_handler
from app.services.job_worker import JobCancelled


class FakeContext:
    def __init__(self):
        self.checked = False
        self.progress_events = []

    def check_cancelled(self):
        self.checked = True

    def progress(self, value, message=""):
        self.progress_events.append((value, message))


class FakeDatabase:
    def __init__(self):
        self.events = []

    def record_processing(self, *args, **kwargs):
        self.events.append((args, kwargs))


class JobHandlerTests(unittest.TestCase):
    def test_daily_pipeline_handler_uses_payload_and_records_completion(self):
        database = FakeDatabase()
        context = FakeContext()
        publishing_queue = object()
        job = {
            "payload": {
                "vod_id": 7,
                "source": "/clips/source.mp4",
                "output": "/clips/output",
                "posting_day": "2026-12-10",
                "timezone": "America/St_Johns",
                "first_post": "11:00",
                "second_post": "17:00",
                "use_speech": True,
                "use_scene_detection": True,
                "creator_preferences": {"signal_weights": {"chat_spike": 20}},
                "detections": [{
                    "schema_version": 1, "start_seconds": 12, "end_seconds": 18,
                    "kind": "chat_spike", "confidence": 0.8,
                    "evidence": "chat burst", "source": "twitch_chat",
                }],
            }
        }
        clips = [{"queue_id": 11}, {"queue_id": 12}]
        with patch("app.services.job_handlers.create_daily_clip_batch", return_value=clips) as run:
            message = daily_clip_pipeline_handler(job, context, database, publishing_queue)

        self.assertTrue(context.checked)
        self.assertIn("2 clip(s)", message)
        self.assertEqual(run.call_args.args[0].as_posix(), "/clips/source.mp4")
        self.assertEqual(run.call_args.args[2], publishing_queue)
        self.assertEqual(run.call_args.args[4], "America/St_Johns")
        self.assertTrue(run.call_args.kwargs["use_speech"])
        self.assertTrue(run.call_args.kwargs["use_scene_detection"])
        self.assertEqual(run.call_args.kwargs["creator_preferences"]["signal_weights"]["chat_spike"], 20)
        self.assertEqual(run.call_args.kwargs["detections"][0].kind, "chat_spike")
        run.call_args.kwargs["on_progress"](50, "Rendering")
        self.assertEqual(context.progress_events, [(50, "Rendering")])
        self.assertEqual(database.events[-1][0][1:3], ("daily_clip_pipeline", "completed"))

    def test_daily_pipeline_handler_rejects_incomplete_payload(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            daily_clip_pipeline_handler({"payload": {}}, FakeContext(), FakeDatabase(), object())


    def test_daily_pipeline_handler_records_invalid_schedule_failure(self):
        database = FakeDatabase()
        job = {"payload": {
            "vod_id": 10,
            "source": "/clips/source.mp4",
            "output": "/clips/output",
            "posting_day": "not-a-date",
            "timezone": "UTC",
        }}
        with self.assertRaisesRegex(ValueError, "Invalid isoformat"):
            daily_clip_pipeline_handler(job, FakeContext(), database, object())
        self.assertEqual(database.events[-1][0][1:3], ("daily_clip_pipeline", "failed"))

    def test_daily_pipeline_shutdown_interruption_is_not_marked_failed(self):
        database = FakeDatabase()

        class StoppingContext(FakeContext):
            def check_cancelled(self):
                raise JobCancelled("shutdown requested")

        job = {"payload": {
            "vod_id": 24,
            "source": "/source.mp4",
            "output": "/output",
            "posting_day": "2026-12-10",
            "timezone": "UTC",
        }}
        with self.assertRaises(JobCancelled):
            daily_clip_pipeline_handler(job, StoppingContext(), database, object())
        self.assertEqual(database.events[-1][0][1:3], ("daily_clip_pipeline", "cancelled"))

    def test_daily_pipeline_handler_records_failure(self):
        database = FakeDatabase()
        job = {"payload": {
            "vod_id": 9,
            "source": "/missing.mp4",
            "output": "/output",
            "posting_day": "2026-12-10",
            "timezone": "UTC",
        }}
        with patch("app.services.job_handlers.create_daily_clip_batch", side_effect=ValueError("bad source")):
            with self.assertRaisesRegex(ValueError, "bad source"):
                daily_clip_pipeline_handler(job, FakeContext(), database, object())
        self.assertEqual(database.events[-1][0][1:3], ("daily_clip_pipeline", "failed"))


    def test_manual_clip_render_handler_records_success(self):
        database = FakeDatabase()
        context = FakeContext()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "clip.mp4"
            output.write_bytes(b"rendered")
            job = {"payload": {
                "vod_id": 21, "source": "/source.mp4", "destination": str(output),
                "start_seconds": 12, "duration_seconds": 30, "kind": "clip",
            }}
            with patch("app.services.job_handlers.render_clip", return_value=output) as render:
                message = manual_clip_render_handler(job, context, database)
            self.assertIn("clip.mp4", message)
            self.assertEqual(render.call_args.args[0], Path("/source.mp4"))
            self.assertEqual(context.progress_events[0][0], 5)
            self.assertEqual(context.progress_events, [(5, "Preparing FFmpeg render…")])
            self.assertEqual(database.events[0][0][1:3], ("clip_render", "running"))
            self.assertEqual(database.events[-1][0][1:3], ("clip_render", "completed"))

    def test_manual_clip_render_removes_partial_output_on_failure(self):
        database = FakeDatabase()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "partial.mp4"
            output.write_bytes(b"partial")
            job = {"payload": {
                "vod_id": 25, "source": "/source.mp4", "destination": str(output),
                "start_seconds": 0, "duration_seconds": 10, "kind": "clip",
            }}
            with patch("app.services.job_handlers.render_clip", side_effect=RuntimeError("encoder failed")):
                with self.assertRaisesRegex(RuntimeError, "encoder failed"):
                    manual_clip_render_handler(job, FakeContext(), database)
            self.assertFalse(output.exists())

    def test_manual_clip_render_discards_output_if_shutdown_arrives_during_ffmpeg(self):
        database = FakeDatabase()
        context = FakeContext()

        def render_then_stop(source, destination, start, duration):
            Path(destination).write_bytes(b"rendered")
            context.cancelled = True
            return Path(destination)

        def check_cancelled():
            if getattr(context, "cancelled", False):
                raise JobCancelled("shutdown requested")

        context.check_cancelled = check_cancelled
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "interrupted.mp4"
            job = {"payload": {
                "vod_id": 26, "source": "/source.mp4", "destination": str(output),
                "start_seconds": 0, "duration_seconds": 10, "kind": "clip",
            }}
            with patch("app.services.job_handlers.render_clip", side_effect=render_then_stop):
                with self.assertRaises(JobCancelled):
                    manual_clip_render_handler(job, context, database)
            self.assertFalse(output.exists())
            self.assertEqual(database.events[-1][0][2], "running")

    def test_manual_clip_render_handler_records_failure(self):
        database = FakeDatabase()
        job = {"payload": {
            "vod_id": 22, "source": "/missing.mp4", "destination": "/out.mp4",
            "start_seconds": 0, "duration_seconds": 10, "kind": "vertical",
        }}
        with patch("app.services.job_handlers.render_vertical_clip", side_effect=RuntimeError("FFmpeg failed")):
            with self.assertRaisesRegex(RuntimeError, "FFmpeg failed"):
                manual_clip_render_handler(job, FakeContext(), database)
        self.assertEqual(database.events[-1][0][1:3], ("vertical_clip_render", "failed"))

    def test_manual_layered_vertical_render_uses_facecam_options(self):
        database = FakeDatabase()
        context = FakeContext()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "facecam.mp4"
            output.write_bytes(b"rendered")
            facecam = Path(temp) / "facecam-source.mp4"
            facecam.write_bytes(b"source")
            job = {"payload": {
                "vod_id": 31, "source": "/gameplay.mp4", "destination": str(output),
                "start_seconds": 15, "duration_seconds": 25, "kind": "layered_vertical",
                "facecam": str(facecam), "facecam_start_seconds": 18,
            "layout": "split", "background": "solid",
            }}
            with patch("app.services.job_handlers.render_layered_vertical_clip", return_value=output) as render:
                message = manual_clip_render_handler(job, context, database)
            self.assertIn("facecam.mp4", message)
            self.assertEqual(render.call_args.args[:4], (Path("/gameplay.mp4"), facecam, output, 15.0))
            self.assertEqual(render.call_args.kwargs, {
                "facecam_start_seconds": 18.0, "layout": "split", "background": "solid"
            })
            self.assertEqual(database.events[-1][0][1:3], ("layered_vertical_clip_render", "completed"))

    def test_manual_layered_vertical_render_rejects_missing_facecam(self):
        job = {"payload": {
            "vod_id": 32, "source": "/gameplay.mp4", "destination": "/out.mp4",
            "start_seconds": 0, "duration_seconds": 10, "kind": "layered_vertical",
            "facecam": "/missing/facecam.mp4", "layout": "floating", "background": "blur",
        }}
        with self.assertRaisesRegex(ValueError, "facecam"):
            manual_clip_render_handler(job, FakeContext(), FakeDatabase())

    def test_manual_clip_render_handler_rejects_unknown_kind(self):
        job = {"payload": {
            "vod_id": 22, "source": "/source.mp4", "destination": "/out.mp4",
            "start_seconds": 0, "duration_seconds": 10, "kind": "unknown",
        }}
        with self.assertRaisesRegex(ValueError, "kind"):
            manual_clip_render_handler(job, FakeContext(), FakeDatabase())



    def test_manual_clip_render_shutdown_interruption_is_not_marked_failed(self):
        database = FakeDatabase()

        class StoppingContext(FakeContext):
            def progress(self, value, message=""):
                raise JobCancelled("shutdown requested")

        job = {"payload": {
            "vod_id": 23, "source": "/source.mp4", "destination": "/out.mp4",
            "start_seconds": 0, "duration_seconds": 10, "kind": "clip",
        }}
        with patch("app.services.job_handlers.render_clip") as render:
            with self.assertRaises(JobCancelled):
                manual_clip_render_handler(job, StoppingContext(), database)
        render.assert_not_called()
        self.assertEqual(database.events, [])



if __name__ == "__main__":
    unittest.main()
