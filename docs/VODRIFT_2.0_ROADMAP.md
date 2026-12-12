# VODRIFT 2.0 — Ultimate Production Studio Roadmap

**Approved direction:** Option 4, all major capabilities.  
**Must-haves:** A gameplay intelligence, B AI highlight scoring, C personal learning, F adaptive editing, G multiple edit versions, H facecam studio, M AI assistant, R live clipping, W multi-platform publishing, Z performance learning.  
**Development:** dependency order.  
**Git:** PR #2 is merged into `main`; subsequent work ships on focused feature branches and pull requests.

## Product outcome

A local-first production studio:
**recording/VOD reference → library → multi-signal analysis → ranked highlights → configurable edit variants → human approval → scheduled publishing → analytics → improved recommendations.**

## Existing foundation and gaps

Already present on the branch: PySide6 desktop shell; SQLite VOD metadata/history and durable jobs; Twitch PKCE/Helix metadata discovery; local import and watched-folder foundations; FFmpeg/FFprobe clipping and 9:16 rendering; audio-energy candidates and optional faster-whisper; layered filter-graph foundation; approval-first queue and two daily slots; TikTok posting client groundwork; analytics/resource/audit/plugin/compilation service foundations; Windows packaging and updater groundwork.

Still incomplete: watched-folder service lifecycle/settings integration; fully responsive background execution for all workflows; gameplay-aware and facecam detectors; interactive layered facecam editor; variant comparison; TikTok in-app OAuth/token refresh and continuous scheduler; AI assistant; live capture; YouTube/Instagram providers; performance-driven creator learning.

Important constraints: Twitch Helix exposes VOD metadata/watch references, not a general VOD-file download endpoint. Gameplay classifiers need labeled footage and validation. TikTok and other platforms require current official API eligibility, user authorization and scopes. CI builds do not replace real-PC or authorized-account smoke tests.

## Architecture rules

- PySide6 views call services; long-running work runs in the persistent job worker.
- One versioned evidence contract: event type, source, start/end timestamps, confidence, explanation and model/version.
- Creator profiles own preferences, feedback, jobs, accounts, schedules, outputs and analytics; enforce isolation in every query.
- Source media is immutable. Edit recipes are declarative and reproducible.
- AI models are optional/lazy-loaded with capability reporting and CPU fallback.
- Publishing is approval-first, auditable, idempotent and provider-scoped.
- The assistant uses typed, allowlisted application commands; no arbitrary shell or unrestricted filesystem tools.
- Missing model signals or platform metrics remain unavailable; never fabricate them.

## Dependency-ordered stages

### 0. Stabilize the current production spine
Integrate watched-folder monitoring into Settings and app startup/shutdown; move scans, Twitch refresh and media work off the UI thread; standardize job errors, checkpoints, cancellation, retry and partial-output cleanup; verify restart recovery and idempotency.

**Gate:** responsive UI, repeat-safe scans, immutable sources, safe interrupted-job recovery and no partial render treated as complete.

### 1. Shared intelligence and creator foundation
Add migrations/contracts for creator profiles, detector configuration, feedback, edit recipes, variant groups, model registry and provenance. Standardize timestamped evidence and capability discovery. Build deterministic offline fixtures.

**Gate:** migrations preserve data; evidence is traceable; profiles are isolated; missing models are clearly unavailable.

### 2. A/B/C — Gameplay AI, scoring and learning
A: add detector adapters incrementally for supported game events, visual cues, facecam reactions and optional OCR/UI signals; correlate with audio, speech and chat when available.  
B: create explainable ranking from evidence, duration/pacing, signal agreement and creator preferences; deduplicate overlapping candidates and show score contributions.  
C: capture keep/reject/favorite/trim/edit-choice feedback; begin with transparent per-creator preference weighting before complex model training. Do not train on private media by default.

**Gate:** timestamp/scoring fixture tests; labeled validation set with per-event precision/recall or suitable metrics; explainable recommendations; controlled tests show feedback changes ranking. Do not call an event detector reliable until measured.

