"""Real-media smoke test: download handoff, analysis, two renders and approval queue."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.pipeline import create_daily_clip_batch
from app.publishing.queue import PublishingQueue
from app.services.database import Database
from app.services.media import probe_duration


@unittest.skipUnless(os.environ.get("VODRIFT_MEDIA_SMOKE") == "1", "real-media CI smoke test")
class MediaSmokeTests(unittest.TestCase):
    def test_local_archive_to_two_playable_vertical_clips(self):
        self.assertTrue(shutil.which("ffmpeg"))
        self.assertTrue(shutil.which("ffprobe"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "archive.mp4"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000",
                "-t", "26", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", str(source)], check=True, timeout=90)
            database = Database(root / "library.sqlite3")
            vod_id = database.add_twitch_vod({"id": "123", "title": "Synthetic smoke archive", "duration": "26s"})
            database.attach_twitch_recording(vod_id, source, probe_duration(source))
            queue = PublishingQueue(root / "queue.sqlite3")
            result = create_daily_clip_batch(
                source, root / "clips", queue, date(2027, 1, 1), "UTC",
                clip_seconds=8, use_visual_analysis=False,
            )
            self.assertEqual(len(result), 2)
            self.assertEqual(len(queue.list_items("pending_approval")), 2)
            self.assertFalse(queue.due_approved())
            for item in result:
                info = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                    "-of", "json", item["path"]], text=True, timeout=30)
                streams = json.loads(info)["streams"]
                video = next(s for s in streams if s["codec_type"] == "video")
                self.assertEqual((video["width"], video["height"]), (1080, 1920))
                self.assertTrue(any(s["codec_type"] == "audio" for s in streams))
                self.assertGreater(probe_duration(Path(item["path"])), 5)
            self.assertEqual(database.get_vod(vod_id)["source"], "local")
