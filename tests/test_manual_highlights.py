import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.engine.highlights import Highlight
from app.main import HighlightWorker, MainWindow


class ManualHighlightTests(unittest.TestCase):
    def run_worker(self, **kwargs):
        results, errors = [], []
        worker = HighlightWorker(Path("stream.mp4"), **kwargs)
        worker.finished_analysis.connect(results.extend)
        worker.failed_analysis.connect(errors.append)
        worker.run()
        return results, errors

    def test_default_keeps_audio_report_shape(self):
        with patch("app.main.analyze_audio", return_value=[Highlight(0, 30, 65, "peak")]), \
                patch("app.main.analyze_with_speech") as speech:
            rows, errors = self.run_worker()
        self.assertFalse(errors)
        speech.assert_not_called()
        self.assertEqual(rows, [dict(start_seconds=0, end_seconds=30, score=65, reason="peak")])

    def test_saved_preference_reaches_worker(self):
        with tempfile.TemporaryDirectory() as folder, patch("app.main.HighlightWorker") as worker:
            path = Path(folder) / "stream.mp4"
            path.touch()
            window = Mock(settings={"use_speech_ai": True}, highlight_worker=None)
            window._selected_vod.return_value = dict(id=1, source="local", file_path=str(path))
            MainWindow.analyze_selected_vod(window)
            worker.assert_called_once_with(path, use_speech=True)
            worker.return_value.start.assert_called_once()

    def test_speech_ranking_dialog_and_report(self):
        candidates = [Highlight(1900, 1930, 70, "peak"), Highlight(0, 30, 66, "peak")]
        segments = [dict(start=1, end=2, text="Nice broadcast show!")]
        with patch("app.engine.highlights.analyze_audio", return_value=candidates), \
                patch("app.engine.highlights.transcribe_optional", return_value=segments) as transcribe:
            rows, errors = self.run_worker(use_speech=True)
        self.assertFalse(errors)
        self.assertEqual(transcribe.call_args.kwargs["max_seconds"], 1800)
        self.assertEqual(rows[0]["signals"], ["nice"])
        self.assertEqual(rows[0]["score"], 72)
        self.assertEqual(rows[1]["reason"], "peak")
        with tempfile.TemporaryDirectory() as folder, patch("app.main.QMessageBox") as dialog:
            window = Mock(settings={"output_directory": folder})
            MainWindow._highlights_ready(window, Path("stream.mp4"), rows, 1)
            self.assertIn("speech excitement cues: nice", dialog.information.call_args.args[2])
            report = Path(folder) / "stream_highlights.json"
            self.assertEqual(json.loads(report.read_text(encoding="utf8")), rows)

    def test_model_failure_suggests_audio_retry(self):
        with patch("app.main.analyze_with_speech", side_effect=RuntimeError("Model unavailable")):
            rows, errors = self.run_worker(use_speech=True)
        self.assertFalse(rows)
        self.assertIn("Model unavailable", errors[0])
        self.assertIn("disable Whisper", errors[0])

    def test_report_error_does_not_record_success(self):
        window = Mock(settings={})
        with patch("app.main.save_highlights", side_effect=OSError("Disk full")):
            MainWindow._highlights_ready(window, Path("stream.mp4"), [], 1)
        window.db.record_processing.assert_not_called()
        window._highlights_failed.assert_called_once_with("Could not save analysis: Disk full", 1)
