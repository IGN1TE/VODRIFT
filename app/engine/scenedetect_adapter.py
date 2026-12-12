"""Optional PySceneDetect adapter for timestamped scene-transition evidence.

A scene cut is a structural editing cue, not proof of an exciting gameplay moment.
The adapter emits a small interval around each detected cut so the shared ranker
can correlate it with audio, speech, chat, and other independent signals.
"""
from __future__ import annotations

import importlib.util

from app.engine.detectors import Detection
from app.engine.detector_adapters import DetectorCapability


class PySceneDetectAdapter:
    name = "pyscenedetect_adaptive"
    version = "1.0"
    capability = DetectorCapability(
        ("scene_change",),
        ("video",),
        requires_gpu=False,
        description="Adaptive scene-cut timestamps; scene cuts alone are not highlights.",
    )

    def __init__(
        self,
        *,
        adaptive_threshold: float = 3.0,
        min_scene_len: int = 15,
        window_width: int = 2,
        padding_seconds: float = 2.0,
    ) -> None:
        if adaptive_threshold <= 0 or min_scene_len < 1 or window_width < 1:
            raise ValueError("Invalid PySceneDetect detector configuration.")
        if not 0 < padding_seconds <= 10:
            raise ValueError("padding_seconds must be greater than 0 and at most 10.")
        self.adaptive_threshold = adaptive_threshold
        self.min_scene_len = min_scene_len
        self.window_width = window_width
        self.padding_seconds = padding_seconds

    def is_available(self) -> bool:
        return importlib.util.find_spec("scenedetect") is not None

    def detect(self, media_path: str, context=None) -> list[Detection]:
        try:
            from scenedetect import AdaptiveDetector, SceneManager, open_video
        except ImportError as exc:
            raise RuntimeError(
                "Optional scene detection is not installed. Install requirements-optional-video.txt."
            ) from exc

        video = open_video(str(media_path))
        manager = SceneManager()
        manager.add_detector(AdaptiveDetector(
            adaptive_threshold=self.adaptive_threshold,
            min_scene_len=self.min_scene_len,
            window_width=self.window_width,
        ))
        manager.detect_scenes(video)
        scenes = manager.get_scene_list()

        detections = []
        for scene_index, (start_time, _end_time) in enumerate(scenes[1:], start=1):
            cut_seconds = float(start_time.get_seconds())
            start = max(0.0, cut_seconds - self.padding_seconds)
            end = cut_seconds + self.padding_seconds
            if end <= start:
                continue
            detections.append(Detection(
                start_seconds=start,
                end_seconds=end,
                kind="scene_change",
                confidence=0.55,
                evidence=f"Adaptive scene transition at {cut_seconds:.2f}s",
                source=self.name,
                detector_version=self.version,
                metadata={
                    "cut_seconds": round(cut_seconds, 3),
                    "scene_index": scene_index,
                    "adaptive_threshold": self.adaptive_threshold,
                    "min_scene_len_frames": self.min_scene_len,
                    "padding_seconds": self.padding_seconds,
                },
            ))
        return detections
