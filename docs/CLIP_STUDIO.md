# Clip Studio

Clip Studio creates a new MP4 from a local VOD using FFmpeg. It does not overwrite or modify the source recording.

## Requirements
Install FFmpeg and ensure ffmpeg.exe is available on PATH. Verify in PowerShell with ffmpeg -version.

## Create a clip
1. Import a local recording or select a local VOD already in the library.
2. Select the VOD and choose Create clip.
3. Enter the start offset and clip length in seconds.
4. VODRIFT renders an H.264/AAC MP4 into the configured output folder.

The current engine is a basic trim workflow. Automatic highlight detection, vertical reframing, captions, effects and a timeline editor are future milestones.
