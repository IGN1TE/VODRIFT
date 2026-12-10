# VODRIFT

**Your stream. In motion.**

VODRIFT is a Windows-first creator studio for turning long gaming streams into polished short-form videos. It is designed around local-first processing, hardware-aware workloads, and official platform integrations.

> Status: Phase 1 desktop foundation is implemented in the repository. Twitch importing, AI highlight detection, clip editing, and social publishing remain planned future phases.

## Phase 1 features
- Dark-purple PySide6 desktop dashboard and sidebar navigation.
- Local VOD importing for MP4, MKV, MOV, AVI, WebM, M4V, and TS files.
- SQLite-backed library with search, duration and file-size metadata.
- Open a recording with the operating system's default video player.
- Remove a library entry without deleting or moving the original video.
- CPU, memory, and NVIDIA GPU detection.
- Auto, Lite, Balanced, and Performance profile selection.
- Persistent settings and configurable clip output folder.
- Optional FFprobe duration detection; importing still works when FFmpeg is absent.

## Run on Windows
1. Install Python 3.11 or newer.
2. Optional: install FFmpeg and ensure ffmpeg and ffprobe are on PATH.
3. Create a virtual environment: python -m venv .venv
4. Activate it and install dependencies: python -m pip install -r requirements.txt
5. Launch: python -m app.main

## Tests
Run: python -m unittest discover -s tests -v

## Roadmap
- Phase 1: desktop foundation, local library, settings and hardware profiles.
- Phase 2: Twitch OAuth and VOD retrieval.
- Phase 3: audio/speech/gameplay analysis and AI highlight ranking.
- Phase 4: vertical editing, captions, facecam-aware layouts and clip review.
- Phase 5: official TikTok, YouTube Shorts and Instagram publishing integrations.
- Phase 6: analytics, installer, updates and compatibility testing.

## Technology
Python 3.11+, PySide6, SQLite, psutil, and FFmpeg/FFprobe (optional for Phase 1). AI dependencies will be optional and lazy-loaded so modest PCs can use Lite mode.

## Privacy and safety
- Local media is not uploaded by the Phase 1 application.
- VODRIFT stores media paths and metadata; it does not alter or delete source recordings.
- Never commit OAuth tokens, API secrets, cookies, or private VOD files.
- Future integrations should use official platform APIs and secure OS credential storage.

## License
A license has not been selected yet. Until one is added, standard copyright applies and reuse is not automatically permitted.
