"""Composable, evidence-bearing highlight signals; no unvalidated gameplay claims."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

@dataclass(frozen=True)
class Detection:
    start_seconds: float
    end_seconds: float
    kind: str
    confidence: float
    evidence: str
    source: str

    def __post_init__(self):
        if self.start_seconds < 0 or self.end_seconds <= self.start_seconds:
            raise ValueError("Detection timestamps must form a positive interval.")
        if not 0 <= self.confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")

class Detector:
    """Interface for optional model-backed detectors."""
    name = "detector"
    def detect(self, media_path, context=None) -> list[Detection]:
        raise NotImplementedError

def chat_spike_detections(messages: Iterable[dict], *, window_seconds: float = 10,
                          baseline_multiplier: float = 2.5, minimum_messages: int = 8) -> list[Detection]:
    """Find chat-rate bursts from replay messages with numeric timestamps.

    This is a chat-activity signal, not proof of a kill, clutch, or funny moment.
    """
    if window_seconds <= 0 or baseline_multiplier <= 1 or minimum_messages < 2:
        raise ValueError("Invalid chat spike settings.")
    rows=[]
    for message in messages:
        try:
            stamp=float(message.get("offset_seconds", message.get("timestamp")))
        except (TypeError, ValueError):
            continue
        if stamp >= 0: rows.append((stamp, str(message.get("text", "")).strip()))
    rows.sort()
    if len(rows) < minimum_messages: return []
    duration=max(window_seconds, rows[-1][0]-rows[0][0])
    baseline=len(rows)/max(duration, window_seconds)
    result=[]
    left=0
    for right,(stamp,_) in enumerate(rows):
        while rows[left][0] < stamp-window_seconds: left+=1
        count=right-left+1
        rate=count/window_seconds
        if count >= minimum_messages and rate >= baseline*baseline_multiplier:
            end=stamp
            start=max(0.0, stamp-window_seconds)
            result.append(Detection(start,end,"chat_spike",min(.99,rate/(baseline*4)),
                                    f"{count} messages in {window_seconds:g}s","twitch_chat"))
            # Skip repeated overlapping windows for the same burst.
            while left < len(rows) and rows[left][0] <= end: left+=1
    return result

def merge_detections(groups: Iterable[Iterable[Detection]], *, overlap_seconds: float = 5) -> list[dict]:
    """Merge overlapping evidence while preserving each source and signal."""
    rows=sorted((item for group in groups for item in group),key=lambda x:x.start_seconds)
    merged=[]
    for item in rows:
        if merged and item.start_seconds <= merged[-1]["end_seconds"]+overlap_seconds:
            row=merged[-1]; row["end_seconds"]=max(row["end_seconds"],item.end_seconds)
            row["signals"].append({"kind":item.kind,"confidence":item.confidence,
                                   "evidence":item.evidence,"source":item.source})
        else:
            merged.append({"start_seconds":item.start_seconds,"end_seconds":item.end_seconds,
                           "signals":[{"kind":item.kind,"confidence":item.confidence,
                                       "evidence":item.evidence,"source":item.source}]})
    return merged
