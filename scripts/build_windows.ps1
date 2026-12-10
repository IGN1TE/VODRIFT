$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3.11 -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\python.exe -m pip install -r requirements.txt pyinstaller
& .\.venv\python.exe -m PyInstaller --noconfirm --clean --windowed --name VODRIFT --collect-all PySide6 --add-data "assets;assets" app\main.py
Write-Host "Build complete: dist\VODRIFT"
