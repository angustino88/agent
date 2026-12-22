$ErrorActionPreference = 'Stop'

# ============================================================================
# {{APP_DISPLAY_NAME}} — Chocolatey Uninstall Script
#
# Supported package parameters (--params "'/Key ...'"):
#   /InstallPath:<dir>  Override detected install path
#   /PurgeState         Also delete machine identity & outbox under %PROGRAMDATA%\{{APP_NAME}}\agent
# ============================================================================

$packageName    = '{{PACKAGE_ID}}'
$appName        = '{{APP_NAME}}'
$appDisplayName = '{{APP_DISPLAY_NAME}}'
$serviceName    = '{{SERVICE_NAME}}'

$programDataDir = Join-Path $Env:ProgramData $appName
$manifestPath   = Join-Path $programDataDir 'install_manifest.json'

$manifest = $null
if (Test-Path $manifestPath) {
    try {
        $manifest = Get-Content -Path $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Warning "Could not read install manifest at ${manifestPath}: $_"
    }
}

$pp = Get-PackageParameters
$installPath = if ($pp.InstallPath) {
    $pp.InstallPath.Trim().TrimEnd('\')
} elseif ($manifest -and $manifest.installPath) {
    [string]$manifest.installPath
} else {
    Join-Path $Env:ProgramFiles $appName
}
$purgeState = [bool]$pp.PurgeState

Write-Host "Uninstalling $appDisplayName from $installPath..." -ForegroundColor Cyan

# ------------------------------
# 1. Stop service & running processes (idempotent)
# ------------------------------
$svc = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if ($svc -and $svc.Status -ne 'Stopped') {
    Write-Host "Stopping Windows Service '$serviceName'..." -ForegroundColor Yellow
    Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(15)) } catch { }
}
$procs = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
if ($procs.Count -gt 0) {
    Write-Host "Stopping running '$appName' process(es)..." -ForegroundColor Yellow
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}

# ------------------------------
# 2. Remove scheduled task, registry startup & Windows Service via setup.bat
# ------------------------------
$setupBat = Join-Path $installPath '_internal\setup.bat'
if (Test-Path $setupBat) {
    Write-Host "Removing host startup configuration via setup.bat..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath 'cmd.exe' `
        -ArgumentList "/c `"`"$setupBat`" uninstall --quiet`"" `
        -WorkingDirectory $installPath `
        -NoNewWindow -Wait -PassThru
    if ($proc.ExitCode -ne 0) {
        Write-Warning "setup.bat uninstall exited with code $($proc.ExitCode); continuing cleanup."
    }
} else {
    # Fallback cleanup if install dir was already partially removed
    if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
        & sc.exe delete $serviceName | Out-Null
    }
    & schtasks /delete /tn $appName /f 2>$null | Out-Null
}

# ------------------------------
# 3. Remove Chocolatey CLI shim & shortcuts
# ------------------------------
if (Get-Command Uninstall-BinFile -ErrorAction SilentlyContinue) {
    try { Uninstall-BinFile -Name 'labmango-agent' } catch { }
}

$shortcuts = @(
    (Join-Path $Env:ProgramData "Microsoft\Windows\Start Menu\Programs\$appDisplayName.lnk"),
    (Join-Path $Env:ProgramData "Microsoft\Windows\Start Menu\Programs\$appName.lnk"),
    (Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) "$appDisplayName.lnk"),
    (Join-Path ([Environment]::GetFolderPath('Desktop')) "$appDisplayName.lnk"),
    (Join-Path ([Environment]::GetFolderPath('Desktop')) "$appName.lnk")
)
if ($manifest) {
    if ($manifest.startMenuLink) { $shortcuts += [string]$manifest.startMenuLink }
    if ($manifest.desktopLink)   { $shortcuts += [string]$manifest.desktopLink }
}
foreach ($link in ($shortcuts | Where-Object { $_ } | Select-Object -Unique)) {
    if (Test-Path $link) {
        Write-Host "Removing shortcut: $link" -ForegroundColor Yellow
        Remove-Item -Path $link -Force -ErrorAction SilentlyContinue
    }
}

# ------------------------------
# 4. Remove exact Machine PATH entry
# ------------------------------
$machinePath = [Environment]::GetEnvironmentVariable('PATH', 'Machine')
if ($machinePath) {
    $normalizedTarget = $installPath.TrimEnd('\')
    $parts = @($machinePath -split ';' | Where-Object {
        $_ -and ($_.Trim() -ne '') -and ($_.TrimEnd('\') -ine $normalizedTarget)
    })
    $newPath = ($parts -join ';')
    if ($newPath -ne $machinePath) {
        Write-Host "Removing $installPath from Machine PATH..." -ForegroundColor Yellow
        [Environment]::SetEnvironmentVariable('PATH', $newPath, 'Machine')
    }
}

# ------------------------------
# 5. Remove installed binaries & install manifest
# ------------------------------
if (Test-Path $installPath) {
    Write-Host "Removing install directory: $installPath" -ForegroundColor Yellow
    Remove-Item -Path $installPath -Recurse -Force
}

if (Test-Path $manifestPath) {
    Remove-Item -Path $manifestPath -Force -ErrorAction SilentlyContinue
}

# ------------------------------
# 6. Agent state retention (preserve identity/outbox unless /PurgeState)
# ------------------------------
$agentStateDir = Join-Path $programDataDir 'agent'
if ($purgeState -and (Test-Path $agentStateDir)) {
    Write-Host "Purging agent state directory (/PurgeState): $agentStateDir" -ForegroundColor Yellow
    Remove-Item -Path $agentStateDir -Recurse -Force
}
$serviceStateDir = Join-Path $Env:SystemRoot "System32\config\systemprofile\AppData\Local\$appName\agent"
if ($purgeState -and (Test-Path $serviceStateDir)) {
    Write-Host "Purging service state directory (/PurgeState): $serviceStateDir" -ForegroundColor Yellow
    Remove-Item -Path $serviceStateDir -Recurse -Force
}
if (-not $purgeState -and ((Test-Path $agentStateDir) -or (Test-Path $serviceStateDir))) {
    Write-Host "Preserved enrolled agent identity & outbox at $agentStateDir and $serviceStateDir (pass /PurgeState to remove)." -ForegroundColor DarkGray
}

Write-Host "$appDisplayName uninstalled successfully." -ForegroundColor Green
