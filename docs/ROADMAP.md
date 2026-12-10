# VODRIFT Roadmap

A checkbox means planned work; it is not a claim that the feature is already implemented.

## Phase 1 — Desktop foundation
- [ ] PySide6 Windows desktop shell and navigation
- [ ] Brand assets, app icon, splash screen, visual theme
- [x] Basic hardware detection (CPU, RAM, NVIDIA GPU when available)
- [ ] Settings screen and persistent preferences
- [ ] Lite/Balanced/Performance processing profiles
- [ ] Local video import, validation, and VOD library
- [ ] SQLite metadata and playback

## Phase 2 — Twitch integration
- [ ] Twitch OAuth with secure token storage
- [ ] Channel identity and account management
- [ ] Fetch and import eligible VODs through official Twitch APIs
- [ ] Sync status, retry handling, and user-controlled downloads

## Phase 3 — AI intelligence
- [ ] Audio event scoring
- [ ] Speech transcription with configurable Whisper model sizes
- [ ] Gameplay event detection using optional game-specific signals
- [ ] Candidate highlight ranking and configurable clip boundaries
- [ ] Reviewable confidence scores and user feedback
- [ ] Background job manager with pause, cancel, and retry

## Phase 4 — Editing studio
- [ ] FFmpeg media probing and render pipeline
- [ ] 9:16 vertical layouts and configurable crop modes
- [ ] Captions with editable timing and styling
- [ ] Optional facecam detection and smart framing
- [ ] Zoom/effect presets
- [ ] Timeline-based clip review and manual editing

## Phase 5 — Publishing automation
- [ ] TikTok account connection and API eligibility checks
- [ ] Creator approval workflow and official publishing API integration
- [ ] Two-post daily schedule with timezone-aware settings
- [ ] Publishing queue, retries, and post history
- [ ] YouTube Shorts integration
- [ ] Instagram Reels integration

## Phase 6 — Release and insights
- [ ] Performance and engagement analytics
- [ ] Windows installer and signed release pipeline
- [ ] In-app update checks and safe migrations
- [ ] Crash reporting controls and diagnostic export
- [ ] Hardware compatibility testing and Lite-mode tuning

## Release gates
- No platform publishing without explicit account authorization and API permission.
- No destructive media operation without user confirmation.
- Keep source VODs unchanged; render clips to a separate output directory.
- Test Lite mode on CPU-only and low-memory Windows machines before release.
