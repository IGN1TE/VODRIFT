# VODRIFT

**Your stream. In motion.**

VODRIFT is a Windows-first creator studio for turning long gaming streams into short-form videos. It prioritizes local processing, hardware-aware workloads and official platform integrations.

> Status: the desktop app includes Twitch VOD discovery, local media import, audio-based candidate detection, basic trimming, vertical 9:16 rendering, and an approval-first two-post queue. Local clipping and export work without Twitch or TikTok developer accounts. TikTok API publishing is an optional advanced integration and still requires developer-app approval; the normal workflow is to upload exported MP4s manually. The end-to-end pipeline is not yet production-ready. OBS replay-buffer controls require OBS WebSocket to be enabled and configured locally. The recommended reliable full-session workflow remains OBS local recording plus watched-folder import.

## Current features
- PySide6 dashboard with Overview, VOD Library, Twitch, Clip Studio, Live Capture, Hardware, Publishing, Settings and an in-app Feedback page.
- Four selectable appearance themes (Midnight, Snow, Matrix and Neon), plus a System mode that follows the operating-system light/dark preference where the platform exposes it.
- Import local MP4, MKV, MOV, AVI, WebM, M4V and TS recordings with background folder discovery and FFprobe metadata probing.
- SQLite-backed VOD library with search and metadata.
- Twitch PKCE OAuth connection and background archived-VOD discovery through the official Helix API, keeping the UI responsive.
- Add Twitch VOD references to the library and open their Twitch watch page.
- Basic FFmpeg trim workflow and 9:16 vertical H.264/AAC rendering on background threads, keeping the desktop UI responsive.
- Gameplay + facecam vertical layouts using a separate synchronized facecam recording, with floating overlay or split-screen placement and blurred, solid or zoomed backgrounds.
- OBS WebSocket controls for connection/status, starting/stopping recordings and saving OBS replay-buffer clips; passwords are entered per session and are not saved by VODRIFT.
- Experimental Live Capture page using an explicitly configured FFmpeg-readable stream/file input, bounded to 15 minutes / 2 GB, with save-last-30-seconds and MP4 export. This is separate from OBS control and still requires an FFmpeg-readable input.
- Optional SRT caption burn-in for vertical renders.
- Audio-activity highlight candidates with timestamped heuristic scores.
- Optional faster-whisper speech recognition and phrase-cue scoring with runtime-aware CUDA/CPU selection; not installed by default.
- Optional PySceneDetect adaptive scene-transition evidence to complement audio and visual signals; not installed by default.
- Approval-first publishing queue with configurable timezone and two daily schedule slots.
- TikTok desktop Login Kit OAuth with loopback callback + PKCE, OS credential-store token persistence and automatic refresh-token rotation.
- TikTok Content Posting API client with explicit queue approval gate, upload and asynchronous status lookup.
- CPU, memory and NVIDIA GPU detection with Auto/Lite/Balanced/Performance profiles.
- Persistent settings and configurable output folder. Twitch/TikTok access tokens use the OS credential store.

## Windows quick start
Double-click **run_windows.bat**, or follow [Installation](docs/INSTALLATION.md).

A Windows test build can be generated with `scripts/build_windows.ps1`, followed by `scripts/build_installer.ps1` (Inno Setup 6 required). GitHub Actions builds both a portable ZIP and a per-user `VODRIFT-Setup.exe` test installer and uploads them as a 14-day artifact. Tagged GitHub Releases publish both `VODRIFT-Windows.zip` (the verified in-app update payload) and `VODRIFT-Setup.exe` (the first-install installer). The installer targets `%LOCALAPPDATA%\\Programs\\VODRIFT`, creates Start Menu shortcuts, optionally creates a desktop shortcut, and does not remove user settings or media on uninstall. Packaged Windows builds include a **Settings → Check for updates** action that checks the latest stable GitHub Release, verifies the ZIP SHA-256 digest, stages the update, closes VODRIFT, swaps the app folder and relaunches. Updates are not installed from untrusted Actions artifacts. The installer and update flow still require a real Windows install/update/uninstall smoke test.

