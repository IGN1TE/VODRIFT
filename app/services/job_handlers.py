"""Concrete handlers for durable desktop background jobs."""
from __future__ import annotations

from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

from app.pipeline import create_daily_clip_batch
from app.engine.clipping import render_clip
from app.editor.vertical import render_vertical_clip, render_layered_vertical_clip
from app.engine.detectors import Detection
from app.engine.detector_adapters import DetectorRegistry
from app.services.creator_profiles import CreatorProfileStore
from app.services.job_worker import JobCancelled
from app.publishing.queue import PublishingQueue


def daily_clip_pipeline_handler(job: dict, context, database, publishing_queue: PublishingQueue,
                                detector_registry: DetectorRegistry | None = None) -> str:
    """Run the approval-first daily clip pipeline and record every valid-VOD outcome."""
    payload = job.get("payload") or {}
    required = ("vod_id", "source", "output", "posting_day", "timezone")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError("Daily clip job is missing: " + ", ".join(missing))

    try:
        vod_id = int(payload["vod_id"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Daily clip job has an invalid vod_id.") from exc

    try:
        posting_day = date.fromisoformat(str(payload["posting_day"]))
        zone = str(payload["timezone"])
        ZoneInfo(zone)
        first_post = time.fromisoformat(str(payload.get("first_post", "12:00")))
        second_post = time.fromisoformat(str(payload.get("second_post", "18:00")))

        context.check_cancelled()
        creator_preferences = payload.get("creator_preferences") or {}
        creator_id = str(payload.get("creator_id") or "").strip()
        if creator_id and getattr(database, "path", None):
            profile = CreatorProfileStore(database.path).get_profile(creator_id)
            if profile is not None:
                creator_preferences = profile["preferences"]
        detections = [
            Detection.from_dict(item) for item in (payload.get("detections") or [])
        ]
        clips = create_daily_clip_batch(
            Path(payload["source"]),
            Path(payload["output"]),
            publishing_queue,
            posting_day,
            zone,
            first_post=first_post,
            second_post=second_post,
            use_speech=bool(payload.get("use_speech", False)),
            detections=detections,
            creator_preferences=creator_preferences,
            detector_registry=detector_registry,
            use_visual_analysis=bool(payload.get("use_visual_analysis", False)),
            use_scene_detection=bool(payload.get("use_scene_detection", False)),
            on_progress=lambda value, message: context.progress(value, message),
        )
    except JobCancelled as exc:
        # Shutdown interruptions are recoverable; do not misreport them as failures.
        try:
            database.record_processing(vod_id, "daily_clip_pipeline", "cancelled", str(exc))
        except Exception:
            pass
        raise
    except Exception as exc:
        # Keep the per-VOD history truthful for every actual failure after vod_id is known.
        try:
            database.record_processing(vod_id, "daily_clip_pipeline", "failed", str(exc))
        except Exception:
            pass
        raise

    database.record_processing(
        vod_id,
        "daily_clip_pipeline",
        "completed",
        f"Rendered {len(clips)} clip(s); all remain approval-gated.",
    )
    return f"Rendered {len(clips)} clip(s); awaiting approval."

def _remove_incomplete_output(path: Path | None) -> None:
    """Remove an output left by an unsuccessful or interrupted render."""
    if path is None:
        return
    try:
        candidate = Path(path)
        if candidate.is_file():
            candidate.unlink()
    except OSError:
        # Preserve the original render/cancellation error; stale files are surfaced
        # by the output library and can be cleaned up by the user if locked.
        pass


def manual_clip_render_handler(job: dict, context, database) -> str:
    """Render one user-requested clip as a durable, recoverable background job."""
    payload = job.get("payload") or {}
    required = ("source", "destination", "start_seconds", "duration_seconds", "kind", "vod_id")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError("Manual clip job is missing: " + ", ".join(missing))

    kind = str(payload["kind"])
    if kind not in {"clip", "vertical", "layered_vertical"}:
        raise ValueError("Manual clip job kind must be 'clip', 'vertical' or 'layered_vertical'.")
    try:
        vod_id = int(payload["vod_id"])
        start_seconds = float(payload["start_seconds"])
        duration_seconds = float(payload["duration_seconds"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Manual clip job has invalid VOD or timing values.") from exc

    operation = "layered_vertical_clip_render" if kind == "layered_vertical" else ("vertical_clip_render" if kind == "vertical" else "clip_render")
    context.progress(5, "Preparing FFmpeg render…")
    database.record_processing(vod_id, operation, "running", "Queued for background FFmpeg rendering.", finished=False)
    try:
        source = Path(payload["source"])
        destination = Path(payload["destination"])
        if kind == "layered_vertical":
            facecam = Path(payload.get("facecam", ""))
            layout = str(payload.get("layout", "floating"))
            background = str(payload.get("background", "blur"))
            if not facecam.is_file():
                raise ValueError("The selected facecam recording does not exist.")
            if layout not in {"floating", "split"}:
                raise ValueError("Facecam layout must be floating or split.")
            if background not in {"blur", "solid", "zoom"}:
                raise ValueError("Vertical background must be blur, solid or zoom.")
            output = render_layered_vertical_clip(
                source, facecam, destination, start_seconds, duration_seconds,
                facecam_start_seconds=float(payload.get("facecam_start_seconds", start_seconds)),
                layout=layout, background=background,
            )
        elif kind == "vertical":
            output = render_vertical_clip(source, destination, start_seconds, duration_seconds)
        else:
            output = render_clip(source, destination, start_seconds, duration_seconds)
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("The renderer did not produce a usable output file.")
        # If shutdown was requested while FFmpeg was running, discard this output
        # rather than mark a job complete after the app has begun closing.
        context.check_cancelled()
    except JobCancelled:
        _remove_incomplete_output(locals().get("destination"))
        raise
    except Exception as exc:
        _remove_incomplete_output(locals().get("destination"))
        try:
            database.record_processing(vod_id, operation, "failed", str(exc))
        except Exception:
            pass
        raise

    database.record_processing(vod_id, operation, "completed", f"Rendered {output.name}.")
    return f"Rendered {output.name}."

