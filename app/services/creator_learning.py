"""Transparent, opt-in creator preference learning from explicit clip feedback.

Recommendations are bounded proposals, not model training. Applying them is a
separate explicit operation and requires a minimum number of labeled outcomes.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.services.creator_profiles import CreatorProfileStore


class CreatorLearningService:
    SIGNALS = {"chat_spike", "gameplay_event", "facecam_reaction"}

    def __init__(self, profiles: CreatorProfileStore) -> None:
        self.profiles = profiles

    def recommend_signal_weights(
        self,
        creator_id: str,
        *,
        current_weights: dict[str, float] | None = None,
        min_samples: int = 3,
        step: float = 1.0,
        minimum: float = 0.0,
        maximum: float = 25.0,
    ) -> dict[str, Any]:
        if min_samples < 1 or not 0 < step <= 5 or not 0 <= minimum < maximum <= 25:
            raise ValueError("Invalid learning bounds.")
        profile = self.profiles.get_profile(creator_id)
        if profile is None:
            raise ValueError("Creator profile was not found.")
        weights = dict(current_weights or profile["preferences"].get("signal_weights", {}))
        counts: dict[str, dict[str, int]] = defaultdict(lambda: {"accepted": 0, "rejected": 0})
        for event in self.profiles.list_feedback(creator_id, limit=1000):
            if event["feedback_type"] not in {"accepted", "rejected"}:
                continue
            signal = event["details"].get("signal_category")
            if signal not in self.SIGNALS:
                continue
            counts[signal][event["feedback_type"]] += 1

        proposed = {}
        for signal in sorted(self.SIGNALS):
            accepted = counts[signal]["accepted"]
            rejected = counts[signal]["rejected"]
            total = accepted + rejected
            old = float(weights.get(signal, {
                "chat_spike": 12.0,
                "gameplay_event": 16.0,
                "facecam_reaction": 10.0,
            }[signal]))
            if total < min_samples:
                proposed[signal] = {
                    "current": old, "proposed": old, "samples": total,
                    "status": "insufficient_feedback",
                }
                continue
            # Move one bounded step toward the signal's accepted share.
            direction = 1 if accepted > rejected else -1 if rejected > accepted else 0
            new = max(minimum, min(maximum, old + direction * step))
            proposed[signal] = {
                "current": old, "proposed": round(new, 2), "samples": total,
                "accepted": accepted, "rejected": rejected,
                "status": "recommendation" if direction else "balanced_feedback",
            }
        return {
            "creator_id": creator_id,
            "minimum_samples": min_samples,
            "applied": False,
            "signal_weights": proposed,
        }

    def apply_recommendations(self, creator_id: str, recommendation: dict) -> dict:
        if recommendation.get("creator_id") != creator_id or recommendation.get("applied") is not False:
            raise ValueError("Recommendation does not match this creator or was already applied.")
        profile = self.profiles.get_profile(creator_id)
        if profile is None:
            raise ValueError("Creator profile was not found.")
        weights = dict(profile["preferences"].get("signal_weights", {}))
        for signal, row in recommendation.get("signal_weights", {}).items():
            if signal not in self.SIGNALS:
                raise ValueError("Unknown signal in recommendation.")
            if row.get("status") == "recommendation":
                value = float(row["proposed"])
                if not 0 <= value <= 25:
                    raise ValueError("Proposed signal weight is out of range.")
                weights[signal] = value
        updated = self.profiles.update_preferences(creator_id, {"signal_weights": weights})
        return {"creator_id": creator_id, "applied": True, "preferences": updated["preferences"]}
