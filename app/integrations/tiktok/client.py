"""TikTok Content Posting API client. Requires approved video.publish scope and explicit queue approval."""
from __future__ import annotations
import json, math, mimetypes, urllib.error, urllib.request
from pathlib import Path
from typing import Any
import keyring
from app.integrations.tiktok.auth import get_valid_access_token, load_token_bundle, TikTokOAuthError
from app.publishing.queue import PublishingQueue, QueueError
from app.services.media import probe_duration

SERVICE = "VODRIFT-TikTok"
API = "https://open.tiktokapis.com"

class TikTokError(RuntimeError):
    pass

def save_access_token(token: str) -> None:
    if not token.strip():
        raise TikTokError("TikTok access token cannot be empty.")
    keyring.set_password(SERVICE, "access_token", token.strip())

def clear_access_token() -> None:
    try:
        keyring.delete_password(SERVICE, "access_token")
    except keyring.errors.PasswordDeleteError:
        pass

def load_access_token() -> str | None:
    return keyring.get_password(SERVICE, "access_token")

class TikTokClient:
    def __init__(self, access_token: str | None = None, *, account_id: str = ""):
        # Explicit tokens remain supported for tests and controlled integrations.
        # Normal desktop use refreshes expired credentials and persists rotated tokens.
        self.account_id = account_id
        if access_token:
            self.access_token = access_token
        else:
            try:
                self.access_token = get_valid_access_token()
                self.account_id = str(load_token_bundle().get("open_id") or "")
                if not self.account_id:
                    raise TikTokOAuthError("Reconnect TikTok to identify the authorized account.")
            except TikTokOAuthError as exc:
                raise TikTokError(str(exc)) from exc

    def _json_request(self, path: str, payload: dict | None = None) -> dict[str, Any]:
        data = json.dumps(payload or {}).encode("utf-8")
        request = urllib.request.Request(API + path, data=data, headers={
            "Authorization": "Bearer " + self.access_token,
            "Content-Type": "application/json; charset=UTF-8",
        })
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:1200]
            raise TikTokError(f"TikTok API HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            raise TikTokError(f"Could not contact TikTok: {exc}") from exc
        error = result.get("error", {})
        if error and error.get("code") not in (None, "ok"):
            raise TikTokError(f"TikTok API: {error.get('code')}: {error.get('message','')}")
        return result

    def creator_info(self) -> dict[str, Any]:
        result = self._json_request("/v2/post/publish/creator_info/query/")
        return result.get("data", {})

    def publish_approved(self, queue: PublishingQueue, item_id: int,
                         privacy_level: str, *, allow_comments: bool = False,
                         allow_duet: bool = False, allow_stitch: bool = False) -> str:
        """Upload and submit only an explicitly approved queue item."""
        items = {int(item["id"]): item for item in queue.list_items("approved")}
        if item_id not in items:
            raise QueueError("This clip has not been approved for publishing.")
        item = items[item_id]
        if not self.account_id or item.get("tiktok_account_id") != self.account_id or item.get("tiktok_privacy") != privacy_level or not item.get("tiktok_consent_at"):
            raise QueueError("Explicit TikTok authorization for this clip, account and privacy is required.")
        video = Path(item["video_path"])
        if not video.is_file():
            raise TikTokError("The approved video file is missing.")
        # Atomically claim the approved row before any network request. This prevents
        # concurrent scheduler passes (or two app instances) from submitting it twice.
        queue.mark_publishing(item_id)
        try:
            creator = self.creator_info()
            allowed = creator.get("privacy_level_options", [])
            if privacy_level not in allowed:
                raise TikTokError("Choose a privacy level returned by TikTok for this creator.")
            maximum = creator.get("max_video_post_duration_sec")
            if maximum is not None:
                duration = probe_duration(video)
                if duration is None or not math.isfinite(duration) or duration <= 0:
                    raise TikTokError("Unable to verify clip duration. Install FFprobe before publishing.")
                if duration > float(maximum):
                    raise TikTokError("This clip exceeds the maximum duration allowed by TikTok.")
            size = video.stat().st_size
            if size <= 0:
                raise TikTokError("The video file is empty.")
            chunk_size = min(size, 10 * 1024 * 1024)
            chunks = max(1, size // chunk_size)
            payload = {
                "post_info": {
                    "title": item.get("caption", "")[:2200],
                    "privacy_level": privacy_level,
                    "disable_comment": not allow_comments,
                    "disable_duet": not allow_duet,
                    "disable_stitch": not allow_stitch,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": chunks,
                },
            }
            init = self._json_request("/v2/post/publish/video/init/", payload).get("data", {})
            publish_id, upload_url = init.get("publish_id"), init.get("upload_url")
            if not publish_id or not upload_url:
                raise TikTokError("TikTok did not return an upload URL and publish ID.")
            # Persist the remote ID before sending bytes so an interrupted upload can be reconciled.
            queue.set_publish_id(item_id, publish_id)
            self._upload_file(video, upload_url, chunk_size)
            return publish_id
        except Exception as exc:
            # Once the remote operation exists, reconcile its status rather than risk a duplicate submission.
            if not locals().get("publish_id"):
                queue.mark_failed(item_id, str(exc))
            raise

    @staticmethod
    def _upload_file(video: Path, upload_url: str, chunk_size: int) -> None:
        size = video.stat().st_size
        with video.open("rb") as source:
            offset = 0
            while offset < size:
                remaining = size - offset
                # TikTok expects the trailing remainder to be folded into the final chunk.
                block = source.read(remaining if remaining < 2 * chunk_size else chunk_size)
                if not block:
                    break
                end = offset + len(block) - 1
                request = urllib.request.Request(upload_url, data=block, method="PUT", headers={
                    "Content-Type": mimetypes.guess_type(video.name)[0] or "video/mp4",
                    "Content-Length": str(len(block)),
                    "Content-Range": f"bytes {offset}-{end}/{size}",
                })
                try:
                    with urllib.request.urlopen(request, timeout=180) as response:
                        if response.status not in (200, 201, 206):
                            raise TikTokError(f"TikTok upload returned HTTP {response.status}.")
                except urllib.error.HTTPError as exc:
                    detail = exc.read().decode(errors="replace")[:1000]
                    raise TikTokError(f"TikTok video upload HTTP {exc.code}: {detail}") from exc
                offset = end + 1
        if offset != size:
            raise TikTokError(
                f"TikTok upload stopped early: sent {offset} of {size} bytes."
            )

    def publish_status(self, publish_id: str) -> dict[str, Any]:
        result = self._json_request("/v2/post/publish/status/fetch/", {"publish_id": publish_id})
        return result.get("data", {})

    def sync_queue_status(self, queue: PublishingQueue, item_id: int) -> dict[str, Any]:
        item = next((row for row in queue.list_items() if int(row["id"]) == item_id), None)
        if not item or item.get("status") != "publishing" or not item.get("publish_id"):
            raise QueueError("Queue item has no active TikTok publish operation.")
        if not self.account_id or item.get("tiktok_account_id") != self.account_id:
            raise QueueError("Connect the original TikTok account to check this post.")
        status = self.publish_status(item["publish_id"])
        state = str(status.get("status", "")).upper()
        if state == "PUBLISH_COMPLETE":
            queue.mark_published(item_id)
        elif state in {"FAILED", "PUBLISH_ERROR"}:
            queue.mark_failed(item_id, status.get("fail_reason", "TikTok reported a publishing failure."))
        return status
