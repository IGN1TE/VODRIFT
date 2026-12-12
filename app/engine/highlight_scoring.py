"""Explainable highlight ranking built on existing candidates and detector evidence.

Scores prioritize review; they are not probabilities and do not assert that a
specific gameplay event occurred. Detector names and evidence remain visible.
"""
from __future__ import annotations
from typing import Any, Iterable

DEFAULT_SIGNAL_WEIGHTS = {
    "chat_spike": 12.0,
    "gameplay_event": 16.0,
    "facecam_reaction": 10.0,
    "visual_activity": 8.0,
    "scene_change": 3.0,
}

def _overlap(candidate: dict, detection: Any) -> bool:
    start, end = float(candidate["start_seconds"]), float(candidate["end_seconds"])
    if isinstance(detection, dict):
        d_start, d_end = float(detection["start_seconds"]), float(detection["end_seconds"])
    else:
        d_start, d_end = float(detection.start_seconds), float(detection.end_seconds)
    return d_start < end and d_end > start

def _signal(detection: Any) -> tuple[str, float, str]:
    if isinstance(detection, dict):
        kind = str(detection.get("kind", ""))
        confidence = float(detection.get("confidence", 0.0))
        evidence = str(detection.get("evidence", ""))
    else:
        kind, confidence, evidence = str(detection.kind), float(detection.confidence), str(detection.evidence)
    return kind, max(0.0, min(1.0, confidence)), evidence

def rank_highlights(candidates: Iterable[dict], detections: Iterable[Any] = (),
                    preferences: dict | None = None) -> list[dict]:
    """Rank candidates with bounded evidence boosts and human-readable reasons.

    Candidate score is the existing audio/transcript heuristic (0-100).
    Creator preferences may override signal weights with values from 0 to 25.
    """
    preferences = preferences or {}
    if not isinstance(preferences, dict):
        raise ValueError("Creator preferences must be an object.")
    weights = dict(DEFAULT_SIGNAL_WEIGHTS)
    custom = preferences.get("signal_weights", {})
    if not isinstance(custom, dict):
        raise ValueError("signal_weights must be an object.")
    for key, value in custom.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 25:
            raise ValueError("Signal weights must be numeric values between 0 and 25.")
        weights[str(key)] = float(value)

    evidence_rows = list(detections)
    ranked = []
    for candidate in candidates:
        try:
            start, end = float(candidate["start_seconds"]), float(candidate["end_seconds"])
            base = float(candidate.get("score", 0.0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Each candidate needs valid start_seconds and end_seconds.") from exc
        if start < 0 or end <= start or not 0 <= base <= 100:
            raise ValueError("Candidate interval or base score is out of range.")

        contributions: dict[str, float] = {}
        explanations = []
        for detection in evidence_rows:
            if not _overlap(candidate, detection):
                continue
            kind, confidence, evidence = _signal(detection)
            category = ("visual_activity" if kind == "visual_activity" else
                        "scene_change" if kind == "scene_change" else
                        "chat_spike" if kind == "chat_spike" else
                        "facecam_reaction" if kind == "facecam_reaction" else
                        "gameplay_event" if kind in {"kill", "clutch", "victory", "objective"} else None)
            if category is None:
                explanations.append(f"{kind or 'Unknown signal'} evidence: {evidence or 'no description'}")
                continue
            contribution = weights.get(category, 0.0) * confidence
            contributions[category] = min(25.0, contributions.get(category, 0.0) + contribution)
            explanations.append(f"{kind}: {evidence or 'detected signal'} (confidence {confidence:.2f})")

        base_contribution = base * 0.75
        evidence_contribution = min(25.0, sum(contributions.values()))
        final_score = round(min(100.0, base_contribution + evidence_contribution), 1)
        ranked.append({
            **candidate,
            "rank_score": final_score,
            "score_breakdown": {
                "base_candidate_score": round(base, 1),
                "base_contribution": round(base_contribution, 1),
                "evidence_contributions": {key: round(value, 1) for key, value in contributions.items()},
                "evidence_total": round(evidence_contribution, 1),
                "final_score": final_score,
            },
            "ranking_reasons": explanations or [
                "Ranked from the existing candidate score; no overlapping detector evidence."
            ],
        })
    ranked.sort(key=lambda row: (-row["rank_score"], float(row["start_seconds"])))
    return ranked
