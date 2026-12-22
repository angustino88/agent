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

# What an earlier install recorded. Only administrators can write below HKLM\SOFTWARE; anyone can create files in
# ProgramData, so the install_manifest.json that earlier versions kept there is not read.
$registryPath = "HKLM:\SOFTWARE\$appName\Agent"
$recorded = Get-ItemProperty -Path $registryPath -ErrorAction SilentlyContinue
$system32 = [Environment]::GetFolderPath('System')

# A Windows tool that may have nothing to do. Through cmd, because in Windows PowerShell with 'Stop' a native program
# that writes to a redirected stderr ends the script.
function Invoke-Quietly([string]$Command) {
    & (Join-Path $system32 'cmd.exe') /d /c "$system32\$Command >nul 2>&1"
}

$pp = Get-PackageParameters
$installPath = if ($pp.InstallPath) {
    $pp.InstallPath.Trim().TrimEnd('\')
} elseif ($recorded -and $recorded.InstallPath) {
    [string]$recorded.InstallPath
} else {
    Join-Path $Env:ProgramFiles $appName
}
$installPath = [System.IO.Path]::GetFullPath($installPath).TrimEnd('\')
$isInstalledHere = Test-Path (Join-Path $installPath "$appName.exe")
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
if ($isInstalledHere -and (Test-Path $setupBat)) {
    Write-Host "Removing host startup configuration via setup.bat..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath (Join-Path $system32 'cmd.exe') `
        -ArgumentList "/c `"`"$setupBat`" uninstall --quiet`"" `
        -WorkingDirectory $installPath `
        -NoNewWindow -Wait -PassThru
    if ($proc.ExitCode -ne 0) {
        Write-Warning "setup.bat uninstall exited with code $($proc.ExitCode); continuing cleanup."
    }
} else {
    # Fallback cleanup if install dir was already partially removed
    if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
        Invoke-Quietly "sc.exe delete $serviceName"
    }
    Invoke-Quietly "schtasks.exe /delete /tn $appName /f"
    Remove-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run' -Name $appName -ErrorAction SilentlyContinue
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
# 5. Remove installed binaries & the recorded path
# ------------------------------
if ((Test-Path $installPath) -and -not $isInstalledHere) {
    Write-Warning "$installPath holds no $appName.exe; not removed. Remove it by hand if it belongs to $appDisplayName."
} elseif (Test-Path $installPath) {
    Write-Host "Removing install directory: $installPath" -ForegroundColor Yellow
    Remove-Item -Path $installPath -Recurse -Force
}

if (Test-Path $registryPath) {
    Remove-Item -Path $registryPath -Recurse -Force -ErrorAction SilentlyContinue
}

# ------------------------------
# 6. Agent state retention (preserve identity/outbox unless /PurgeState)
# ------------------------------
# Users can write to the folder in ProgramData, so it may be or hold a link to another place. It is first moved to a
# folder only administrators can open, so nobody can change it while it is deleted; "rd /s" removes links without
# following them. A link in place of the folder's parent is left alone.
$programDataDir = Join-Path $Env:ProgramData $appName
$agentStateDir = Join-Path $programDataDir 'agent'
function Remove-Tree([string]$Path) {
    & (Join-Path $system32 'cmd.exe') /d /c rd /s /q "`"$Path`""
}
if ($purgeState -and (Test-Path $agentStateDir)) {
    Write-Host "Purging agent state directory (/PurgeState): $agentStateDir" -ForegroundColor Yellow
    if ((Get-Item -Path $programDataDir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        Write-Warning "$programDataDir is a link; not purged. Check where it leads and remove it by hand."
    } else {
        $purgeDir = Join-Path $Env:ProgramFiles "${appName}_purge_$([Guid]::NewGuid().ToString('N'))"
        New-Item -Path $purgeDir -ItemType Directory | Out-Null
        Invoke-Quietly "icacls.exe `"$purgeDir`" /inheritance:r /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F"
        try {
            [System.IO.Directory]::Move($agentStateDir, (Join-Path $purgeDir 'agent'))
        } catch {
            Write-Warning "$agentStateDir could not be moved for deletion ($_); not purged. Remove it by hand."
        }
        Remove-Tree $purgeDir
    }
}
$desktopIdentityKey = "HKLM:\SOFTWARE\$appName\DesktopApp"
if ($purgeState -and (Test-Path $desktopIdentityKey)) {
    Remove-Item -Path $desktopIdentityKey -Recurse -Force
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
