# Builds a single self-contained dist\octopet.exe (no Python needed on the target machine).
# Usage (PowerShell, from the repo root):
#   .\build_windows.ps1 -ClientId Ov23liXXXXXXXXXXXXXX    # bake in your OAuth app's client id
#   .\build_windows.ps1                                   # keep the id already in octopet\_client_id.py
param([string]$Py = "3.14", [string]$ClientId = "", [string]$ReleaseRepo = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ($ReleaseRepo -and $ReleaseRepo -notmatch '^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$') {
    throw "ReleaseRepo must be owner/repository"
}

if ($ClientId) {
    Set-Content -Encoding utf8 octopet\_client_id.py @"
# Public OAuth client id of your GitHub OAuth App / GitHub App (Device Flow enabled). Not a secret.
CLIENT_ID = "$ClientId"
"@
}

if (-not (Test-Path .venv-win)) {
    if ($env:pythonLocation) { & "$env:pythonLocation\python.exe" -m venv .venv-win }  # actions/setup-python
    else { py -$Py -m venv .venv-win }
}
$python = ".\.venv-win\Scripts\python.exe"
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet "PySide6-Essentials>=6.5" keyring pyinstaller 'truststore>=0.10; python_version >= "3.10"'
if ($LASTEXITCODE) { throw "pip install failed" }

# Only QtCore/QtGui/QtWidgets are used; drop the rest to keep the exe small.
$excludes = @("QtNetwork","QtQml","QtQuick","QtPdf","QtSvg","QtOpenGL","QtDBus","QtMultimedia","QtWebEngineCore") |
    ForEach-Object { "--exclude-module=PySide6.$_" }

$releaseData = @()
if ($ReleaseRepo) {
    New-Item -ItemType Directory -Force build | Out-Null
    Set-Content -Encoding ascii build/release-repo.txt $ReleaseRepo
    $releaseData = @("--add-data", "build/release-repo.txt:octopet",
                     "--add-data", "octopet/install-update.ps1:octopet")
}
& $python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name octopet --icon assets\octopet.ico `
    --add-data "octopet/assets/*-sprites.png:octopet/assets" `
    --add-data "octopet/assets/sprites.json:octopet/assets" `
    --hidden-import keyring.backends.Windows `
    @excludes @releaseData octopet\__main__.py
if ($LASTEXITCODE) { throw "pyinstaller failed" }

Get-Item dist\octopet.exe | Select-Object FullName, @{n="MB";e={[math]::Round($_.Length/1MB,1)}}
