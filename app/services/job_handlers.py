"""Concrete handlers for durable desktop background jobs."""
from __future__ import annotations

from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

from app.pipeline import PipelineError, create_daily_clip_batch
from app.publishing.queue import PublishingQueue


def daily_clip_pipeline_handler(job: dict, context, database, publishing_queue: PublishingQueue) -> str:
    """Run the existing approval-first daily clip pipeline from a durable job payload."""
    payload = job.get("payload") or {}
    required = ("vod_id", "source", "output", "posting_day", "timezone")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError("Daily clip job is missing: " + ", ".join(missing))

    vod_id = int(payload["vod_id"])
    try:
        posting_day = date.fromisoformat(str(payload["posting_day"]))
        zone = str(payload["timezone"])
        ZoneInfo(zone)
        first_post = time.fromisoformat(str(payload.get("first_post", "12:00")))
        second_post = time.fromisoformat(str(payload.get("second_post", "18:00")))
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(f"Invalid daily clip job schedule: {exc}") from exc

    context.check_cancelled()
    try:
        clips = create_daily_clip_batch(
            Path(payload["source"]),
            Path(payload["output"]),
            publishing_queue,
            posting_day,
            zone,
            first_post=first_post,
            second_post=second_post,
            use_speech=bool(payload.get("use_speech", False)),
        )
    except (PipelineError, OSError, ValueError) as exc:
        database.record_processing(vod_id, "daily_clip_pipeline", "failed", str(exc))
        raise

    database.record_processing(
        vod_id,
        "daily_clip_pipeline",
        "completed",
        f"Rendered {len(clips)} clip(s); all remain approval-gated.",
    )
    return f"Rendered {len(clips)} clip(s); awaiting approval."