### 3. F/G/H — Adaptive editing, variants and facecam studio
F: define edit recipes for crop/focus/zoom/cuts/transitions/captions/audio; propose edits from evidence but allow manual override.  
G: create named alternatives from one candidate, save recipe/output/version metadata, preview side-by-side and prevent approved exports being overwritten.  
H: provide automatic facecam-region suggestions where supported plus manual region selection; circular, square, floating, split-screen and picture-in-picture layouts; configurable backgrounds and per-clip overrides.

**Gate:** preview and render share the same recipe; FFprobe validates dimensions, duration, audio and output integrity; layout geometry tests pass; every automatic choice can be overridden.

### 4. M — VODRIFT AI assistant
Map natural-language requests to typed commands: search VODs, find moments, explain scores, create variants, adjust edits, summarize jobs and prepare publishing drafts. Require confirmation for consequential actions. Scope every command to the active creator and audit actions.

**Gate:** tests cover ambiguity, permissions and failures; assistant cannot access another creator's data or publish unapproved content; no arbitrary shell execution.

### 5. R — Live clipping
Start with explicitly configured local/OBS-supported capture sources. Add a bounded rolling buffer, disk quota/retention, timestamped segment saving, live session health, manual save action/hotkey and restart recovery. Reuse the same library/job/detector/editor pipeline. Chat is optional evidence when authorized and available.

**Gate:** long capture respects disk limits; saved ranges are playable and timestamp-correct; restart/stop does not corrupt the library. Test local/synthetic sources before real streaming.

### 6. W — Multi-platform publishing
Refactor around provider contracts for authorization, capabilities, upload, status reconciliation and metrics. Complete TikTok OAuth/token refresh first; add YouTube Shorts and Instagram Reels only after checking current official API requirements. Add platform-specific export validation, descriptions/privacy options, per-target approval, idempotency and retries.

**Gate:** mocked provider contract tests; each target independently requires approval; expired tokens fail safely. No live-post claim until an authorized account test passes.

### 7. Z — Analytics and performance learning
Reconcile published IDs and only metrics exposed by each provider. Store provider, value, collection time and freshness. Compare performance by event, duration, recipe, caption and hook; show sample-size warnings. Feed sufficiently fresh, reliable outcomes into creator-specific ranking preferences.

**Gate:** every metric has provenance/freshness; unavailable values are never invented; rate limits do not erase history; controlled tests prove outcomes update recommendations predictably.

### 8. Full desktop integration, performance and release gates
Integrate all flows into PySide6. Add model management, Lite mode, GPU capability detection, CPU fallback, resource/disk/thermal guardrails, profile switching, notifications and diagnostics. Run Windows install/upgrade/rollback/uninstall smoke tests in addition to CI.

**Gate:** full CI matrix passes on exact branch head; CPU-only works; long jobs survive restart; UI remains responsive; manual Windows and authorized-provider checks are documented separately from CI.

### 9. Later expansion
Weekly/monthly compilations, long-form generation, team workspaces, creator/editor permissions, signed permission-limited plugins, shareable recipes and optional cloud processing with explicit upload consent/cost controls. These are not prerequisites for the ten must-haves.

## Cross-cutting test strategy

Unit tests for migrations, evidence, scoring, recipes, provider contracts, permissions and state transitions. Deterministic media fixtures for timing, geometry, subtitles and FFprobe. Mock external APIs in CI. Integration tests for restart/recovery, creator isolation, duplicate prevention and approval enforcement. Windows packaging checks plus a separate real-PC smoke-test checklist.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Gameplay model quality and labeled data | Ship per detector; publish measured validation |
| Facecam layout diversity | Always provide manual region editor |
| Live capture and disk use | Bounded buffer, quotas, health status |
| Platform API eligibility changes | Verify official contracts before each provider |
| Delayed/unavailable metrics | Preserve provenance/freshness; never infer missing values |
| Assistant misinterpretation | Typed allowlist, confirmations, audit log |
| GPU/driver variance | Capability checks and tested CPU fallback |

