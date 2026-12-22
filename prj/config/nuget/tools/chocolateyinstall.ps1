$ErrorActionPreference = 'Stop'

# ============================================================================
# {{APP_DISPLAY_NAME}} - Chocolatey Install / Upgrade Script (v{{VERSION}})
#
# Supported package parameters (--params "'/Key:Value ...'"):
#   /InstallPath:<dir>    Target directory (default: C:\Program Files\{{APP_NAME}})
#   /Mode:<mode>          Startup mode: Both (default) | Desktop | Service | None. An upgrade keeps the recorded one.
#   /Start                Start the Windows Service after install (always done when the default mode is used)
#   /NoDesktopShortcut    Do not create a Public Desktop shortcut
#   /NoStartMenuShortcut  Do not create a Start Menu shortcut
#   /NoSetup              Skip running _internal\setup.bat
#   /KeepExisting         Do not remove old files before extracting (not recommended)
#   /EnrollUrl:<url>      Optional unattended enrollment server URL
#   /AgentUid:<uuid>      Optional unattended enrollment agent UID
#   /Grant:<eg_...>       Optional one-time grant (prefer $env:LABMANGO_AGENT_GRANT)
#   /CaBundle:<path>      Optional custom CA bundle for enrollment
#   /AllowCustomPath      Do not lock the folder for the service (you made sure no user can write to it)
#   /Insecure             Allow http:// / skip TLS verification during enrollment
# ============================================================================

$packageName    = '{{PACKAGE_ID}}'
$appName        = '{{APP_NAME}}'
$appDisplayName = '{{APP_DISPLAY_NAME}}'
$serviceName    = '{{SERVICE_NAME}}'
$zipFileName    = '{{ZIP_NAME}}'
$expectedSha256 = '{{ZIP_SHA256}}'

# What an earlier install recorded. Only administrators can write below HKLM\SOFTWARE; anyone can create files in
# ProgramData, so the install_manifest.json that earlier versions kept there is not read.
$registryPath = "HKLM:\SOFTWARE\$appName\Agent"
$recorded = Get-ItemProperty -Path $registryPath -ErrorAction SilentlyContinue
$runKey = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run'
if (-not $recorded -and ((Get-Service -Name $serviceName -ErrorAction SilentlyContinue) -or (Get-ItemProperty -Path $runKey -ErrorAction SilentlyContinue).$appName)) {
    throw "An earlier version of $appDisplayName is set up on this computer. Uninstall it first: run '_internal\setup.bat uninstall' in its folder as administrator."
}

$system32 = [Environment]::GetFolderPath('System')

# The program has no console of its own, so PowerShell would neither wait for it nor get its exit code from "&".
function Invoke-Agent([string[]]$Arguments) {
    $quoted = $Arguments | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }
    $process = Start-Process -FilePath $exePath -ArgumentList $quoted -NoNewWindow -Wait -PassThru
    return $process.ExitCode
}

$pp = Get-PackageParameters

