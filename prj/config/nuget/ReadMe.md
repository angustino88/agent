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
  unattended, runs `_internal\setup.bat`, records path and mode in `HKLM\SOFTWARE\LabMango\Agent`, and runs offline
  diagnostics.
- `tools/chocolateyuninstall.ps1` — Reads that registry key, stops processes/service,
  runs `_internal\setup.bat uninstall --quiet`, removes shims/shortcuts/PATH/install dir, and
  preserves `%PROGRAMDATA%\LabMango\agent\` and the service's own state folder unless `/PurgeState` is passed.
- `tools/VERIFICATION.txt` — Embedded SHA-256 digest and Ed25519 signature verification steps.

## Fleet Installation Examples

### Lab PC (default): desktop app and Windows service
Without `/Mode` a new install sets up both and starts the service; it waits until the computer is enrolled. Remote
commands need the service. An upgrade keeps the mode of the last install. Use `/Mode:Desktop` for the tray app alone.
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
The install warns when the service is enrolled but the desktop app got no key; run `labmango-agent service connect-app`
as administrator then.

### Custom install path, both tray + service, no desktop shortcut
Any folder of its own on a local disk works. The install creates it so that users can start the program but not change
it, in every mode. See `docs/build-deployment-guide.md`, 10.1, for the folders above it and for what is refused. To move
LabMango to another folder, uninstall it first.
```powershell
choco install labmango -y `
  --params "'/InstallPath:C:\pacman\LabMango /NoDesktopShortcut'"
```

### In-place upgrade (preserves enrollment, outbox, install path, and mode)
```powershell
choco upgrade labmango -y
```
Versions that kept `install_manifest.json` in ProgramData are not upgraded: uninstall them first with `/PurgeState`, then install and enroll
the computer with a new grant from the web app. The install stops if it finds such a version.

### Uninstall
```powershell
choco uninstall labmango -y                        # preserves enrolled identity/outbox
choco uninstall labmango -y --params "'/PurgeState'" # full machine decommission
```