## Delivery rules

1. Implement in dependency order using focused branches and pull requests.
2. Keep changes reviewable, with focused tests and documentation per increment.
3. Run/report CI for the exact latest commit; distinguish CI from physical-device and live-account testing.
4. Keep all editing styles optional and user-selectable.
5. Never claim model accuracy, live capture, publishing or updater reliability without corresponding validation.

## Implementation log

### December 10, 2026 — incremental foundations
- Stage 0: integrated watched-folder controls and watcher lifecycle into the desktop Settings flow; added settings and watcher tests.
- Stage 1: versioned detector evidence with finite-value validation and provenance-preserving merges.
- Stage 1: added local SQLite creator profiles, editable preference JSON and creator-scoped feedback events. This is explicit feedback capture, not model training.
- Stage 2B: added a deterministic explainable ranker using the existing candidate score plus overlapping detector evidence; creator signal weights are bounded and each result includes a score breakdown and reasons.
- Focused tests added for profile isolation, feedback validation and ranking behavior. CI for the newest commit is pending; no real gameplay-model accuracy or PC smoke test is claimed.


### December 10, 2026 — scoring wired into the job pipeline
- The approval-first daily clip pipeline now runs explainable ranking after audio/transcript candidate generation and before rendering.
- Job payloads can carry versioned detector evidence and explicit creator preferences. If a creator ID is supplied and a matching local profile exists, the handler loads that profile's saved preferences.
- Rendered clip records include score breakdowns and ranking reasons; the publishing queue remains approval-gated.
- Test files use the repository's standard-library unittest runner (no extra pytest dependency).
- Gameplay event detection is still an adapter contract/evidence input; no unsupported gameplay classifier or accuracy claim has been added.


### December 10, 2026 — detector adapter contract
- Added a model-agnostic detector registry with declared event/modality capabilities, version metadata and optional availability checks.
- Adapter execution is isolated: unavailable models are reported separately, adapter failures are captured without aborting other detectors, and outputs must be validated `Detection` records.
- Accepted evidence receives adapter name/version provenance and is returned in timestamp order.
- Added deterministic unit tests for capability reporting, provenance, unavailable adapters, failures, invalid outputs and registry validation.
- This is an integration contract only; no gameplay model is bundled, downloaded, or claimed accurate.


### December 10, 2026 — detector pipeline and editing foundations
- The daily clip pipeline now accepts an explicitly injected detector registry, runs available adapters against the local source, combines returned evidence with supplied evidence, and passes the merged evidence into explainable ranking.
- Adapter availability and per-adapter failures are attached to each resulting clip record; one optional adapter failure does not abort the clip batch.
- Added a deterministic integration test proving registry evidence changes candidate ordering without requiring a real model or GPU.
- Added `app/services/edit_recipes.py`: creator-scoped declarative edit recipes, named variant groups, per-variant recipes/output paths/status, and creator ownership checks.
- Added tests for recipe upserts, variant persistence, creator isolation and invalid settings/statuses.
- These are service/pipeline foundations. The desktop facecam editor, actual render-variant UI, model-backed gameplay inference and measured classifier quality remain outstanding.


### December 10, 2026 — creator learning and adaptive editing
- Added `CreatorLearningService`: explicit accepted/rejected feedback can produce bounded per-signal weight proposals after a configurable minimum sample count. Recommendations are not applied automatically; a separate explicit apply call persists them to the creator profile.
- Feedback is scoped to the requested creator and ignores unsupported signal labels. This is transparent preference adjustment, not private-media model training.
- Added `suggest_adaptive_recipe`: proposes optional 9:16 editing choices from overlapping detector evidence and creator defaults. Explicit creator overrides win; invalid layout/crop/zoom/caption settings are rejected.
- The daily clip pipeline now attaches each clip's adaptive recipe and detector availability/error status to its result record.
- Added unit tests for learning thresholds, bounded proposals, explicit application, creator isolation, adaptive evidence suggestions, manual overrides and pipeline integration.
- CI from the preceding detector/pipeline batch exposed a missing `detector_status` result field. The field is now included alongside the adaptive recipe and the integration test asserts both. The earlier run was not a pass; the corrected exact-head run must be checked before claiming validation.


