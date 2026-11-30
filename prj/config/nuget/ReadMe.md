# Lab Mango Agent — NuGet / Chocolatey Packaging & Fleet Deployment

This folder contains the Chocolatey/NuGet package templates packed by
`tools/build/scripts/build_nuget.py` (invoked by `05_build.bat`, `06_rebuild.bat`,
`13_build_nuget.bat`, and `.github/workflows/release.yml`).

## Package Contents

- `labmango.nuspec` — Package metadata (version, release notes, tags, copyright).
- `tools/chocolateybeforemodify.ps1` — Stops the `LabMangoAgent` service and any running
  `LabMango.exe` processes prior to upgrade or uninstall so binaries are never file-locked.
- `tools/chocolateyinstall.ps1` — Verifies the bundled ZIP's SHA-256, replaces binaries
  cleanly, updates Machine `PATH`, installs the `labmango-agent` CLI shim, optionally enrolls
  unattended, runs `_internal\setup.bat`, persists `install_manifest.json`, and runs offline
  diagnostics.
- `tools/chocolateyuninstall.ps1` — Reads `install_manifest.json`, stops processes/service,
  runs `_internal\setup.bat uninstall --quiet`, removes shims/shortcuts/PATH/install dir, and
  preserves `%PROGRAMDATA%\LabMango\agent\` unless `/PurgeState` is passed.
- `tools/VERIFICATION.txt` — Embedded SHA-256 digest and Ed25519 signature verification steps.

## Fleet Installation Examples

### Standard desktop tray workstation (default)
```powershell
choco install labmango -y --source https://<artifactory>/artifactory/api/nuget/<repo>
```

### Headless Windows Service with unattended enrollment
```powershell
$env:LABMANGO_AGENT_GRANT = "eg_..."
choco install labmango -y `
  --source https://<artifactory>/artifactory/api/nuget/<repo> `
  --params "'/Mode:Service /Start /EnrollUrl:https://labmango.example/api/dept_a /AgentUid:<uuid>'"
Remove-Item Env:LABMANGO_AGENT_GRANT
labmango-agent doctor
```

### Custom install path, both tray + service, no desktop shortcut
```powershell
choco install labmango -y `
  --params "'/InstallPath:C:\LabTools\LabMango /Mode:Both /Start /NoDesktopShortcut'"
```

### In-place upgrade (preserves enrollment, outbox, install path, and mode)
```powershell
choco upgrade labmango -y
```

### Uninstall
```powershell
choco uninstall labmango -y                        # preserves enrolled identity/outbox
choco uninstall labmango -y --params "'/PurgeState'" # full machine decommission
```
