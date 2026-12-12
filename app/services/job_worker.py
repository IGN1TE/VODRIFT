"""Supervised background worker for durable local jobs.

Handlers receive the claimed job and a context with progress/checkpoint/cancel helpers.
The worker never invents handlers: unsupported job kinds are failed with a clear message.
"""
from __future__ import annotations
import threading
import time
from dataclasses import dataclass
from typing import Callable, Any
from app.services.jobs import JobQueue, JobError

class JobCancelled(Exception):
    pass

@dataclass
class JobContext:
    queue: JobQueue
    job_id: int
    stop_event: threading.Event
    def progress(self, value: float, message: str = "") -> None:
        self.check_cancelled()
        self.queue.update_progress(self.job_id, value, message)
    def checkpoint(self, name: str, data: dict | None = None) -> None:
        self.check_cancelled()
        self.queue.checkpoint(self.job_id, name, data)
    def check_cancelled(self) -> None:
        if self.stop_event.is_set():
            raise JobCancelled("Worker is shutting down; job will be recovered on next launch.")

class JobWorker:
    """One-job-at-a-time worker with explicit handler registry and graceful shutdown."""
    def __init__(self, queue: JobQueue, handlers: dict[str, Callable[[dict, JobContext], Any]],
                 *, poll_seconds: float = 1.0,
                 on_event: Callable[[str, dict], None] | None = None):
        if poll_seconds < .1: raise ValueError("poll_seconds must be at least 0.1")
        self.queue=queue; self.handlers=dict(handlers); self.poll_seconds=poll_seconds
        self.on_event=on_event; self._stop=threading.Event(); self._thread=None
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
    def start(self) -> None:
        if self.running: return
        self._stop.clear()
        self.queue.recover_interrupted()
        self._thread=threading.Thread(target=self._run,name="VODRIFT-JobWorker",daemon=True)
        self._thread.start()
    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive(): self._thread.join(max(0.0,timeout))
        if self._thread and not self._thread.is_alive(): self._thread=None
    def run_once(self) -> bool:
        job=self.queue.claim_next(tuple(self.handlers))
        if job is None: return False
        job_id=int(job["id"]); kind=job["kind"]
        context=JobContext(self.queue,job_id,self._stop)
        if self.on_event: self.on_event("started",job)
        try:
            result=self.handlers[kind](job,context)
            # A handler that returns has completed its unit of work. Do not turn a
            # successful result into a retry merely because shutdown was requested
            # during the finalization window.
            self.queue.complete(job_id, str(result or "Completed"))
            if self.on_event: self.on_event("completed",job)
        except JobCancelled:
            # Leave running state intact; recover_interrupted safely requeues it at restart.
            if self.on_event: self.on_event("interrupted",job)
        except Exception as exc:
            try: self.queue.fail(job_id,str(exc))
            except JobError: pass
            if self.on_event: self.on_event("failed",{"job":job,"error":str(exc)})
        return True
    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                worked=self.run_once()
            except Exception as exc:
                if self.on_event: self.on_event("worker_error",{"error":str(exc)})
                worked=False
            if not worked: self._stop.wait(self.poll_seconds)