### December 10, 2026 — assistant safety boundary
- Added a typed assistant command registry. Only explicitly registered commands can execute; each receives an active creator ID and a copied argument object.
- Commands can require explicit confirmation. Command dispatch records creator, command, arguments and confirmation state through an optional audit callback.
- No natural-language model, arbitrary shell, unrestricted filesystem access or direct publishing capability is included in this service.
- Added tests for allowlisting, creator scoping, confirmation enforcement, argument validation and unsafe command rejection.


### December 10, 2026 — live-capture buffer foundation
- Stage 5: added `app/services/live_capture.py`, a local rolling-segment index with configurable duration and byte caps, atomic JSON manifest writes, saved-moment markers and segment pinning.
- Added restart recovery that validates manifest-backed files and removes unindexed partial/orphan segment files; saved moments remain protected from normal retention pruning.
- Added focused tests for duration rotation, pinned-moment recovery, hard byte-limit rejection and path containment.
- This increment is the storage/retention layer only: it does not yet launch FFmpeg/OBS capture, provide a hotkey/UI, or assemble moment segments into an export. Capture source integration and Windows smoke testing remain outstanding.


### December 10, 2026 — FFmpeg capture backend
- Added `app/services/ffmpeg_capture.py` to launch FFmpeg with a shell-free argument list, segment an explicitly configured input into Matroska chunks, read FFmpeg's completed-segment CSV index and feed finalized segments into the bounded rolling buffer.
- Added a supervised monitor thread, graceful stop request with terminate/kill fallback, recent-moment pinning over finalized segments and callbacks for segment/error events.
- Added command-construction tests covering segment muxer settings, required input arguments and bounded segment durations.
- This is a backend service, not yet exposed in the desktop UI. Device-specific OBS/DirectShow configuration, audio/video source selection, Windows smoke testing and moment-to-export assembly remain outstanding.


### December 10, 2026 — saved-moment export
- Added FFmpeg assembly of a saved moment into a standalone MP4, using a concat manifest and trimming to the selected session-time range.
- Export refuses to overwrite existing files, runs without a shell, applies a standard H.264/AAC output profile and removes temporary manifests and failed partial outputs.
- Added mocked tests for successful export command flow and failure cleanup. Real media/FFmpeg codec compatibility and UI/job integration remain to be smoke-tested.

- Extended the FFmpeg backend tests to exercise completed-segment CSV ingestion, buffer indexing, segment callbacks and recent-moment pinning without requiring a real capture device.


### December 10, 2026 — end-to-end clip batch reliability
- Hardened the daily VOD-to-clip batch so it never overwrites an existing clip file: colliding names receive a numbered suffix.
- A render is accepted only when it produces a non-empty file. If a later render fails, earlier outputs from that incomplete batch are removed rather than left looking like a completed batch.
- If the approval-queue scheduling step fails, newly rendered but unqueued files are removed. Original VODs and pre-existing clip files remain untouched.
- Added tests for collision handling, empty renderer output, mid-batch failure cleanup and queue-failure cleanup. This improves pipeline safety; it does not yet establish gameplay-model quality, platform posting or full desktop workflow completion.


### December 11, 2026 — first local visual-intelligence signal
- Added an opt-in FFmpeg frame-difference adapter that samples low-resolution grayscale frames locally at 0.5 fps and finds sustained visual-activity intervals.
- Visual activity is stored as versioned detector evidence with timestamps, confidence, sampling metadata and explicit provenance. It contributes its own bounded explainable ranking signal; it is not mislabeled as a kill, clutch, victory or other semantic gameplay event.
- The daily pipeline accepts `use_visual_analysis=true` in its job payload. The feature adds no Python package or model download; FFmpeg is already a VODRIFT requirement. When opted in, analysis runs locally and adapter failures remain visible in detector status.
- Added deterministic tests for activity detection, missing FFmpeg, configuration validation and score explanation.
- Remaining work: expose a creator-facing toggle in the desktop UI, validate against representative real VODs, and consider dedicated semantic gameplay models only after measured validation.


