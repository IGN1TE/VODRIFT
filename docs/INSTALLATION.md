# Installation (Windows)

## Recommended: Windows installer

Download `VODRIFT-Setup.exe` from the latest GitHub Release and run it. The installer:
- Installs VODRIFT for the current Windows user under `%LOCALAPPDATA%\Programs\VODRIFT`; administrator access is not required.
- Adds a Start Menu shortcut and can optionally add a desktop shortcut.
- Offers to launch VODRIFT when setup finishes.
- Keeps settings, credentials, VOD history, publishing history and generated media outside the application folder. Uninstalling VODRIFT does not delete those user files.

To update an installed copy, open **Settings → Check for Updates**. The updater checks the latest stable GitHub Release and installs only the `VODRIFT-Windows.zip` asset after SHA-256 verification. It stages the update, replaces the application folder and relaunches VODRIFT. A rollback copy is retained if the folder swap fails.

## Portable/test package

The `VODRIFT-Windows.zip` asset is the portable application folder and is also the signed-off payload format used by the in-app updater. Extract it to a user-writable folder and launch `VODRIFT.exe`.

## Build from source

Requirements: Windows 10/11 64-bit, Python 3.11+, and Inno Setup 6. FFmpeg on PATH is required for clip rendering, but not for importing local media or Twitch VOD metadata discovery.

From the repository root in PowerShell:

```powershell
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name VODRIFT --paths . --collect-all PySide6 --collect-all keyring --add-data "assets;assets" app\main.py
choco install innosetup --no-progress -y
./scripts/build_installer.ps1
```

The installer is written to `dist/installer/VODRIFT-Setup.exe`. Set `$env:VODRIFT_VERSION` before running the installer script to override its displayed version.

## FFmpeg

Install FFmpeg and add its bin directory to PATH. Verify with `ffmpeg -version` and `ffprobe -version`.

## Twitch

Follow [Twitch setup](TWITCH_SETUP.md) to register a Public Twitch application and configure its local OAuth redirect URL.

## Tests

Run `python -m unittest discover -s tests -v`.

The current application includes Twitch VOD metadata discovery and basic local trimming; it does not download Twitch VOD media files.
