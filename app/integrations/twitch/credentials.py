"""Resolve the shared public Twitch OAuth client ID at build/runtime.

The Twitch Client ID is a public identifier, not a client secret. Release builds
receive it from the VODRIFT_TWITCH_CLIENT_ID GitHub Actions secret.
"""
from __future__ import annotations

import os


def default_client_id() -> str:
    value = os.environ.get("VODRIFT_TWITCH_CLIENT_ID", "").strip()
    if value:
        return value
    try:
        from app.integrations.twitch._build_config import CLIENT_ID
        return str(CLIENT_ID).strip()
    except ImportError:
        return ""
