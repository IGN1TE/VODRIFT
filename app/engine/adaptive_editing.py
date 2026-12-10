"""Adaptive, editable short-form recipe suggestions.

Suggestions are declarative and never override creator-supplied recipe fields.
"""
from __future__ import annotations

from typing import Any

from app.engine.detectors import Detection


def suggest_adaptive_recipe(
    detections: list[Detection] | None = None,
    creator_preferences: dict[str, Any] | None = None,
    *,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    preferences = creator_preferences or {}
    if not isinstance(preferences, dict):
        raise ValueError("Creator preferences must be an object.")
    recipe = {
        "version": 1,
        "aspect_ratio": "9:16",
        "layout": preferences.get("preferred_layout", "gameplay_focus"),
        "crop": preferences.get("preferred_crop", "center"),
        "captions": preferences.get("captions_enabled", True),
        "caption_style": preferences.get("caption_style", "clean"),
        "zoom": "subtle",
        "audio_ducking": False,
        "rationale": [],
    }
    rows = detections or []
    if any(item.kind == "facecam_reaction" for item in rows):
        recipe["layout"] = "gameplay_with_facecam"
        recipe["rationale"].append("Facecam reaction evidence overlaps this clip.")
    if any(item.kind in {"kill", "clutch", "victory", "objective"} for item in rows):
        recipe["zoom"] = "emphasis"
        recipe["rationale"].append("Gameplay-event evidence suggests an emphasis point.")
    if not recipe["rationale"]:
        recipe["rationale"].append("Using the creator's saved defaults; no special event evidence.")
    # Explicit creator choices always win over automatic suggestions.
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ValueError("Recipe overrides must be an object.")
        recipe.update(overrides)
        recipe["rationale"].append("Creator overrides were applied.")
    allowed = {
        "layout": {"gameplay_focus", "gameplay_with_facecam", "split", "floating"},
        "crop": {"center", "face", "gameplay"},
        "zoom": {"none", "subtle", "emphasis"},
        "caption_style": {"clean", "bold", "minimal"},
    }
    for key, values in allowed.items():
        if recipe.get(key) not in values:
            raise ValueError(f"Unsupported adaptive recipe {key}: {recipe.get(key)!r}")
    if not isinstance(recipe.get("captions"), bool):
        raise ValueError("captions must be a boolean.")
    return recipe