$installPath = if ($pp.InstallPath) {
    $pp.InstallPath.Trim().TrimEnd('\')
} elseif ($recorded -and $recorded.InstallPath) {
    [string]$recorded.InstallPath
} else {
    Join-Path $Env:ProgramFiles $appName
}

$mode = if ($pp.Mode) {
    $pp.Mode.Trim()
} elseif ($recorded -and $recorded.Mode) {
    [string]$recorded.Mode
} else {
    'Both'  # the service for remote commands and work without a user, the desktop app for everything with a window
}
$isDefaultMode = -not ($pp.Mode -or ($recorded -and $recorded.Mode))

$validModes = @('Desktop', 'Service', 'Both', 'None')
$matchedMode = $validModes | Where-Object { $_ -ieq $mode } | Select-Object -First 1
if (-not $matchedMode) {
    throw "Invalid /Mode '$mode'. Supported values: Desktop, Service, Both, None."
}
$mode = $matchedMode

# Any folder will do. The service runs its program as SYSTEM, so users may only read and start it there; outside
# Program Files the folder is locked before the files arrive, and "service install" checks the folders above it.
$installPath = [System.IO.Path]::GetFullPath($installPath).TrimEnd('\')
$protectedRoots = @($Env:ProgramFiles, ${Env:ProgramFiles(x86)}, $Env:ProgramW6432) | Where-Object { $_ }
$isProtected = [bool]($protectedRoots | Where-Object {
    $installPath.StartsWith($_.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)
})
$hasService = $mode -in @('Service', 'Both')
$isLockedHere = $hasService -and -not $isProtected -and -not [bool]$pp.AllowCustomPath
$wasOurs = $recorded -and ($recorded.InstallPath -ieq $installPath)

# A service that is not enrolled yet waits for it, so starting it early does no harm.
$startAfter          = [bool]$pp.Start -or $isDefaultMode
$createDesktopLink   = -not [bool]$pp.NoDesktopShortcut
$createStartMenuLink = -not [bool]$pp.NoStartMenuShortcut
$skipSetup           = [bool]$pp.NoSetup
$keepExisting        = [bool]$pp.KeepExisting

$toolsDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$zipPath  = Join-Path $toolsDir $zipFileName
$exePath  = Join-Path $installPath "$appName.exe"

Write-Host "Installing $appDisplayName v{{VERSION}} (mode=$mode, path=$installPath)..." -ForegroundColor Cyan

# ------------------------------
# 1. Verify bundled archive & SHA-256 integrity
# ------------------------------
if (-not (Test-Path $zipPath)) {
    throw "Bundled archive not found: $zipPath"
}

if ($expectedSha256 -and ($expectedSha256 -notmatch '^\{\{')) {
    # .NET, not Get-FileHash and Expand-Archive: those are missing when choco is started from PowerShell 7.
    $sha256 = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($zipPath)
    try { $actualSha256 = [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $stream.Dispose() }
    if ($actualSha256 -ne $expectedSha256.ToLowerInvariant()) {
        throw "SHA-256 mismatch for $zipFileName! Expected=$expectedSha256 Actual=$actualSha256"
    }
    Write-Host "Verified archive SHA-256: $actualSha256" -ForegroundColor DarkGray
}

# ------------------------------
# 2. Belt-and-suspenders: stop running service/process before replacing binaries
# ------------------------------
$svc = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
# "choco upgrade" has already stopped the service (chocolateybeforemodify.ps1), so its start type counts too.
$serviceWasRunning = ($svc -and ($svc.Status -eq 'Running' -or $svc.StartType -eq 'Automatic'))
if ($svc -and $svc.Status -ne 'Stopped') {
    Write-Host "Stopping running service '$serviceName' before file extraction..." -ForegroundColor Yellow
    Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(15)) } catch { }
}
$runningProcs = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
if ($runningProcs.Count -gt 0) {
    Write-Host "Stopping running '$appName' process(es)..." -ForegroundColor Yellow
    $runningProcs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}

# ------------------------------
# 3. Stage extraction & swap cleanly
# ------------------------------
# Below Program Files, not in TEMP: nobody can change the files between extracting and copying.
$stageDir = Join-Path $Env:ProgramFiles "${appName}_stage_$([Guid]::NewGuid().ToString('N').Substring(0,8))"
try {
    New-Item -Path $stageDir -ItemType Directory -Force | Out-Null
    Write-Host "Extracting $zipFileName..."
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $stageDir)

    if ((Test-Path $installPath) -and -not $keepExisting) {
        # The default folder and the recorded one are ours, also when an earlier copy was interrupted.
        $isOurs = $wasOurs -or ($installPath -ieq (Join-Path $Env:ProgramFiles $appName)) -or (Test-Path $exePath)
        if (-not $isOurs -and (Get-ChildItem -Path $installPath -Force | Select-Object -First 1)) {
            throw "$installPath holds other files and no $appName.exe; choose an empty folder."
        }
        Write-Host "Replacing existing installation in $installPath (preserving %PROGRAMDATA%\$appName\agent)..." -ForegroundColor Yellow
        # "rd" removes links in it without following them.
        & (Join-Path $system32 'cmd.exe') /d /c rd /s /q "`"$installPath`""
        if (Test-Path $installPath) { throw "$installPath could not be removed; close the programs that use it." }
    }
    New-Item -Path $installPath -ItemType Directory -Force | Out-Null
    if ($isLockedHere) {
        & (Join-Path $system32 'icacls.exe') $installPath /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "The rights on $installPath could not be set (icacls exit code $LASTEXITCODE)." }
    }
    Copy-Item -Path (Join-Path $stageDir '*') -Destination $installPath -Recurse -Force
} finally {
    if (Test-Path $stageDir) {
        Remove-Item -Path $stageDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path $exePath)) {
    throw "Installation incomplete: executable not found at $exePath"
}

# ------------------------------
# 4. System PATH + labmango-agent CLI shim
# ------------------------------
$machinePath = [Environment]::GetEnvironmentVariable('PATH', 'Machine')
$segments = @($machinePath -split ';' | Where-Object { $_ -and $_.Trim() -ne '' })
$normalizedTarget = $installPath.TrimEnd('\')
$alreadyOnPath = $segments | Where-Object { $_.TrimEnd('\') -ieq $normalizedTarget }
if (-not $alreadyOnPath) {
    Write-Host "Adding $installPath to Machine PATH..."
    Install-ChocolateyPath -PathToInstall $installPath -PathType 'Machine'
}

if (Get-Command Install-BinFile -ErrorAction SilentlyContinue) {
    Install-BinFile -Name 'labmango-agent' -Path $exePath
}

# ------------------------------
# 5. Machine-wide shortcuts
# ------------------------------
$startMenuPath = Join-Path $Env:ProgramData "Microsoft\Windows\Start Menu\Programs\$appDisplayName.lnk"
$publicDesktopPath = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) "$appDisplayName.lnk"

if ($createStartMenuLink) {
    Write-Host "Creating Start Menu shortcut: $startMenuPath"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($startMenuPath)
    $shortcut.TargetPath = $exePath
    $shortcut.WorkingDirectory = $installPath
    $shortcut.WindowStyle = 1
    $shortcut.Description = "$appDisplayName - Lab workstation management agent"
    $shortcut.Save()
}

if ($createDesktopLink) {
    Write-Host "Creating Public Desktop shortcut: $publicDesktopPath"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($publicDesktopPath)
    $shortcut.TargetPath = $exePath
    $shortcut.WorkingDirectory = $installPath
    $shortcut.WindowStyle = 1
    $shortcut.Description = "$appDisplayName - Lab workstation management agent"
    $shortcut.Save()
}

# ------------------------------
# Record path and mode for upgrades and uninstall, also of an install that stops in a later step
# ------------------------------
New-Item -Path $registryPath -Force | Out-Null
Set-ItemProperty -Path $registryPath -Name 'InstallPath' -Value $installPath
Set-ItemProperty -Path $registryPath -Name 'Mode' -Value $mode
Set-ItemProperty -Path $registryPath -Name 'Version' -Value '{{VERSION}}'

# ------------------------------
# 6. Optional unattended enrollment (never logs or persists grant)
# ------------------------------
if ($pp.EnrollUrl -and $pp.AgentUid) {
    $grantValue = if ($pp.Grant) { $pp.Grant } else { $Env:LABMANGO_AGENT_GRANT }
    if (-not $grantValue) {
        throw "Enrollment requested (/EnrollUrl and /AgentUid) but neither /Grant nor LABMANGO_AGENT_GRANT was provided."
    }
    Write-Host "Running unattended enrollment for agent $($pp.AgentUid)..." -ForegroundColor Cyan
    $enrollArgs = @('enroll', '--url', $pp.EnrollUrl, '--agent-uid', $pp.AgentUid, '--unattended')
    if ($pp.CaBundle) { $enrollArgs += @('--ca-bundle', $pp.CaBundle) }
    if ($pp.Insecure) { $enrollArgs += '--insecure' }

    $prevGrantEnv = $Env:LABMANGO_AGENT_GRANT
    try {
        $Env:LABMANGO_AGENT_GRANT = $grantValue
        $enrollRc = Invoke-Agent $enrollArgs
    } finally {
        $Env:LABMANGO_AGENT_GRANT = $prevGrantEnv
        $grantValue = $null
    }

    if ($enrollRc -eq 0) {
        Write-Host "Agent enrolled successfully." -ForegroundColor Green
    } elseif ($enrollRc -eq 6) {
        Write-Host "Already enrolled as agent $($pp.AgentUid); continuing." -ForegroundColor Yellow
    } elseif ($enrollRc -eq 7) {
        Write-Warning "The service is enrolled, but the desktop app is not connected yet. Run as administrator: labmango-agent service connect-app"
    } else {
        throw "Agent enrollment failed with exit code $enrollRc."
    }
}

# ------------------------------
# 7. Run bundled setup.bat according to /Mode
# ------------------------------
$setupBat = Join-Path $installPath '_internal\setup.bat'
if (-not $skipSetup -and ($mode -ine 'None') -and (Test-Path $setupBat)) {
    $shouldStart = $startAfter -or $serviceWasRunning
    $setupArgs = "install --mode $($mode.ToLowerInvariant()) --quiet"
    if ($shouldStart) { $setupArgs += ' --start' }
    if ([bool]$pp.AllowCustomPath) { $setupArgs += ' --allow-custom-path' }

    Write-Host "Configuring host startup via setup.bat ($setupArgs)..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath (Join-Path $system32 'cmd.exe') `
        -ArgumentList "/c `"`"$setupBat`" $setupArgs`"" `
        -WorkingDirectory $installPath `
        -NoNewWindow -Wait -PassThru
    if ($proc.ExitCode -ne 0) {
        throw "setup.bat failed with exit code $($proc.ExitCode)."
    }
} elseif ($mode -ieq 'None' -or $skipSetup) {
    Write-Host "Skipping host startup setup (Mode=$mode, NoSetup=$skipSetup)." -ForegroundColor Yellow
} else {
    Write-Warning "setup.bat not found at $setupBat; skipping host startup setup."
}

# ------------------------------
# 8. Non-fatal post-install preflight summary
# ------------------------------
try {
    Write-Host "Running offline diagnostics (labmango-agent doctor --offline)..." -ForegroundColor DarkGray
    $null = Invoke-Agent @('doctor', '--offline')
} catch {
    Write-Warning "Post-install doctor check could not run: $_"
}

Write-Host "$appDisplayName v{{VERSION}} installed successfully to $installPath." -ForegroundColor Green