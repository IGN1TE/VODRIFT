$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$AppVersion = if ($env:VODRIFT_VERSION) { $env:VODRIFT_VERSION } else { "0.2.0" }
$IsccCandidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    throw "Inno Setup 6 was not found. Install it with: choco install innosetup -y"
}
if (-not (Test-Path "dist\VODRIFT\VODRIFT.exe")) {
    throw "Build the PyInstaller app first (expected dist\VODRIFT\VODRIFT.exe)."
}
New-Item -ItemType Directory -Force -Path "dist\installer" | Out-Null
& $Iscc "/DAppVersion=$AppVersion" "installer\VODRIFT.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed with exit code $LASTEXITCODE" }
Write-Host "Installer created: dist\installer\VODRIFT-Setup.exe"
