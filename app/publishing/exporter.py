"""Export approved queue clips for manual upload to social platforms."""
from __future__ import annotations

import filecmp
import re
import shutil
from pathlib import Path

from app.publishing.queue import PublishingQueue, QueueError


def export_approved_clips(queue: PublishingQueue, destination: Path) -> list[Path]:
    """Copy every approved clip to a TikTok-ready folder without changing originals."""
    approved = queue.list_items("approved")
    if not approved:
        raise QueueError("There are no approved clips ready to export.")

    sources: list[tuple[int, Path, str]] = []
    for item in approved:
        source = Path(item["video_path"])
        if not source.is_file():
            raise QueueError(f"Approved clip is missing: {source}")
        caption = re.sub(r"[^a-zA-Z0-9]+", "-", item.get("caption", "").strip()).strip("-").lower()
        sources.append((int(item["id"]), source, caption[:48]))

    target = Path(destination).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    exported: list[Path] = []
    for item_id, source, caption in sources:
        suffix = source.suffix.lower() or ".mp4"
        name = f"VODRIFT_Clip_{item_id:04d}"
        if caption:
            name += f"_{caption}"
        output = target / (name + suffix)
        if output.exists():
            if filecmp.cmp(source, output, shallow=False):
                exported.append(output)
                continue
            version = 2
            while (target / f"{name}_{version}{suffix}").exists():
                version += 1
            output = target / f"{name}_{version}{suffix}"
        shutil.copy2(source, output)
        exported.append(output)
    return exported
