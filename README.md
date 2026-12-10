# VODRIFT

**Your stream. In motion.**

VODRIFT is a Windows-first creator studio for turning long gaming streams into short-form videos. It prioritizes local processing, hardware-aware workloads and official platform integrations.

> Status: desktop foundation, Twitch VOD discovery and basic local clipping are in active development. AI highlight detection, vertical editing and social publishing are future milestones.

## Current features
- PySide6 dashboard with Overview, VOD Library, Twitch, Clip Studio, Hardware and Settings pages.
- Import local MP4, MKV, MOV, AVI, WebM, M4V and TS recordings.
- SQLite-backed library with search and metadata.
- Twitch PKCE OAuth connection and archived VOD discovery through the official Helix API.
- Add Twitch VOD references to the library and open their Twitch watch page.
- Basic FFmpeg trim workflow for local recordings (H.264/AAC MP4).
- CPU, memory and NVIDIA GPU detection with Auto/Lite/Balanced/Performance profiles.
- Persistent settings and configurable clip output folder.
- Tokens stored through the operating system credential store using keyring.

## Windows quick start
Double-click **run_windows.bat**, or follow [Installation](docs/INSTALLATION.md).

## Twitch setup
Register a Twitch Developer app as a **Public** client and set its redirect URL to `http://localhost:17563`. Paste its Client ID into VODRIFT's Twitch page. See [Twitch setup](docs/TWITCH_SETUP.md).

Twitch Helix provides VOD metadata and watch URLs, not a general VOD file download endpoint. VODRIFT imports Twitch references; local files are required for clipping.

## Tests
Run `python -m unittest discover -s tests -v`.

## Documentation
- [Roadmap](docs/ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Installation](docs/INSTALLATION.md)
- [Twitch setup](docs/TWITCH_SETUP.md)
- [Clip Studio](docs/CLIP_STUDIO.md)

## Technology
Python 3.11+, PySide6, SQLite, psutil, keyring and FFmpeg/FFprobe. AI packages will remain optional so Lite mode can support modest PCs.

## Privacy and security
- Twitch tokens are not stored in project settings or committed to Git.
- Never commit OAuth tokens, API secrets, cookies or private VOD files.
- Local clip rendering does not upload source media.
- The app does not modify or delete source recordings.
- Future social publishing integrations must use official platform APIs and respect approval requirements.

## License
A license has not been selected yet. Until one is added, standard copyright applies and reuse is not automatically permitted.