### December 12, 2026 — optional AI runtime and scene-transition signal
- Added hardware-aware faster-whisper runtime selection using CTranslate2 capability discovery: CUDA FP16, CUDA INT8/FP16, then CPU INT8/FP32 fallback. Added unit coverage for capability selection and model construction.
- Added an optional PySceneDetect adaptive scene-cut adapter. Each cut becomes timestamped, provenance-bearing evidence around the transition; cuts are explicitly not treated as gameplay highlights.
- Added a Settings toggle, job-payload wiring, optional dependency file and documentation for scene intelligence.
- Both integrations remain optional and local. PySceneDetect is not installed by default; when unavailable the detector registry reports it rather than failing the clip batch.
- CI is queued/running on the updated branch; no green result is claimed until the exact head completes. GPU acceleration and scene-detection quality still require real Windows hardware/VOD validation.


### December 12, 2026 — durable job checkpoint isolation
- Added a dedicated nullable `checkpoint_json` column through an additive SQLite migration.
- Job checkpoints no longer overwrite the user-facing status/progress message, so a resumed worker can retain both its last visible status and its recovery metadata.
- Checkpoint payloads are serialized with strict JSON validation (including rejection of non-finite numbers); malformed checkpoint data raises a clear `JobError`.
- Job listing and atomic claiming now expose parsed checkpoint data as a separate field.
- Added regression tests for message preservation, checkpoint round-trip, invalid checkpoint payloads and migration of an existing pre-checkpoint jobs database.
- CI is pending on the new branch; no integration of checkpoint-aware resume into every worker is claimed yet.


### December 12, 2026 — interruption history correctness
- Daily pipeline shutdown interruptions now record a `cancelled` processing-history outcome instead of a false `failed` outcome. The durable job itself remains recoverable and is requeued by the worker on restart.
- Added a regression test proving a shutdown cancellation is distinguished from a real pipeline failure.
- This corrects the per-VOD audit trail; it does not claim mid-FFmpeg cancellation or automatic resume from arbitrary render offsets.


### December 12, 2026 — competing worker claim safety
- SQLite job claiming now acquires an immediate write reservation before selecting the oldest queued job. This prevents concurrent processes from both reading the same queued row and racing to upgrade deferred transactions.
- Added a two-worker/two-queue-instance regression test proving one queued job is claimed exactly once without lock errors.
- Cross-process stress behavior remains covered by deterministic local concurrency tests and should still be monitored under real multi-process load.


### December 12, 2026 — checkpoint visibility in the desktop monitor
- Expanded the background job table to show the saved checkpoint name alongside status, progress and details.
- The full checkpoint payload is available as a tooltip, keeping the table compact while making recovery state inspectable.
- This surfaces checkpoint metadata for diagnosis; it does not imply all handlers can yet resume from every checkpoint.


### December 12, 2026 — manual render interruption cleanup
- Manual clip and vertical render handlers now verify shutdown state after FFmpeg returns. If the app is closing, the job remains recoverable instead of being reported complete.
- Failed or interrupted manual renders remove the incomplete destination file where possible, preventing a partial MP4 from appearing as a finished clip.
- Added regression tests for encoder failure cleanup and shutdown arriving while FFmpeg is running.
- This does not forcibly terminate FFmpeg mid-render; it lets the active process return, then discards its output and allows the durable job to recover on next launch.


### December 12, 2026 — daily pipeline cancellation cleanup
- Cooperative shutdown at render-start, between rendered clips, after the final render, or immediately before queue insertion now removes every output created by the interrupted batch.
- Cancellation is re-raised as a recoverable job interruption rather than being converted into an ordinary pipeline failure.
- Added regression tests for shutdown between the two renders and immediately before approval-queue insertion.
- This protects local files and queue consistency; it does not provide arbitrary mid-FFmpeg pause/resume.
