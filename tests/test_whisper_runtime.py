import sys
import types
import unittest
from unittest.mock import patch

from app.engine.highlights import _select_whisper_runtime


class FakeCTranslate2:
    def __init__(self, supported):
        self.supported = supported
        self.calls = []

    def get_supported_compute_types(self, device):
        self.calls.append(device)
        value = self.supported.get(device)
        if isinstance(value, Exception):
            raise value
        return value


class WhisperRuntimeSelectionTests(unittest.TestCase):
    def test_prefers_cuda_float16_when_supported(self):
        runtime = FakeCTranslate2({
            "cuda": {"float16", "int8_float16"},
            "cpu": {"int8"},
        })
        self.assertEqual(_select_whisper_runtime(runtime), ("cuda", "float16"))
        self.assertEqual(runtime.calls, ["cuda"])

    def test_uses_cuda_int8_float16_when_float16_is_unavailable(self):
        runtime = FakeCTranslate2({
            "cuda": {"int8_float16", "float32"},
            "cpu": {"int8"},
        })
        self.assertEqual(_select_whisper_runtime(runtime), ("cuda", "int8_float16"))

    def test_falls_back_to_cpu_when_cuda_probe_fails(self):
        runtime = FakeCTranslate2({
            "cuda": RuntimeError("CUDA runtime unavailable"),
            "cpu": {"int8", "float32"},
        })
        self.assertEqual(_select_whisper_runtime(runtime), ("cpu", "int8"))
        self.assertEqual(runtime.calls, ["cuda", "cpu"])

    def test_falls_back_to_cpu_when_cuda_has_no_preferred_precision(self):
        runtime = FakeCTranslate2({
            "cuda": {"float32"},
            "cpu": {"int8", "float32"},
        })
        self.assertEqual(_select_whisper_runtime(runtime), ("cpu", "int8"))

    def test_uses_cpu_float32_when_int8_is_unavailable(self):
        runtime = FakeCTranslate2({
            "cuda": RuntimeError("No CUDA device"),
            "cpu": {"float32"},
        })
        self.assertEqual(_select_whisper_runtime(runtime), ("cpu", "float32"))

    def test_transcription_constructs_model_with_selected_runtime(self):
        from app.engine.highlights import transcribe_optional
        captured = {}

        class FakeSegment:
            start, end, text = 0.0, 1.0, "hello"

        class FakeModel:
            def __init__(self, model_size, *, device, compute_type):
                captured.update(model_size=model_size, device=device, compute_type=compute_type)

            def transcribe(self, audio_path, *, vad_filter):
                return iter([FakeSegment()]), object()

        fake_whisper = types.ModuleType("faster_whisper")
        fake_whisper.WhisperModel = FakeModel
        fake_ct2 = FakeCTranslate2({"cuda": {"float16"}, "cpu": {"int8"}})
        with patch.dict(sys.modules, {"faster_whisper": fake_whisper}), \\
             patch("app.engine.highlights.shutil.which", return_value="ffmpeg"), \\
             patch("app.engine.highlights._extract_audio"), \\
             patch("app.engine.highlights._select_whisper_runtime", return_value=("cuda", "float16")):
            result = transcribe_optional(__file__, model_size="base")

        self.assertEqual(captured, {"model_size": "base", "device": "cuda", "compute_type": "float16"})
        self.assertEqual(result, [{"start": 0.0, "end": 1.0, "text": "hello"}])


if __name__ == "__main__":
    unittest.main()
