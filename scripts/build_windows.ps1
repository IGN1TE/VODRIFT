$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3.11 -m venv .venv
}
$Python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt pyinstaller
& $Python -m PyInstaller --noconfirm --clean --windowed --name VODRIFT --paths . --hidden-import app.integrations.twitch._build_config --collect-all PySide6 --collect-all keyring --add-data "assets;assets" app\main.py
Write-Host "Build complete: dist\VODRIFT"
