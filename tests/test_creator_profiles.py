from pathlib import Path

import pytest

from app.services.creator_profiles import CreatorProfileStore


def test_profiles_round_trip_and_preference_merge(tmp_path: Path):
    store = CreatorProfileStore(tmp_path / "creator.sqlite3")
    profile = store.save_profile("creator-a", "Streamer A",
                                 {"caption_style": "minimal", "facecam": True})
    assert profile["preferences"]["caption_style"] == "minimal"
    updated = store.update_preferences("creator-a", {"facecam": False, "safe_area": "top"})
    assert updated["preferences"] == {
        "caption_style": "minimal", "facecam": False, "safe_area": "top"
    }
    assert store.get_profile("missing") is None


def test_feedback_is_persisted_and_creator_scoped(tmp_path: Path):
    store = CreatorProfileStore(tmp_path / "creator.sqlite3")
    store.save_profile("a", "A")
    store.save_profile("b", "B")
    feedback_id = store.record_feedback(
        "a", "clip-42", "rejected", reason="No clear payoff",
        details={"detector": "audio_peak", "confidence": 0.71},
    )
    assert feedback_id > 0
    events = store.list_feedback("a")
    assert len(events) == 1
    assert events[0]["clip_id"] == "clip-42"
    assert events[0]["details"]["detector"] == "audio_peak"
    assert store.list_feedback("b") == []


def test_feedback_requires_profile_and_valid_rating(tmp_path: Path):
    store = CreatorProfileStore(tmp_path / "creator.sqlite3")
    with pytest.raises(Exception):
        store.record_feedback("unknown", "clip", "accepted")
    store.save_profile("a", "A")
    with pytest.raises(ValueError):
        store.record_feedback("a", "clip", "rating", rating=8)
    with pytest.raises(ValueError):
        store.save_profile("a", "A", {"bad": float("nan")})


def test_feedback_limit_is_bounded(tmp_path: Path):
    store = CreatorProfileStore(tmp_path / "creator.sqlite3")
    store.save_profile("a", "A")
    with pytest.raises(ValueError):
        store.list_feedback("a", limit=0)
