# Faster-Whisper Hardware-Aware Runtime Design

**Date:** 2026-12-12

## Intent
Make optional speech transcription faster on supported NVIDIA GPUs without making GPU support a requirement or breaking CPU-only Windows installs.

## Goals
- Detect supported CTranslate2 compute types at runtime.
- Prefer CUDA FP16, then CUDA INT8/FP16 when supported.
- Fall back to CPU INT8, then CPU FP32.
- Keep faster-whisper optional and lazily imported.
- Make runtime selection deterministic and unit-testable.

## Non-goals
- Installing CUDA, cuDNN, NVIDIA drivers, or model files automatically.
- Claiming a GPU is supported based only on the presence of an NVIDIA card.
- Changing transcription model size, accuracy, or user-facing settings in this increment.

## Constraints
- Existing optional dependency remains `requirements-optional-ai.txt`.
- Baseline audio analysis must work without faster-whisper or CTranslate2.
- Runtime selection must use CTranslate2's `get_supported_compute_types(device)`.
- If CUDA capability probing fails, continue with CPU.
- Do not catch transcription/model errors and silently hide them as a successful CPU run.

## Approaches
1. **Always CPU INT8 (current):** simplest, predictable, but leaves supported GPUs unused.
2. **Hardware-aware runtime selection (chosen):** ask CTranslate2 which compute types are supported, prefer CUDA precision when available, otherwise use CPU INT8. This is explicit, testable and preserves CPU-only compatibility.
3. **Blind `device="auto"`:** concise, but makes the selected device/precision less explainable and provides less control over fallback behavior.

## Design
Add a small runtime-selection helper in `app/engine/highlights.py`. It lazily imports CTranslate2 only when optional transcription is requested. It probes CUDA supported compute types and chooses CUDA FP16, then CUDA INT8/FP16; if probing fails or neither is available, it probes CPU and chooses INT8 or FP32. `transcribe_optional` passes the selected device and compute type to `WhisperModel`.

## Acceptance
- Unit tests cover CUDA FP16, CUDA INT8/FP16, CUDA probe failure, CPU INT8 and CPU FP32.
- Existing baseline and full test suite remain green.
- Optional AI dependencies remain out of the standard installer requirements.
