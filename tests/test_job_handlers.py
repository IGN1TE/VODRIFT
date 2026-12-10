import unittest
from unittest.mock import patch

from app.services.job_handlers import daily_clip_pipeline_handler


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


if __name__ == "__main__":
    unittest.main()
