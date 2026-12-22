$ErrorActionPreference = 'Stop'

# ============================================================================
# {{APP_DISPLAY_NAME}} - Chocolatey Uninstall Script
#
# Supported package parameters (--params "'/Key ...'"):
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
function Test-Quietly([string]$Command) {
    Invoke-Quietly $Command
    return $LASTEXITCODE -eq 0
}

$pp = Get-PackageParameters
$installPath = if ($recorded -and $recorded.InstallPath) {
    [string]$recorded.InstallPath
} else {
    Join-Path $Env:ProgramFiles $appName
}
$installPath = [System.IO.Path]::GetFullPath($installPath).TrimEnd('\')
$isInstalledHere = Test-Path -LiteralPath (Join-Path $installPath "$appName.exe")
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
if ($svc) { $svc.Dispose() }  # Windows keeps a deleted service as long as somebody holds it
$procs = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
if ($procs.Count -gt 0) {
    Write-Host "Stopping running '$appName' process(es)..." -ForegroundColor Yellow
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}

# ------------------------------
# 2. Remove the Windows service, the scheduled task and the startup entries
# ------------------------------
# With Windows' own tools: nothing in the program folder is needed, so nothing in it is run.
Invoke-Quietly "sc.exe delete $serviceName"
Invoke-Quietly "schtasks.exe /delete /tn $appName /f"
foreach ($hive in 'HKLM', 'HKCU') {
    Remove-ItemProperty -Path "${hive}:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run" -Name $appName -ErrorAction SilentlyContinue
}
# While one of them is left, the program folder must stay: a user could create it again, with another program for the
# service to run as SYSTEM.
$deadline = (Get-Date).AddSeconds(15)
while ((Test-Quietly "sc.exe query $serviceName") -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
$left = @()
if (Test-Quietly "sc.exe query $serviceName") { $left += "the service $serviceName" }
if (Test-Quietly "schtasks.exe /query /tn $appName") { $left += "the scheduled task $appName" }
if (Test-Quietly "reg.exe query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run /v $appName") { $left += "the startup entry $appName" }
if ($left.Count -gt 0) {
    throw "Windows did not remove $($left -join ', '), so the program in $installPath was kept. Close the Services and Task Scheduler windows, or restart the computer, and uninstall again."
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
# Only the program's own files, and the folder if nothing else is in it.
if (Test-Path -LiteralPath $installPath) {
    Write-Host "Removing the program from $installPath" -ForegroundColor Yellow
    if ($isInstalledHere -or $recorded) {
        Get-ChildItem -LiteralPath $installPath -Force |
            Where-Object { $_.Name -ieq "$appName.exe" -or $_.Name -ieq '_internal' -or $_.Name -ilike "$appName.bak*" } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }
    }
    if (Get-ChildItem -LiteralPath $installPath -Force | Select-Object -First 1) {
        Write-Warning "$installPath holds other files; it was not removed."
    } else {
        Remove-Item -LiteralPath $installPath -Force
    }
}

if (Test-Path $registryPath) {
    Remove-Item -Path $registryPath -Recurse -Force -ErrorAction SilentlyContinue
}

# ------------------------------
# 6. Agent state retention (preserve identity/outbox unless /PurgeState)
# ------------------------------
# Users can write to the folder in ProgramData, so it may be or hold a link to another place. It is first moved to a
# folder only administrators can open, where it gets the rights of that folder, because a moved folder keeps its own;
# "rd /s" removes links without following them. A link in place of the folder's parent is left alone.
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
            $movedDir = Join-Path $purgeDir 'agent'
            [System.IO.Directory]::Move($agentStateDir, $movedDir)
            if (-not ((Get-Item -LiteralPath $movedDir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                # /L: a link itself, not what it leads to.
                Invoke-Quietly "icacls.exe `"$movedDir`" /setowner *S-1-5-32-544 /T /C /L /Q"
                Invoke-Quietly "icacls.exe `"$movedDir`" /reset /T /C /L /Q"
            }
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