## Twitch setup
A packaged VODRIFT release is designed to use a shared public Twitch app, so everyday streamers do **not** need their own developer account. They simply connect their Twitch account in the browser. Developers running from source may need to configure an app Client ID. See [Twitch setup](docs/TWITCH_SETUP.md).

Twitch Helix provides VOD metadata and watch URLs, not a general VOD file download endpoint. VODRIFT imports Twitch references; local files are required for clipping.

## Highlight detection
Select a local recording in VOD Library and choose **Find highlights**. VODRIFT analyzes audio energy and peaks. Optional faster-whisper can add transcript context and simple excitement phrase cues. These remain heuristics: they do not yet identify kills, clutches or jokes reliably.

Install optional speech recognition with `pip install -r requirements-optional-ai.txt`. The model downloads on first use when explicitly enabled; VODRIFT selects a supported CUDA or CPU compute mode at runtime. Install optional scene-transition detection with `pip install -r requirements-optional-video.txt`. Neither package is required to launch VODRIFT.

## Vertical editing and publishing queue
Use **Create vertical TikTok clip** from the VOD Library to render a 9:16 crop or combine gameplay with a separate facecam recording using overlay/split-screen layouts, or **Auto-create 2 daily clips** to analyze a local VOD, rank two audio-led candidates, render them and place them into today's approval queue. The editor engine can burn SRT captions when transcript segments are supplied. The Publishing page lets you choose two rendered MP4s, set an IANA timezone and two daily times, then queue them. Every new queue item starts as `pending_approval`; the user must approve each clip before it can enter the optional TikTok publishing client. Use **Export approved clips for TikTok** to copy approved MP4s into a TikTok-ready folder and open that folder for manual upload.

The normal workflow is to export approved MP4 clips and upload them manually in TikTok; no TikTok developer account is needed. An optional direct-post API integration exists for advanced testing, but requires a developer app, approved `video.publish` scope, and authorized account. Those credentials are not something an everyday streamer should have to create. VODRIFT does not embed developer secrets.

See [Publishing setup](docs/PUBLISHING.md).

## Feedback
Use the **Feedback** page in VODRIFT to report a problem or suggest an improvement. The app sends the form directly to the VODRIFT feedback gateway; users do not need a GitHub account or browser. Submissions are archived under `feedback/`. Feedback is public, so never include passwords, tokens, private links or personal information. See [Feedback gateway setup](docs/FEEDBACK_GATEWAY.md) for the one-time maintainer deployment.

## Tests
Run `python -m unittest discover -s tests -v`.

## Documentation
- [VODRIFT 2.0 Upgrade Roadmap](docs/VODRIFT_2.0_ROADMAP.md)
- [Roadmap](docs/ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Installation](docs/INSTALLATION.md)
- [Twitch setup](docs/TWITCH_SETUP.md)
- [Live stream recording with OBS](docs/LIVE_STREAM_CAPTURE.md)
- [Clip Studio](docs/CLIP_STUDIO.md)
- [Highlight detection](docs/HIGHLIGHTS.md)
- [Publishing](docs/PUBLISHING.md)

## Technology
Python 3.11+, PySide6, SQLite, psutil, keyring, tzdata and FFmpeg/FFprobe. AI packages remain optional so Lite mode can support modest PCs.

## Privacy and security
- Platform access tokens are stored through the operating system credential store, never in project settings or Git.
- Never commit OAuth tokens, API secrets, cookies or private VOD files.
- Local analysis and clip rendering do not upload source media.
- The app does not modify or delete source recordings.
- Platform publishing requires explicit creator approval and platform API permission.

## License
A license has not been selected yet. Until one is added, standard copyright applies and reuse is not automatically permitted.
