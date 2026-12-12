"""GitHub Releases updater for packaged Windows builds.

Updates are installed only from a published GitHub Release asset with a SHA-256
digest. Development builds and unauthenticated Actions artifacts are not installed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.version import VERSION

REPOSITORY = "IGN1TE/VODRIFT"
CURRENT_VERSION = VERSION
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
USER_AGENT = "VODRIFT-Updater"


class UpdateError(RuntimeError):
    pass


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    download_url: str
    sha256: str
    release_url: str
    notes: str = ""


def _version_tuple(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", value.lstrip("vV"))
    if not numbers:
        raise UpdateError(f"Unrecognized release version: {value}")
    parts = tuple(int(part) for part in numbers[:4])
    return parts + (0,) * (4 - len(parts))


def check_for_update(current_version: str = CURRENT_VERSION) -> UpdateInfo | None:
    request = urllib.request.Request(
        API_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            release: dict[str, Any] = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise UpdateError(f"Could not check GitHub Releases: {exc}") from exc

    if release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name", "")).strip()
    if not tag or _version_tuple(tag) <= _version_tuple(current_version):
        return None

    assets = release.get("assets") or []
    asset = next(
        (item for item in assets if str(item.get("name", "")).lower() == "vodrift-windows.zip"),
        None,
    )
    if not asset:
        raise UpdateError("A newer release exists, but it has no VODRIFT-Windows.zip asset.")
    digest = str(asset.get("digest") or "")
    match = re.fullmatch(r"sha256:([a-fA-F0-9]{64})", digest)
    if not match:
        raise UpdateError("The release asset has no valid SHA-256 digest; refusing an unverified update.")
    url = str(asset.get("browser_download_url") or "")
    if not url.startswith(f"https://github.com/{REPOSITORY}/releases/download/"):
        raise UpdateError("The release asset download URL is not an approved GitHub Releases URL.")

    return UpdateInfo(
        version=tag.lstrip("vV"),
        download_url=url,
        sha256=match.group(1).lower(),
        release_url=str(release.get("html_url") or ""),
        notes=str(release.get("body") or ""),
    )



def _install_script_text() -> str:
    """PowerShell updater with bounded shutdown wait and rollback on launch failure."""
    return r"""
param([int]$TargetProcessId, [string]$InstallDir, [string]$NewDir, [string]$BackupDir)
$ErrorActionPreference = 'Stop'
$PreviousMoved = $false
try {
    try {
        Wait-Process -Id $TargetProcessId -Timeout 120 -ErrorAction Stop
    } catch {
        if (Get-Process -Id $TargetProcessId -ErrorAction SilentlyContinue) {
            throw 'VODRIFT did not close within 120 seconds; update cancelled.'
        }
    }
    if (Test-Path $BackupDir) { Remove-Item -Recurse -Force $BackupDir }
    Move-Item -LiteralPath $InstallDir -Destination $BackupDir
    $PreviousMoved = $true
    Move-Item -LiteralPath $NewDir -Destination $InstallDir
    $App = Start-Process -FilePath (Join-Path $InstallDir 'VODRIFT.exe') -PassThru
    Start-Sleep -Seconds 3
    if ($App.HasExited) {
        throw 'The updated VODRIFT process exited during startup; restoring the previous version.'
    }
} catch {
    if ($PreviousMoved -and (Test-Path $BackupDir)) {
        if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
        Move-Item -LiteralPath $BackupDir -Destination $InstallDir
        Start-Process -FilePath (Join-Path $InstallDir 'VODRIFT.exe')
    }
    Add-Content -LiteralPath (Join-Path $env:LOCALAPPDATA 'VODRIFT-update-error.log') -Value $_
    exit 1
}
""".strip()

def stage_windows_update(info: UpdateInfo, install_directory: Path | None = None) -> Path:
    """Download, verify and extract an update; return a detached installer script."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        raise UpdateError("In-app installation is available only in a packaged Windows build.")
    install_dir = Path(install_directory or Path(sys.executable).resolve().parent).resolve()
    if not install_dir.is_dir():
        raise UpdateError("Could not locate the current VODRIFT installation folder.")

    parent = install_dir.parent
    staging = Path(tempfile.mkdtemp(prefix=".vodrift-update-", dir=parent))
    archive = staging / "update.zip"
    extracted = staging / "new"
    extracted.mkdir()
    try:
        request = urllib.request.Request(info.download_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response, archive.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        with archive.open("rb") as downloaded:
            digest = hashlib.file_digest(downloaded, "sha256").hexdigest()
        if digest != info.sha256:
            raise UpdateError("The downloaded update failed SHA-256 verification.")

        with zipfile.ZipFile(archive) as bundle:
            root = extracted.resolve()
            for member in bundle.infolist():
                destination = (extracted / member.filename).resolve()
                if destination != root and root not in destination.parents:
                    raise UpdateError("The update archive contains an unsafe file path.")
            bundle.extractall(extracted)
        if not (extracted / "VODRIFT.exe").is_file():
            raise UpdateError("The downloaded archive does not contain VODRIFT.exe.")

        script = staging / "install-update.ps1"
        backup = parent / (install_dir.name + ".previous")
        script.write_text(_install_script_text(), encoding="utf-8")
        staged_app = staging / "app"
        extracted.rename(staged_app)
        launcher = staging / "launch-update.cmd"
        launcher.write_text(
            '@echo off\r\n'
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -File '
            f'"{script}" -TargetProcessId {os.getpid()} '
            f'-InstallDir "{install_dir}" -NewDir "{staged_app}" -BackupDir "{backup}"\r\n',
            encoding="utf-8",
        )
        return launcher
    except Exception:
        import shutil
        shutil.rmtree(staging, ignore_errors=True)
        raise


def launch_staged_update(launcher: Path) -> None:
    if os.name != "nt":
        raise UpdateError("Windows is required to install this update.")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    subprocess.Popen(
        ["cmd.exe", "/c", str(Path(launcher).resolve())],
        cwd=str(Path(launcher).resolve().parent),
        creationflags=flags,
        close_fds=True,
    )
