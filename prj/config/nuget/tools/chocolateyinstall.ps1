$ErrorActionPreference = 'Stop'

# ============================================================================
# {{APP_DISPLAY_NAME}} — Chocolatey Install / Upgrade Script (v{{VERSION}})
#
# Supported package parameters (--params "'/Key:Value ...'"):
#   /InstallPath:<dir>    Target directory (default: C:\Program Files\{{APP_NAME}})
#   /Mode:<mode>          Startup mode: Desktop (default) | Service | Both | None
#   /Start                Start the Windows Service after install (Service/Both)
#   /NoDesktopShortcut    Do not create a Public Desktop shortcut
#   /NoStartMenuShortcut  Do not create a Start Menu shortcut
#   /NoSetup              Skip running _internal\setup.bat
#   /KeepExisting         Do not remove old files before extracting (not recommended)
#   /EnrollUrl:<url>      Optional unattended enrollment server URL
#   /AgentUid:<uuid>      Optional unattended enrollment agent UID
#   /Grant:<eg_...>       Optional one-time grant (prefer $env:LABMANGO_AGENT_GRANT)
#   /CaBundle:<path>      Optional custom CA bundle for enrollment
#   /AllowCustomServicePath  Accept a Service install outside Program Files (the folder must not be user-writable)
#   /Insecure             Allow http:// / skip TLS verification during enrollment
# ============================================================================

$packageName    = '{{PACKAGE_ID}}'
$appName        = '{{APP_NAME}}'
$appDisplayName = '{{APP_DISPLAY_NAME}}'
$serviceName    = '{{SERVICE_NAME}}'
$zipFileName    = '{{ZIP_NAME}}'
$expectedSha256 = '{{ZIP_SHA256}}'

$programDataDir = Join-Path $Env:ProgramData $appName
$manifestPath   = Join-Path $programDataDir 'install_manifest.json'

# Load previous install manifest if upgrading so custom InstallPath/Mode persist
$prevManifest = $null
if (Test-Path $manifestPath) {
    try {
        $prevManifest = Get-Content -Path $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Warning "Could not parse previous install manifest at ${manifestPath}: $_"
    }
}

$pp = Get-PackageParameters

$installPath = if ($pp.InstallPath) {
    $pp.InstallPath.Trim().TrimEnd('\')
} elseif ($prevManifest -and $prevManifest.installPath) {
    [string]$prevManifest.installPath
} else {
    Join-Path $Env:ProgramFiles $appName
}

$mode = if ($pp.Mode) {
    $pp.Mode.Trim()
} elseif ($prevManifest -and $prevManifest.mode) {
    [string]$prevManifest.mode
} else {
    'Desktop'
}

$validModes = @('Desktop', 'Service', 'Both', 'None')
$matchedMode = $validModes | Where-Object { $_ -ieq $mode } | Select-Object -First 1
if (-not $matchedMode) {
    throw "Invalid /Mode '$mode'. Supported values: Desktop, Service, Both, None."
}
$mode = $matchedMode

# The service runs this folder's program as SYSTEM. Users cannot write below Program Files; anywhere else (also a
# path remembered in the manifest) the administrator has to vouch for it.
if ($mode -ieq 'Service' -or $mode -ieq 'Both') {
    $fullInstallPath = [System.IO.Path]::GetFullPath($installPath)
    $protectedRoots = @($Env:ProgramFiles, ${Env:ProgramFiles(x86)}, $Env:ProgramW6432) | Where-Object { $_ }
    $isProtected = $protectedRoots | Where-Object {
        $fullInstallPath.StartsWith($_.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)
    }
    if (-not $isProtected -and -not [bool]$pp.AllowCustomServicePath) {
        throw "Refusing to install the service in ${fullInstallPath}: only Program Files is protected from users. Use the default path, or pass /AllowCustomServicePath if no user can write there."
    }
}

$startAfter          = [bool]$pp.Start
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
    $actualSha256 = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualSha256 -ne $expectedSha256.ToLowerInvariant()) {
        throw "SHA-256 mismatch for $zipFileName! Expected=$expectedSha256 Actual=$actualSha256"
    }
    Write-Host "Verified archive SHA-256: $actualSha256" -ForegroundColor DarkGray
}

