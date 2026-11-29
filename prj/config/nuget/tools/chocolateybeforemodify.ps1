$ErrorActionPreference = 'Stop'

# ============================================================================
# {{APP_DISPLAY_NAME}} — Chocolatey BeforeModify Hook
# Runs automatically before `choco upgrade` and `choco uninstall`.
# Stops the Windows Service and any running desktop processes so binaries
# under the install folder are unlocked for clean upgrade or removal.
# Machine identity & outbox under %PROGRAMDATA%\{{APP_NAME}}\agent are preserved.
# ============================================================================

$appName     = '{{APP_NAME}}'
$serviceName = '{{SERVICE_NAME}}'

Write-Host "[BeforeModify] Preparing $appName for upgrade or uninstall..." -ForegroundColor Cyan

# 1. Stop Windows Service cleanly if installed and running
try {
    $svc = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
    if ($svc -and $svc.Status -ne 'Stopped') {
        Write-Host "[BeforeModify] Stopping Windows Service '$serviceName'..." -ForegroundColor Yellow
        Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue
        $svc.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(15))
        Write-Host "[BeforeModify] Service '$serviceName' stopped." -ForegroundColor Green
    }
} catch {
    Write-Warning "[BeforeModify] Service '$serviceName' did not stop cleanly within timeout: $_"
}

# 2. Gracefully close running desktop agent processes, then force-stop if needed
$procs = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
if ($procs.Count -gt 0) {
    Write-Host "[BeforeModify] Stopping $($procs.Count) running '$appName' process(es)..." -ForegroundColor Yellow
    foreach ($p in $procs) {
        try { $null = $p.CloseMainWindow() } catch { }
    }
    $deadline = (Get-Date).AddSeconds(5)
    while ((Get-Date) -lt $deadline) {
        $remaining = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
        if ($remaining.Count -eq 0) { break }
        Start-Sleep -Milliseconds 250
    }
    $remaining = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)
    if ($remaining.Count -gt 0) {
        Write-Host "[BeforeModify] Force-stopping remaining '$appName' process(es)..." -ForegroundColor Yellow
        $remaining | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
    }
}

Write-Host "[BeforeModify] Ready." -ForegroundColor Green
