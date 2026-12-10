"""Small configuration helpers for Phase 1."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

APP_DIR = Path.home() / "AppData" / "Local" / "VODRIFT"
CONFIG_PATH = APP_DIR / "settings.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "profile": "Auto",
    "output_directory": str(Path.home() / "Videos" / "VODRIFT"),
    "auto_process": False,
    "max_parallel_jobs": 1,
}


def load_settings() -> dict[str, Any]:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        return DEFAULT_SETTINGS.copy()
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return {**DEFAULT_SETTINGS, **saved}
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SETTINGS.copy()


def save_settings(settings: dict[str, Any]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(settings, indent=2), encoding="utf-8")
