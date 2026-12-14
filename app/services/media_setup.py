"""Discover Windows media tools and install them through Windows Package Manager."""
from __future__ import annotations
import os
import shutil
import subprocess
from pathlib import Path


def media_tools_ready() -> bool:
    """Discover existing executables, including a newly installed WinGet package."""
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return True
    if os.name != "nt":
        return False
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    program = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    roots = [local / "Microsoft" / "WinGet", program / "WinGet"]
    candidates = []
    for root in roots:
        candidates.append(root / "Links")
        for package in (root / "Packages").glob("Gyan.FFmpeg_*"):
            candidates.extend(p.parent for p in package.rglob("ffmpeg.exe"))
    for folder in candidates:
        if (folder / "ffmpeg.exe").is_file() and (folder / "ffprobe.exe").is_file():
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
            return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    return False


def install_media_tools() -> None:
    """Install the published WinGet package; the caller must obtain user consent."""
    if media_tools_ready():
        return
    if os.name != "nt":
        raise RuntimeError("Install FFmpeg and FFprobe using your operating system package manager.")
    winget = shutil.which("winget")
    if not winget:
        raise RuntimeError("Windows Package Manager is unavailable. Install or update Microsoft App Installer first.")
    try:
        result = subprocess.run(
            [winget, "install", "--id", "Gyan.FFmpeg", "--exact", "--source", "winget",
             "--scope", "user", "--accept-package-agreements", "--accept-source-agreements",
             "--disable-interactivity"],
            timeout=900, check=False, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("FFmpeg installation timed out. Check your network and retry.") from exc
    if not media_tools_ready():
        raise RuntimeError(f"FFmpeg was not detected after WinGet installation (exit {result.returncode}). Restart VODRIFT or install FFmpeg using Windows Package Manager.")
