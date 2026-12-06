$ErrorActionPreference = 'Stop'
$target = $env:OCTOPET_UPDATE_TARGET
$stage = $env:OCTOPET_UPDATE_STAGE
$new = Join-Path $stage 'update.exe'
$backup = Join-Path $stage 'previous.exe'
$oldDigest = $env:OCTOPET_UPDATE_OLD
$newDigest = $env:OCTOPET_UPDATE_NEW
$log = $env:OCTOPET_UPDATE_LOG
$appId = [int]$env:OCTOPET_UPDATE_PID
Remove-Item Env:OCTOPET_UPDATE_*
$replaced = $false
$launched = $false
try {
    if ((Get-FileHash -LiteralPath $new -Algorithm SHA256).Hash -ne $newDigest) {
        throw 'The downloaded executable failed verification.'
    }
    New-Item -ItemType File -Path (Join-Path $stage 'ready') | Out-Null
    Wait-Process -Id $appId -Timeout 30 -ErrorAction SilentlyContinue
    if (Get-Process -Id $appId -ErrorAction SilentlyContinue) {
        throw 'Octopet did not exit.'
    }
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $oldDigest) {
            throw 'The installed executable changed while the update was waiting.'
        }
        try {
            [IO.File]::Replace($new, $target, $backup)
            $replaced = $true
            break
        } catch [IO.IOException] {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $replaced) { throw 'The running executable could not be replaced.' }
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    Start-Process -FilePath $target -WorkingDirectory (Split-Path -Parent $target) -WindowStyle Hidden
    $launched = $true
} catch {
    Add-Content -LiteralPath $log -Value $_.Exception.Message
    if ($replaced -and (Test-Path -LiteralPath $backup)) {
        [IO.File]::Replace($backup, $target, (Join-Path $stage "failed.exe"))
        $replaced = $false
    }
    if (-not (Get-Process -Id $appId -ErrorAction SilentlyContinue) -and
        (Test-Path -LiteralPath $target) -and
        ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $oldDigest)) {
        $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
        Start-Process -FilePath $target -WorkingDirectory (Split-Path -Parent $target) -WindowStyle Hidden
    }
} finally {
    if ($replaced -and (Test-Path -LiteralPath $backup)) {
        Add-Content -LiteralPath $log -Value "Previous executable: $backup"
        Remove-Item -LiteralPath (Join-Path $stage 'ready'), $PSCommandPath -Force -ErrorAction SilentlyContinue
    } else {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($launched) {
    # A finished update leaves only previous.exe. Leave in-flight stages alone.
    $appDir = Split-Path -Parent $target
    foreach ($directory in (Get-ChildItem -LiteralPath $appDir -Directory -Filter '.octopet-update-*')) {
        if ($directory.FullName -eq $stage -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            continue
        }
        $contents = @(Get-ChildItem -LiteralPath $directory.FullName -Force -ErrorAction SilentlyContinue)
        if ($contents.Count -eq 1 -and $contents[0].Name -eq 'previous.exe' -and -not $contents[0].PSIsContainer) {
            try {
                Remove-Item -LiteralPath $contents[0].FullName -Force
                [IO.Directory]::Delete($directory.FullName)
            } catch {
                # Retry locked backups at the next successful update.
            }
        }
    }
}
