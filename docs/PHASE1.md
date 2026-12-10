# Phase 1 — Desktop foundation

## Included
- PySide6 dashboard with sidebar navigation and overview cards.
- Local video import for common video formats.
- SQLite VOD library with search, duration metadata, and safe record removal.
- FFprobe duration detection when FFmpeg is installed; importing remains available without it.
- Hardware summary and Lite/Balanced/Performance profile selection.
- Persistent settings and configurable output directory.
- Dark purple VODRIFT theme and scalable SVG icon source.

## Windows setup
1. Install Python 3.11+.
2. Optional but recommended: install FFmpeg and add ffmpeg and ffprobe to PATH.
3. Create a virtual environment, activate it, and install requirements.txt.
4. Launch with python -m app.main.

## Tests
Run python -m unittest discover -s tests -v.

## Current limitations
This milestone imports local files only. It does not download Twitch VODs, detect highlights, edit clips, or publish to social platforms. Removing an item from the library removes only its database record, never the source video.
