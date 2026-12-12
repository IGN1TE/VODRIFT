# VODRIFT Full Implementation Plan

This plan covers all ten user-approved stages. Work continues on `phase-2-twitch-clipping` and PR #2 remains open and unmerged.

## Product architecture

- **Desktop shell:** PySide6 UI; presentation calls service APIs and never owns long-running work.
- **Persistence:** SQLite migrations for VOD metadata, processing history, durable jobs, creator profiles, publishing records, analytics and audit events.
- **Job engine:** persistent state machine with cancellation/pause checkpoints, retry metadata, progress, recovery and creator ownership.
- **Media services:** FFmpeg/FFprobe adapters; originals are immutable and all generated media goes to configured output folders.
- **AI engine:** optional, lazily loaded detectors behind common interfaces; CPU-only operation is always supported.
- **Integrations:** official Twitch and TikTok APIs; credentials in OS credential storage; no embedded client secrets.
- **Publishing:** approval is mandatory; a supervised scheduler may submit only approved and due queue items.
- **Extensibility:** creator-scoped profiles and a permission-limited plugin interface.

## Stage sequence and acceptance gates

1. **Acquisition and library:** Twitch archive discovery, authorized media acquisition adapter, watched-folder import, metadata, processing history, drag/drop and output paths. Gate: repeat scans are idempotent; unsupported acquisition is reported honestly; source files are unchanged.
2. **AI intelligence:** audio, Whisper, Twitch chat, event detectors, facecam reaction signals, personalized feedback and game profiles. Gate: deterministic fixtures, timestamp alignment, confidence/reason output and documented false-positive limitations.
3. **Editing and content:** vertical render, captions, title/category metadata, clip rules and quality threshold. Gate: FFprobe verifies dimensions, duration, audio and subtitle timing.
4. **TikTok publishing:** OAuth, refresh, permissions, approval gate, two daily slots, scheduler and duplicate safeguards. Gate: mocked API tests plus authorized developer-account test; no unaudited public-post claims.
5. **Analytics:** published clip reconciliation, views, engagement and top performers. Gate: metrics retain source, timestamp and freshness; unavailable metrics are not fabricated.
6. **Desktop experience:** dashboard, drag/drop, progress, pause/resume, durable queue, tray, startup, notifications and themes. Gate: UI remains responsive and jobs survive app restart.
7. **Performance:** hardware profiles, GPU/CPU modes, Lite mode, resource controls, model manager, disk and thermal safeguards. Gate: safe CPU fallback and resource-limit tests.
8. **Reliability/release:** secure credentials, backups, recovery, privacy, audit, diagnostics, automated tests, updates and signing. Gate: restore drill, interrupted-job recovery, update integrity and signed release verification.
9. **Creator expansion:** creator profiles, multi-streamer workspace and plugin system. Gate: cross-profile data isolation and plugin permission tests.
10. **Advanced production:** weekly compilations and long-form generation. Gate: media validation, audio continuity, export metadata and reproducible assembly tests.

## External prerequisites and constraints

- Twitch Helix provides archived VOD metadata, not a general VOD-file download endpoint. Stage 1 must not pretend otherwise. Implement a pluggable acquisition interface and use supported/authorized file sources; any additional provider must be reviewed before adoption.
- Twitch chat access and replay availability depend on the stream and authorized API capabilities. Missing chat must degrade gracefully.
- Kill, clutch, victory and facecam-reaction detection require game-specific or vision models and labeled validation footage. They are not guaranteed by generic audio analysis.
- TikTok direct posting requires developer-app configuration, user authorization, approved scopes and platform review. No real account test is claimed until performed.
- GPU support varies by hardware, driver, FFmpeg build and model backend. CPU-only remains a supported fallback.

## Delivery discipline

Implement in small commits on the existing feature branch. Each increment includes focused unit tests and updates to docs. Run the complete test matrix and Windows packaging after meaningful integration changes. Keep PR #2 open and unmerged. Do not claim live service behavior without a real authorized integration test.
