"""Cross-platform settings storage (Windows uses LocalAppData)."""
from __future__ import annotations
import json, os
from pathlib import Path
from typing import Any
from app.integrations.twitch.credentials import default_client_id

def _app_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "VODRIFT"

APP_DIR = _app_dir()
CONFIG_PATH = APP_DIR / "settings.json"
DEFAULT_SETTINGS: dict[str, Any] = {
    "profile": "Auto",
    "theme": "System",
    "output_directory": str(Path.home() / "Videos" / "VODRIFT"),
    "auto_process": False,
    "use_visual_analysis": True,
    "use_scene_detection": False,
    "max_parallel_jobs": 1,
    "twitch_client_id": default_client_id(),
    "watch_folders_enabled": False,
    "watched_folders": [],
    "folder_watch_interval_seconds": 60,
    "auto_publish_enabled": False,
    "tiktok_privacy_level": "",
    "feedback_endpoint": "",
}

def load_settings() -> dict[str, Any]:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
        if not isinstance(saved, dict):
            saved = {}
        merged = {**DEFAULT_SETTINGS, **saved}
        if not str(merged.get("twitch_client_id", "")).strip():
            merged["twitch_client_id"] = default_client_id()
        return merged
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SETTINGS.copy()

def save_settings(settings: dict[str, Any]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    temp = CONFIG_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps({**DEFAULT_SETTINGS, **settings}, indent=2), encoding="utf-8")
    temp.replace(CONFIG_PATH)
