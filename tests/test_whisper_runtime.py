import unittest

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


if __name__ == "__main__":
    unittest.main()
