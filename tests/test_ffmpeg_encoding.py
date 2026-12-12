import subprocess
import unittest
from unittest.mock import Mock

from app.engine.ffmpeg_encoding import run_h264_with_fallback


class FfmpegEncodingTests(unittest.TestCase):
    def test_uses_nvenc_when_available(self):
        calls = []
        def runner(command, **kwargs):
            calls.append(command)
            return Mock(returncode=0, stderr="")
        result = run_h264_with_fallback(
            "ffmpeg", lambda encoder: ["ffmpeg", "-c:v", encoder],
            timeout=30, runner=runner,
            encoder_listing=" V..... h264_nvenc NVIDIA NVENC H.264 encoder",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls, [["ffmpeg", "-c:v", "h264_nvenc"]])

    def test_falls_back_to_cpu_when_nvenc_runtime_fails(self):
        calls = []
        def runner(command, **kwargs):
            calls.append(command)
            return Mock(returncode=1, stderr="No capable devices found") if len(calls) == 1 else Mock(returncode=0, stderr="")
        result = run_h264_with_fallback(
            "ffmpeg", lambda encoder: ["ffmpeg", "-c:v", encoder],
            timeout=30, runner=runner,
            encoder_listing="h264_nvenc",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual([call[-1] for call in calls], ["h264_nvenc", "libx264"])

    def test_skips_nvenc_when_ffmpeg_does_not_list_it(self):
        calls = []
        def runner(command, **kwargs):
            calls.append(command)
            return Mock(returncode=0, stderr="")
        run_h264_with_fallback(
            "ffmpeg", lambda encoder: ["ffmpeg", "-c:v", encoder],
            timeout=30, runner=runner, encoder_listing="libx264",
        )
        self.assertEqual([call[-1] for call in calls], ["libx264"])

    def test_reports_both_failures_if_cpu_fallback_fails(self):
        def runner(command, **kwargs):
            return Mock(returncode=1, stderr=f"{command[-1]} failed")
        with self.assertRaisesRegex(RuntimeError, "h264_nvenc.*libx264"):
            run_h264_with_fallback(
                "ffmpeg", lambda encoder: ["ffmpeg", "-c:v", encoder],
                timeout=30, runner=runner, encoder_listing="h264_nvenc",
            )


if __name__ == "__main__":
    unittest.main()
