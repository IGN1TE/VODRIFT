# Architecture

## Principles
- Local-first: media and metadata stay on the user's machine by default.
- Hardware-aware: detect capabilities and choose conservative defaults.
- Modular: UI, media processing, AI, integrations, and publishing are separate packages.
- Review before publish: generated clips enter a review queue before automated posting.
- Resilient jobs: long-running work supports progress, cancellation, retries, and useful logs.

## Planned layers
1. UI (app/ui): PySide6 views. UI calls services rather than embedding media or API logic.
2. Services (app/services): configuration, SQLite persistence, job orchestration, notifications, logging.
3. Integrations (app/integrations): isolated Twitch, TikTok, YouTube, and Instagram adapters.
4. Engine (app/engine): VOD ingest, audio analysis, transcription, gameplay signals, highlight ranking.
5. Editor (app/editor): FFmpeg probing, crop/layout decisions, captions, effects, rendering.
6. Publishing (app/publishing): schedule calculation, queue state, platform handoff, publishing history.

## Data flow
VOD source → import/probe → analysis jobs → ranked candidate moments → clip render → creator review → scheduled publish → history/analytics.

The original VOD is never modified. Each stage records status and errors so interrupted work can resume safely.

## Storage
SQLite stores metadata only: source path, title, duration, timestamps, processing state, candidate ranges, clip output paths, and publishing records. Large media files remain in user-selected folders.

## Hardware profiles
- Lite: CPU-first, smallest supported models, one job at a time, conservative render settings.
- Balanced: moderate model sizes and limited concurrency.
- Performance: optional GPU acceleration and higher concurrency where memory allows.

The app must detect capability, not assume a GPU is compatible simply because one is present. Missing optional AI packages must not prevent the desktop shell from starting.

## Security
OAuth secrets and refresh tokens must not be stored in source files or plaintext settings. Use Windows Credential Manager or an equivalent secure store. Logs must redact tokens and private URLs. Platform integrations must use official APIs and respect platform rules.
