"""Experimental acquisition of a broadcaster's own publicly available archive."""
from __future__ import annotations

import math
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from app.services.media import is_video_file, probe_duration
from app.services.database import parse_twitch_duration


class VodDownloadError(RuntimeError):
    pass


class VodDownloadCancelled(VodDownloadError):
    pass


class _QuietLogger:
    # Do not emit signed playback URLs or other extractor diagnostics to app logs.
    def debug(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass


def download_owned_archive(client, video_id: str, destination: Path, *,
                           on_progress: Callable[[dict], None] = lambda _: None,
                           cancelled: Callable[[], bool] = lambda: False,
                           downloader_factory=None,
                           max_bytes: int = 20 * 1024**3) -> tuple[Path, float]:
    """Download one verified public archive, never importing incomplete footage."""
    if not isinstance(video_id, str) or not video_id.isascii() or not video_id.isdecimal():
        raise VodDownloadError("Invalid Twitch archive ID.")
    if max_bytes <= 0:
        raise ValueError("Download size limit must be positive.")

    def check_cancelled():
        if cancelled():
            raise VodDownloadCancelled("Download cancelled.")

    check_cancelled()
    archive = client.verify_owned_archive(video_id)
    expected_duration = parse_twitch_duration(archive.get('duration'))
    def valid_duration(duration):
        return bool(duration and math.isfinite(duration) and duration > 0 and
                    (expected_duration is None or abs(duration - expected_duration) <= max(15, expected_duration * 0.01)))
    check_cancelled()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise VodDownloadError("FFmpeg and FFprobe must be installed before downloading.")
    if downloader_factory is None:
        try:
            from yt_dlp import YoutubeDL
        except ImportError as exc:
            raise VodDownloadError("The experimental download engine is unavailable in this build.") from exc
        downloader_factory = YoutubeDL

    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    reserve = 1024**3
    if shutil.disk_usage(destination).free < 2 * reserve:
        raise VodDownloadError("Free at least 2 GB before starting a VOD download.")

    final = destination / ("twitch_" + video_id + ".mp4")
    if final.exists():
        duration = probe_duration(final)
        if final.is_file() and 0 < final.stat().st_size <= max_bytes and valid_duration(duration):
            return final, duration
        raise VodDownloadError("An existing archive file is invalid. Move it aside before retrying.")

    with tempfile.TemporaryDirectory(prefix="vodrift-download-", dir=destination) as temporary:
        root = Path(temporary)

        def progress(event):
            check_cancelled()
            size = int(event.get("downloaded_bytes") or 0)
            total = int(event.get("total_bytes") or event.get("total_bytes_estimate") or 0)
            if size > max_bytes or total > max_bytes:
                raise VodDownloadError("Archive exceeds the 20 GiB download safety limit.")
            if shutil.disk_usage(root).free < reserve:
                raise VodDownloadError("Download stopped to preserve free disk space.")
            on_progress({
                "downloaded_bytes": size, "total_bytes": total,
                "speed": event.get("speed"), "eta": event.get("eta"),
                "status": event.get("status", ""),
            })

        options = {
            "format": "b[height<=720][ext=mp4]/b[height<=720]",
            "outtmpl": str(root / "archive.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True,
            "logger": _QuietLogger(), "cachedir": False,
            "socket_timeout": 20, "retries": 2, "fragment_retries": 2,
            "skip_unavailable_fragments": False, "concurrent_fragment_downloads": 1,
            "max_filesize": max_bytes, "progress_hooks": [progress],
            "postprocessor_hooks": [lambda _: check_cancelled()],
            "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        }
        try:
            with downloader_factory(options) as downloader:
                result = downloader.download(["https://www.twitch.tv/videos/" + video_id])
            check_cancelled()
            if result != 0:
                raise VodDownloadError("The archive download did not complete.")
        except VodDownloadError:
            raise
        except Exception as exc:
            check_cancelled()
            raise VodDownloadError("Twitch download failed. Try the official Video Producer download instead.") from exc
        downloaded = root / "archive.mp4"
        if not is_video_file(downloaded) or downloaded.stat().st_size <= 0:
            raise VodDownloadError("No completed MP4 was produced.")
        if downloaded.stat().st_size > max_bytes:
            raise VodDownloadError("The completed archive exceeds the download safety limit.")
        duration = probe_duration(downloaded)
        if not valid_duration(duration):
            raise VodDownloadError("The archive duration does not match Twitch metadata or could not be verified.")
        check_cancelled()
        if final.exists():
            raise VodDownloadError("An archive file already exists; no files were overwritten.")
        downloaded.rename(final)
        return final, duration
