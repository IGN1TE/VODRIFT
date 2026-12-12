# Hardware-Aware Faster-Whisper Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Use supported NVIDIA GPU compute for optional VODRIFT transcription while preserving a reliable CPU fallback.

**Architecture:** A pure selection helper receives a CTranslate2-compatible capability provider and chooses the best supported device/precision. The optional transcription function uses that choice when constructing Faster Whisper.

**Tech Stack:** Python, unittest, faster-whisper, CTranslate2.

**Spec:** `docs/superpowers/specs/2026-12-12-faster-whisper-device-selection-design.md`

## Global Constraints
- Keep faster-whisper optional and lazily imported.
- Do not change baseline audio analysis behavior.
- Use CTranslate2 `get_supported_compute_types(device)`.
- Do not install CUDA or model dependencies automatically.

## Review Focus
- CUDA capability query raises on CPU-only systems: must fall back to CPU.
- CUDA reports no usable low-precision type: must fall back to CPU.
- CPU lacks INT8: must choose FP32.
- Optional transcription remains absent from default requirements.
- Model constructor receives the selected device and compute type.

---

### Task 1: Runtime selection helper

**Files:**
- Modify: `app/engine/highlights.py`
- Create: `tests/test_whisper_runtime.py`

**Interfaces:**
- Produces: `_select_whisper_runtime(ctranslate2_module=None) -> tuple[str, str]`

- [ ] Write tests for CUDA FP16, CUDA INT8/FP16, CUDA probe failure, CPU INT8, and CPU FP32.
- [ ] Run `python -m unittest tests.test_whisper_runtime -v`; confirm the tests fail because the helper does not exist.
- [ ] Implement the minimal helper using `get_supported_compute_types`.
- [ ] Re-run the focused test module; confirm all cases pass.

### Task 2: Wire selection into optional transcription

**Files:**
- Modify: `app/engine/highlights.py`
- Modify: `tests/test_whisper_runtime.py`

**Interfaces:**
- Consumes: `_select_whisper_runtime(ctranslate2_module=None)`
- Produces: `transcribe_optional(...)` constructs `WhisperModel(model_size, device=device, compute_type=compute_type)`.

- [ ] Add a test that the selected device and compute type are passed to WhisperModel.
- [ ] Verify the test fails before implementation.
- [ ] Update `transcribe_optional` to pass the selected runtime.
- [ ] Run the focused tests and full suite: `python -m unittest discover -s tests -v`.
- [ ] Confirm `requirements-optional-ai.txt` remains the only faster-whisper dependency declaration.
- [ ] Commit the tested implementation.

