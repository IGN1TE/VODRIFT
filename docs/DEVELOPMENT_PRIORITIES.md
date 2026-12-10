# VODRIFT Development Priorities

This document records the current user-approved scope and the order of implementation. Work remains on `phase-2-twitch-clipping`; PR #2 must stay open and unmerged.

## Product goal

Deliver a reliable end-to-end creator workflow before investing in additional cosmetic polish:

**Twitch VOD / recording → library → analysis → highlight selection → vertical editing → approval → scheduled TikTok publishing → analytics.**

## User-approved scope

- **VOD handling — all:** automatic Twitch VOD discovery, authorized acquisition where available, local recording import, watched-folder monitoring and metadata/history.
- **AI detectors — all:** audio excitement, Whisper speech recognition, Twitch chat spikes, kills, clutch moments, victory signals, funny moments, facecam reactions and personalized learning.
- **Publishing — approval-first:** creator approval is mandatory before any publish attempt; two daily scheduling slots, OAuth/token refresh and duplicate protection.
- **Job processing — full:** durable queue, progress, pause/resume checkpoints, cancellation, retry/recovery and job history.
- **Analytics — full:** published-clip tracking, available views/engagement, performance comparisons and top-performing clips, with metric source and freshness.
- **Desktop — selected core experience:** dashboard, creator profiles, system tray, startup option, notifications and themes.
- **Performance — all:** hardware profiles, GPU acceleration when supported, CPU-only fallback, Lite mode, resource controls, model management, disk-space and thermal safeguards.

The user also approved a configurable vertical Editing Studio with multiple layouts, caption styles, facecam positioning, backgrounds, editing modes, effects and reusable templates. It is important, but does not outrank a working end-to-end pipeline.

## Implementation order

1. **Reliability foundation:** persistent jobs and recovery integrated into actual workflows; responsive background workers; structured errors and source-safe processing.
2. **VOD lifecycle:** automatic detection, watched folders, repeat-safe imports, metadata and honest authorized acquisition adapters.
3. **Analysis pipeline:** common detector interface and timestamped confidence/reason output; deliver audio, Whisper and chat-based signals first, then add game/vision-specific models only with validated data.
4. **Vertical production:** layered 9:16 layouts, facecam detection/manual adjustment, captions, titles, categories and quality rules; all editing choices remain configurable.
5. **TikTok publishing:** official OAuth, refresh, permissions, approval enforcement, scheduler and duplicate safeguards.
6. **Analytics:** reconcile published posts and collect only metrics actually exposed by authorized APIs.
7. **Desktop operations:** dashboard, creator profiles, tray/startup/notifications/themes and job controls.
8. **Performance and safety:** GPU/CPU profiles, Lite mode, resource/model management, disk and thermal safeguards.
9. **Expansion:** weekly compilations, long-form generation and permission-scoped plugins after the core workflow is stable.

## Acceptance gates

- Repeated VOD scans are idempotent; source recordings remain unchanged.
- Interrupted jobs recover predictably; pause/resume happens at safe checkpoints, not by pretending an arbitrary FFmpeg process can be paused safely.
- Detectors return timestamps, confidence and an explanation; unsupported model capabilities are clearly unavailable rather than simulated.
- FFprobe validates rendered dimensions, duration, audio and caption timing.
- No TikTok publish attempt occurs without explicit approval; API tests are mocked until an authorized developer-account test is possible.
- Analytics preserve source, timestamp and freshness; unavailable metrics are never invented.
- CPU-only mode remains functional; GPU acceleration is capability-detected and safely falls back.
- Windows packaging and the complete CI matrix pass for the exact branch head before reporting validation as complete.

## External constraints

- Twitch Helix exposes VOD metadata, not a general-purpose VOD media download endpoint. Do not claim Helix itself downloads VOD files.
- Chat replay availability varies by stream and API access.
- Kills, clutches, victory, funny moments and facecam reactions need appropriate game/vision models and labeled validation footage; generic audio analysis is not enough.
- TikTok Direct Post requires developer-app configuration, user authorization, approved scopes and platform review.
- Keep secrets in OS credential storage; never embed private client secrets in the application.

## Delivery rules

- Commit to the existing feature branch and update PR #2.
- Keep PR #2 open and unmerged.
- Add focused tests for each integration increment and run CI/Windows packaging after meaningful changes.
- Report only behavior actually implemented and validated.