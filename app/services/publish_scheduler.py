"""Single-pass approval-first scheduler; caller owns cadence and credentials."""
from __future__ import annotations
from datetime import datetime
from app.publishing.queue import PublishingQueue

class SchedulerResult:
    def __init__(self): self.submitted=[]; self.skipped=[]; self.failed=[]

def run_due_once(queue:PublishingQueue,client,privacy_level:str,*,now:datetime|None=None)->SchedulerResult:
    """Submit only due approved entries. Never auto-approves and never invents success."""
    result=SchedulerResult()
    for item in queue.due_approved(now):
        item_id=int(item["id"])
        try:
            publish_id=client.publish_approved(queue,item_id,privacy_level)
            result.submitted.append({"item_id":item_id,"publish_id":publish_id})
        except Exception as exc:
            result.failed.append({"item_id":item_id,"error":str(exc)})
    return result
