# VODRIFT Roadmap

A checked item indicates implemented groundwork; it does not imply a production-ready release.

## Phase 1 — Desktop foundation
- [x] PySide6 Windows desktop shell and navigation
- [x] Brand assets, app icon and visual theme (splash screen outstanding)
- [x] Basic hardware detection (CPU, RAM, NVIDIA GPU when available)
- [x] Settings screen and persistent preferences
- [x] Lite/Balanced/Performance profile selection and detection
- [x] Local video import and VOD library
- [x] SQLite metadata storage

## Phase 2 — Twitch integration
- [x] Twitch OAuth with secure token storage
- [x] Fetch and import archived VOD metadata through official Twitch APIs
- [ ] Automatic eligible VOD file acquisition (Twitch Helix does not provide a general download endpoint)
- [ ] Sync status, retry handling, and user-controlled local file acquisition

## Phase 3 — AI intelligence
- [x] Audio event scoring baseline
- [x] Optional speech transcription helper
- [x] Speech phrase cues can enrich candidate ranking in the local pipeline
- [ ] Gameplay event detection using optional game-specific signals
- [x] Candidate highlight ranking and fixed-length candidate boundaries
- [ ] Creator feedback loop and tunable scoring
- [ ] Background job manager with pause, cancel, and retry
- [ ] UI-integrated speech-aware analysis toggle

## Phase 4 — Editing studio
- [x] FFmpeg clip render pipeline
- [x] 9:16 vertical center-crop rendering
- [x] SRT caption burn-in support
- [ ] Automatic transcription-to-caption workflow in the desktop UI
- [ ] Facecam detection and smart framing
- [ ] Zoom/effect presets
- [ ] Timeline-based clip review and manual editing

## Phase 5 — Publishing automation
- [ ] In-app TikTok account authorization and token lifecycle
- [x] TikTok Content Posting API direct-post client with explicit approval guard
- [x] Creator privacy options are checked before direct-post initialization
- [x] Approval-first publishing queue
- [x] Two-post daily timezone-aware scheduling and desktop queue review
- [ ] Background scheduler that publishes due approved clips and reconciles status
- [ ] Retry policy, durable error recovery and post history UI
- [ ] YouTube Shorts integration
- [ ] Instagram Reels integration

## Phase 6 — Release and insights
- [ ] Performance and engagement analytics
- [ ] Windows installer and signed release pipeline
- [ ] In-app update checks and safe migrations
- [ ] Crash reporting controls and diagnostic export
- [ ] Hardware compatibility testing and Lite-mode tuning

## Release gates
- No platform publishing without explicit account authorization, API permission and creator approval.
- No destructive media operation without user confirmation.
- Keep source VODs unchanged; render clips to a separate output directory.
- Test Lite mode on CPU-only and low-memory Windows machines before release.
- A feature is not marked validated until its automated tests pass on the target operating systems.
