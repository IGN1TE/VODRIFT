# Installation (Windows)

## Prerequisites
- Windows 10 or 11 (64-bit)
- Python 3.11 or newer
- FFmpeg and FFprobe installed and available on PATH (needed as media features are added)

## Development setup

Open PowerShell in the repository folder:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    python -m app.main

If PowerShell blocks virtual-environment activation, use Command Prompt:

    .venv\Scripts\activate.bat
    python -m pip install -r requirements.txt
    python -m app.main

## FFmpeg
Install a trusted Windows FFmpeg build and add its bin directory to PATH. Verify with:

    ffmpeg -version
    ffprobe -version

## Notes
This repository is an early development scaffold. Twitch sign-in, AI highlight detection, editing, and social publishing are not implemented yet. Do not add account tokens, VOD files, or other private data to Git.
