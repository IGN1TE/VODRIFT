# Clip Studio

Clip Studio creates new MP4 files from local VODs using FFmpeg. Source recordings are never overwritten or modified.

## Requirements
Install FFmpeg and ensure `ffmpeg.exe` is available on PATH. Verify in PowerShell with `ffmpeg -version`.

## Standard clip
1. Import a local recording or select a local VOD in the library.
2. Choose **Create clip**.
3. Enter the start offset and clip length in seconds.
4. VODRIFT renders an H.264/AAC MP4 into the configured output folder. Rendering runs as a persistent background job, so the rest of the app remains usable and interrupted jobs can be recovered after restart.

## Vertical short-form clip
Choose **Create vertical TikTok clip** in the VOD Library, then enter the start and duration. The renderer scales and center-crops to 1080×1920 (9:16), encodes H.264/AAC and preserves the source. Rendering runs as a persistent background job; both render actions are disabled while a manual render is queued or running. Job status and progress appear in the Overview background-jobs panel. Interrupted jobs are recovered after restart, and closing VODRIFT waits for the active job to reach a safe finish.

## Captions
The editor module accepts timestamped transcript segments and writes an SRT file for FFmpeg subtitle burn-in. This is available to the pipeline/API layer; the desktop UI does not yet automatically transcribe and caption each clip.

## Current limitations
- Facecam must be supplied as a separate local recording. VODRIFT does not automatically detect, extract or track a facecam from a single mixed stream recording.
- Gameplay and facecam use the same clip start offset; there is no independent sync-offset control yet.
- No timeline editor, keyframe controls or smart subject tracking yet.
- SRT burn-in is supported by the renderer, but automatic speech-to-caption generation is not yet wired into the desktop workflow.


## Gameplay + facecam layouts

From VOD Library, select a local gameplay recording and choose **Create vertical TikTok clip**. Pick **Gameplay + facecam overlay** to combine a separate facecam recording with the gameplay source. VODRIFT offers a floating facecam overlay or a top/bottom split-screen layout, plus blurred, solid-black or zoomed gameplay backgrounds. The facecam recording must cover the same requested start and duration as the gameplay recording. The two recordings are assumed to share a common timeline; adjust/synchronize them externally before importing if they were started at different times. Both files are kept unchanged and the result is rendered as a new MP4.
