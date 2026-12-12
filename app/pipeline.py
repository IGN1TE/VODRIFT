"""End-to-end local VOD -> ranked vertical clips -> approval queue orchestration."""
from __future__ import annotations
import re
from datetime import date, time
from pathlib import Path
from typing import Callable
from app.engine.highlights import analyze_audio, transcribe_optional, HighlightError
from app.engine.highlight_scoring import rank_highlights
from app.engine.detector_adapters import DetectorRegistry
from app.engine.visual_activity import FfmpegVisualActivityAdapter
from app.engine.scenedetect_adapter import PySceneDetectAdapter
from app.engine.adaptive_editing import suggest_adaptive_recipe
from app.editor.vertical import render_vertical_clip, EditError
from app.publishing.queue import PublishingQueue, QueueError, schedule_two_daily
from app.services.job_worker import JobCancelled

EXCITEMENT_TERMS = (
    "no way", "oh my god", "lets go", "let's go", "insane", "clutch",
    "holy", "nice", "wow", "crazy", "are you serious",
)

class PipelineError(RuntimeError):
    pass

def create_daily_clip_batch(source: Path, output_directory: Path, queue: PublishingQueue,
                            day: date, timezone: str, *,
                            first_post: time = time(12, 0),
                            second_post: time = time(18, 0),
                            use_speech: bool = False,
                            clip_seconds: float = 30.0,
                            detections: list | None = None,
                            creator_preferences: dict | None = None,
                            detector_registry: DetectorRegistry | None = None,
                            use_visual_analysis: bool = False,
                            use_scene_detection: bool = False,
                            on_progress: Callable[[float, str], None] | None = None) -> list[dict]:
    """Create two best-effort vertical clips and queue them pending human approval.

    Source files are never changed. If fewer than two candidates exist, nothing is
    scheduled. Speech recognition is optional and explicitly opt-in.
    """
    source, output_directory = Path(source), Path(output_directory)
    if not source.is_file():
        raise PipelineError("The source VOD file does not exist.")
    if on_progress:
        on_progress(5, "Analyzing VOD audio")
    try:
        candidates = analyze_audio(source, clip_seconds=clip_seconds, max_results=20)
        if on_progress:
            on_progress(25, "Audio analysis complete")
        segments = transcribe_optional(source, max_seconds=1800) if use_speech else []
        if on_progress and use_speech:
            on_progress(40, "Speech context ready")
    except (HighlightError, OSError, ValueError) as exc:
        raise PipelineError(str(exc)) from exc
    if segments:
        for candidate in candidates:
            text = " ".join(seg.get("text", "") for seg in segments
                            if float(seg["end"]) >= candidate.start_seconds
                            and float(seg["start"]) <= candidate.end_seconds).casefold()
            hits = [term for term in EXCITEMENT_TERMS if term in text]
            candidate.score = round(min(100.0, candidate.score + min(18.0, 6.0 * len(hits))), 1)
            if hits:
                candidate.reason += "; speech cues: " + ", ".join(hits)
        candidates.sort(key=lambda item: item.score, reverse=True)
    if len(candidates) < 2:
        raise PipelineError("Fewer than two usable highlight candidates were found. No posts were scheduled.")
    # Optional model adapters run only when the host explicitly supplies a registry.
    # Missing models and individual adapter failures remain visible, not fatal.
    detector_status = {"unavailable": [], "errors": {}}
    if detector_registry is not None:
        batch = detector_registry.run(str(source), context={"speech_segments": segments})
        detections = list(detections or []) + list(batch.detections)
        detector_status = {"unavailable": list(batch.unavailable), "errors": dict(batch.errors)}
    if use_visual_analysis:
        visual_registry = DetectorRegistry()
        visual_registry.register(FfmpegVisualActivityAdapter())
        if on_progress:
            on_progress(32, "Analyzing low-resolution visual activity")
        batch = visual_registry.run(str(source))
        detections = list(detections or []) + list(batch.detections)
        detector_status["unavailable"].extend(batch.unavailable)
        detector_status["errors"].update(batch.errors)
    if use_scene_detection:
        scene_registry = DetectorRegistry()
        scene_registry.register(PySceneDetectAdapter())
        if on_progress:
            on_progress(35, "Detecting scene transitions")
        batch = scene_registry.run(str(source))
        detections = list(detections or []) + list(batch.detections)
        detector_status["unavailable"].extend(batch.unavailable)
        detector_status["errors"].update(batch.errors)
    # The existing audio/transcript candidate score remains the baseline. Optional
    # detector evidence and active-creator preferences provide transparent boosts.
    candidate_rows = [
        {"start_seconds": item.start_seconds, "end_seconds": item.end_seconds,
         "score": item.score, "reason": item.reason}
        for item in candidates
    ]
    ranked_rows = rank_highlights(candidate_rows, detections or [], creator_preferences or {})
    candidate_by_interval = {
        (item.start_seconds, item.end_seconds): item for item in candidates
    }
    chosen = []
    for row in ranked_rows:
        candidate = candidate_by_interval[(row["start_seconds"], row["end_seconds"])]
        candidate.score = row["rank_score"]
        reasons = row["ranking_reasons"]
        if reasons:
            candidate.reason += "; ranking: " + "; ".join(reasons)
        chosen.append(candidate)
    output_directory.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", source.stem).strip("_") or "vod"
    chosen = chosen[:2]
    videos: list[Path] = []
    created_paths: list[Path] = []
    captions: list[str] = []
    created = []
    for index, candidate in enumerate(chosen, 1):
        if on_progress:
            try:
                on_progress(40 + (index - 1) * 25, f"Rendering clip {index} of {len(chosen)}")
            except JobCancelled:
                for partial in created_paths:
                    partial.unlink(missing_ok=True)
                raise
        base_name = f"{safe}_vertical_{day.isoformat()}_{index}"
        destination = output_directory / f"{base_name}.mp4"
        suffix = 2
        while destination.exists():
            destination = output_directory / f"{base_name}_{suffix}.mp4"
            suffix += 1
        clip_captions = []
        if segments:
            for segment in segments:
                start = max(float(segment["start"]), candidate.start_seconds)
                end = min(float(segment["end"]), candidate.end_seconds)
                if end > start:
                    clip_captions.append({
                        "start": start - candidate.start_seconds,
                        "end": end - candidate.start_seconds,
                        "text": segment.get("text", ""),
                    })
        try:
            render_vertical_clip(source, destination, candidate.start_seconds,
                                 candidate.end_seconds - candidate.start_seconds,
                                 captions=clip_captions)
            if not destination.is_file() or destination.stat().st_size <= 0:
                raise PipelineError(f"Renderer did not produce a usable file for candidate {index}.")
        except JobCancelled:
            for partial in created_paths:
                partial.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        except (EditError, OSError, PipelineError) as exc:
            for partial in created_paths:
                partial.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise PipelineError(f"Could not render candidate {index}: {exc}") from exc
        created_paths.append(destination)
        videos.append(destination)
        captions.append("")
        clip_detections = [item for item in (detections or [])
                           if item.start_seconds < candidate.end_seconds
                           and item.end_seconds > candidate.start_seconds]
        adaptive_recipe = suggest_adaptive_recipe(
            clip_detections, creator_preferences or {},
            overrides=(creator_preferences or {}).get("edit_overrides"),
        )
        created.append({
            "path": str(destination), "start_seconds": candidate.start_seconds,
            "end_seconds": candidate.end_seconds, "score": candidate.score,
            "reason": candidate.reason, "caption_segments": len(clip_captions),
            "detector_status": detector_status,
            "adaptive_recipe": adaptive_recipe,
            "score_breakdown": next((row["score_breakdown"] for row in ranked_rows
                                     if row["start_seconds"] == candidate.start_seconds
                                     and row["end_seconds"] == candidate.end_seconds), {}),
        })
        if on_progress:
            try:
                on_progress(40 + index * 25, f"Rendered clip {index} of {len(chosen)}")
            except JobCancelled:
                for partial in created_paths:
                    partial.unlink(missing_ok=True)
                raise
    try:
        if on_progress:
            on_progress(95, "Adding clips to approval queue")
        ids = schedule_two_daily(queue, videos, day, timezone,
                                 first_post, second_post, captions)
    except JobCancelled:
        for rendered in created_paths:
            rendered.unlink(missing_ok=True)
        raise
    except QueueError as exc:
        for rendered in created_paths:
            rendered.unlink(missing_ok=True)
        raise PipelineError(str(exc)) from exc
    for item, queue_id in zip(created, ids):
        item["queue_id"] = queue_id
        item["approval_required"] = True
    if on_progress:
        on_progress(100, "Clips queued for human approval")
    return created
