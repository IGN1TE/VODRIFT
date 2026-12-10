import tempfile, unittest, wave
from pathlib import Path
from app.engine.highlights import Highlight, HighlightError, _rms_windows, save_highlights

class HighlightTests(unittest.TestCase):
    def test_silent_wave_has_zero_energy(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"silent.wav"
            with wave.open(str(path),"wb") as out:
                out.setnchannels(1); out.setsampwidth(2); out.setframerate(16000)
                out.writeframes(b"\x00\x00"*32000)
            windows=_rms_windows(path)
            self.assertEqual(len(windows),1)
            self.assertEqual(windows[0][1],0.0)

    def test_saves_json_report(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"highlights.json"
            save_highlights([Highlight(2,20,75.0,"audio peak")],path)
            self.assertIn('"score": 75.0',path.read_text(encoding="utf-8"))

    def test_missing_input_raises(self):
        from app.engine.highlights import analyze_audio
        with self.assertRaises(HighlightError):
            analyze_audio(Path("/missing/recording.mp4"))

if __name__=="__main__": unittest.main()
