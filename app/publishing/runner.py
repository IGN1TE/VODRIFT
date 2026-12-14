"""One-shot scheduler runner for approved, due TikTok queue entries."""
from __future__ import annotations
from datetime import datetime
from app.integrations.tiktok.client import TikTokClient
from app.publishing.queue import PublishingQueue

def submit_due_approved(queue: PublishingQueue, client: TikTokClient,
                        privacy_level: str, now: datetime | None = None) -> list[dict]:
    """Submit due approved posts. Call periodically from a supervised background worker."""
    results = []
    for item in queue.due_approved(now):
        if not item.get("tiktok_consent_at") or item.get("tiktok_account_id") != client.account_id or not item.get("tiktok_privacy"):
            continue
        try:
            publish_id = client.publish_approved(queue, int(item["id"]), item["tiktok_privacy"])
            results.append({"queue_id": item["id"], "status": "publishing", "publish_id": publish_id})
        except Exception as exc:
            results.append({"queue_id": item["id"], "status": "failed", "error": str(exc)})
    return results

def reconcile_publishing(queue: PublishingQueue, client: TikTokClient) -> list[dict]:
    """Poll TikTok for queue entries that have an outstanding publish ID."""
    results = []
    for item in queue.list_items("publishing"):
        if not item.get("publish_id") or item.get("tiktok_account_id") != client.account_id:
            continue
        try:
            status = client.sync_queue_status(queue, int(item["id"]))
            results.append({"queue_id": item["id"], "status": status.get("status", "processing")})
        except Exception as exc:
            results.append({"queue_id": item["id"], "status": "status_check_failed", "error": str(exc)})
    return results
