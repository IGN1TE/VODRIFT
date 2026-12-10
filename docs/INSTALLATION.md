# Installation (Windows)

## Prerequisites
- Windows 10 or 11 (64-bit)
- Python 3.11 or newer
- FFmpeg on PATH for clip rendering (optional for local import and Twitch VOD discovery)

## Quick start
Double-click run_windows.bat. It creates a virtual environment, installs Python dependencies and launches VODRIFT.

## Manual setup
Open PowerShell in the repository folder:
    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    python -m app.main

## FFmpeg
Install FFmpeg and add its bin directory to PATH. Verify with ffmpeg -version and ffprobe -version.

## Twitch
Follow [Twitch setup](TWITCH_SETUP.md) to register a Public Twitch application and configure its local OAuth redirect URL.

## Tests
Run python -m unittest discover -s tests -v.

This build includes Twitch VOD metadata discovery and basic local trimming, not VOD file downloads or AI highlight detection.