# ------------------------------
# 2. Belt-and-suspenders: stop running service/process before replacing binaries
# ------------------------------
$svc = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
$serviceWasRunning = ($svc -and $svc.Status -eq 'Running')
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
$stageDir = Join-Path ([System.IO.Path]::GetTempPath()) "${appName}_stage_$([Guid]::NewGuid().ToString('N').Substring(0,8))"
try {
    New-Item -Path $stageDir -ItemType Directory -Force | Out-Null
    Write-Host "Extracting $zipFileName..."
    Expand-Archive -Path $zipPath -DestinationPath $stageDir -Force

    if ((Test-Path $installPath) -and -not $keepExisting) {
        Write-Host "Replacing existing installation in $installPath (preserving %PROGRAMDATA%\$appName\agent)..." -ForegroundColor Yellow
        Remove-Item -Path $installPath -Recurse -Force
    }
    New-Item -Path $installPath -ItemType Directory -Force | Out-Null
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
    $shortcut.Description = "$appDisplayName — Lab workstation management agent"
    $shortcut.Save()
}

if ($createDesktopLink) {
    Write-Host "Creating Public Desktop shortcut: $publicDesktopPath"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($publicDesktopPath)
    $shortcut.TargetPath = $exePath
    $shortcut.WorkingDirectory = $installPath
    $shortcut.WindowStyle = 1
    $shortcut.Description = "$appDisplayName — Lab workstation management agent"
    $shortcut.Save()
}

# ------------------------------
# 6. Optional unattended enrollment (never logs or persists grant)
# ------------------------------
# A computer enrolled before the service had its own folder keeps its identity: the service adopts it from the
# server given here (exit code 4: the service is already enrolled).
$serviceEnrolled = $false
if ($pp.EnrollUrl -and -not $pp.Insecure -and ($mode -ieq 'Service' -or $mode -ieq 'Both')) {
    $adoptArgs = @('service', 'adopt', '--url', $pp.EnrollUrl)
    if ($pp.AgentUid) { $adoptArgs += @('--agent-uid', $pp.AgentUid) }
    if ($pp.CaBundle) { $adoptArgs += @('--ca-bundle', $pp.CaBundle) }
    & $exePath @adoptArgs
    $serviceEnrolled = ($LASTEXITCODE -eq 0) -or ($LASTEXITCODE -eq 4)
}
if (-not $serviceEnrolled -and $pp.EnrollUrl -and $pp.AgentUid) {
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
        & $exePath @enrollArgs
        $enrollRc = $LASTEXITCODE
    } finally {
        $Env:LABMANGO_AGENT_GRANT = $prevGrantEnv
        $grantValue = $null
    }

    if ($enrollRc -eq 0) {
        Write-Host "Agent enrolled successfully." -ForegroundColor Green
    } elseif ($enrollRc -eq 4) {
        Write-Host "Agent is already enrolled (exit code 4); continuing." -ForegroundColor Yellow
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

    Write-Host "Configuring host startup via setup.bat ($setupArgs)..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath 'cmd.exe' `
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
# 8. Persist non-secret install manifest (used by upgrades and uninstall)
# ------------------------------
New-Item -Path $programDataDir -ItemType Directory -Force | Out-Null
$manifest = [ordered]@{
    packageId       = $packageName
    appName         = $appName
    appDisplayName  = $appDisplayName
    version         = '{{VERSION}}'
    serviceName     = $serviceName
    installPath     = $installPath
    mode            = $mode
    startMenuLink   = if ($createStartMenuLink) { $startMenuPath } else { $null }
    desktopLink     = if ($createDesktopLink) { $publicDesktopPath } else { $null }
    installedAtUtc  = (Get-Date).ToUniversalTime().ToString('o')
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -Path $manifestPath -Encoding UTF8

# ------------------------------
# 9. Non-fatal post-install preflight summary
# ------------------------------
try {
    Write-Host "Running offline diagnostics (labmango-agent doctor --offline)..." -ForegroundColor DarkGray
    & $exePath doctor --offline | Out-Host
} catch {
    Write-Warning "Post-install doctor check could not run: $_"
}

Write-Host "$appDisplayName v{{VERSION}} installed successfully to $installPath." -ForegroundColor Green