# VODRIFT

**Your stream. In motion.**

VODRIFT is a Windows-first creator studio for turning long gaming streams into polished short-form videos. The project is designed around local-first processing, hardware-aware AI workloads, and official platform integrations.

> Status: early development — Phase 1 (desktop foundation) is the first milestone. Features described in the roadmap are planned, not yet implemented.

## Product goals

- Import local recordings and, later, Twitch VODs.
- Find compelling moments using audio, speech, and gameplay signals.
- Create vertical clips with captions and creator-aware framing.
- Let creators review and edit clips before publishing.
- Schedule approved content for TikTok, YouTube Shorts, and Instagram Reels.
- Prefer free/open-source local processing where practical, with Lite mode for modest PCs.

## Phase 1 scope

1. Windows desktop shell and VODRIFT visual identity.
2. Hardware detection and Lite/Balanced/Performance profiles.
3. Settings persistence.
4. Local video import and a searchable VOD library.
5. SQLite-backed local metadata.

AI highlight detection, platform OAuth, publishing, and installer packaging are later milestones. Do not treat them as available until implemented and tested.

## Technology direction

- Python 3.11+
- PySide6 for the desktop UI
- FFmpeg for media probing and video processing
- SQLite for local metadata
- PyTorch / Whisper as optional later AI dependencies

The app should remain usable without a CUDA-capable GPU. Heavy AI dependencies should be optional and loaded only by the features that need them.

## Getting started

1. Install Python 3.11 or newer.
2. Install FFmpeg and ensure `ffmpeg` and `ffprobe` are on PATH.
3. Create a virtual environment: `python -m venv .venv`
4. Activate it and install dependencies: `python -m pip install -r requirements.txt`
5. Run: `python -m app.main`

See [Installation](docs/INSTALLATION.md) for Windows instructions and troubleshooting.

## Project documentation

- [Roadmap](docs/ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Installation](docs/INSTALLATION.md)
- [Contributing](docs/CONTRIBUTING.md)

## Privacy and security principles

- Never commit OAuth tokens, API secrets, cookies, or personal VOD files.
- Store credentials using the operating system's secure credential store when integrations are implemented.
- Use official platform APIs and respect each platform's developer review, consent, and publishing requirements.
- Keep local media processing local by default; clearly disclose any future cloud processing.

## License

A license has not been selected yet. Until one is added, standard copyright applies and reuse is not automatically permitted.
