# Agent architecture and conventions

The Lab Mango agent runs on lab workstations. It gates logins with a booking code or a
user OTP, times the session, reports live activity, remote sessions and USB devices to the
department backend, and keeps itself updated through the service gateway.

Planned: [bench device and license monitoring](design/bench-device-and-license-monitoring.md).

## Systems it talks to

| System | How | Owner in the agent |
|---|---|---|
| Department backend (lab-mango) | Signed agent API `/agent/...` with the enrolled identity | `BackendModel` |
| Service gateway | JWT login; configuration, OTP delivery, package updates | `GatewayModel` |
| Router / Nginx | Production `--url` is the public Nginx or Router address (development: the backend directly); it is stored in the identity at enrollment; requests are signed for `/agent/...` | — |
| Active Directory | User lookup at login (`pyad`) | `LoginCtrl` |
| Windows | Login/logout events, WMI (USB, hardware), RDP client info | controllers / `ComputerModel` |

## Source layout

```
src/
  main.py                 Qt app entry; routes `enroll | run | service | status | doctor | unenroll | version` to agent_cli
  agent_cli.py            Command line (no Qt): enrollment, headless daemon runner, OS service manager, diagnostics
  core/                   Qt-free logic, unit tested on any OS
    agent_api/            Signed backend client, enrollment, identity/key store, session-log outbox
    runtime/              Headless daemon runner, backoff/jitter, lockfile, runtime state, OS service backends, doctor, secret-redacting logging
    monitoring/           PnP devices, hardware IDs, the watch list and the snapshot reporter
    licensing/            License checks: configuration, safe probes, extraction, presets, results
    gateway/              Lab Mango endpoints of the service gateway
    otp/                  One-time password generation and delivery
  app/                    The desktop application (MVC on src/mvc)
    model/                State and external systems: BackendModel, GatewayModel, ComputerModel, config, logging
      types/              Domain types (enums and frozen dataclasses)
    view/                 Dialogs; widgets/ holds *Gui.py generated from widgets/ui/*.ui
    controller/<feature>/ One package per feature: <feature>_ctrl.py plus its helpers
  mvc/ utils/ service_gateway/ pkgman/   Shared packages: separate repositories, see "Shared packages" below
tools/                    Shared build and release scripts (separate repository)
tests/                    pytest: agent_api, runtime, monitoring, licensing, app types, shared clients, integration
```

## Shared packages

Every folder with its own `pyproject.toml` is a **separate repository** that several tools use, not just this agent.
In the upstream repository each one is a git submodule. In some checkouts (for example a GitHub mirror) they are
plain folders. The root `pyproject.toml` lists them as uv workspace members, and `uv.lock` holds one resolution for all.

| Folder | Package | What it provides |
|---|---|---|
| `src/mvc` | `mvc` | PySide6 MVC framework: controllers, models, views, router, event bus, lifecycle, tasks, threads |
| `src/utils` | `utils` | General utilities: config files, paths, system tray, fingerprinting, Excel and database helpers |
| `src/service_gateway` | `service_gateway` | Service gateway client and base service |
| `src/pkgman` | `pkgman` | Package versions, update download and install |
| `tools` | `tools` | Build, signing, packaging and release scripts |

What this means when you read, review or change this repository:

- **Unused here is not dead code.** Some framework modules are not imported by this agent, for example the
  plugin system, state machine, middleware, commands, service container and task runner. Other tools use them.
  Do not delete or "simplify" them from this repository.
- **Fix shared code in its own repository first**, then update the submodule here. A change made only in this
  checkout is lost at the next submodule update and does not reach the other tools. Keep agent-specific logic in
  `src/app` or `src/core`, never in a shared package.
- **Each package's own tests live in its repository.** The tests here cover how this agent uses the packages.
- **Dependency pins come from the packages.** After a submodule update, run `uv lock` and commit `uv.lock`. CI runs
  `uv lock --check`, because installs use `--frozen`, which trusts the lock as is.
- **Agent guides inside a package** (`src/mvc/AGENTS.md` and others) are for work inside that package.

Open points for the package repositories (they cannot be fixed from here):

- All packages are versioned `0.0.0`, so an app cannot state which framework release it was tested with.
  Tag releases and give each package a real version and changelog.
- `mvc` and `utils` pin `PySide6==6.12.0` exactly. That forces every tool onto one Qt release. Libraries usually
  declare a range (`PySide6>=6.11,<7`) and leave exact versions to each app's lock.
- `src/utils/AGENTS.md` says the package has no PySide6, but `utils/systray.py` imports it and `utils` depends on it.
- `utils` depends on `asammdf`, which pulls `zstd==1.5.7.3`. PyPI has yanked that release ("not thread safe").

### Features (controllers)

| Package | Controller | Responsibility |
|---|---|---|
| `login` | `LoginCtrl` | Login screen, booking check-in, OTP, OS login/logout events |
| `remote_session` | `RemoteSessionCtrl`, `SessionTimer` | Session from login to logout, countdown, booking follow-up, session logs |
| `activity` | `ActivityCtrl`, `ActivityMonitor` | Live activity status from cursor idle time; reports and local status log |
| `booking_update` | `BookingUpdateCtrl` | Extend or end the running booking |
| `monitoring` | `MonitoringCtrl`, `PnpDeviceCollector`, `LicenseCollector`, `StorageQuotaMonitor` | Expected devices by PnP ID (watch list from the policy), discovery on request; license checks and expiry warnings; local storage quota report |
| `device_scan` | `DeviceScanCtrl` | Expected devices and their state, live plug/unplug log with PnP instance paths, Push = discovery snapshot |
| `health_check`, `server_config`, `settings`, `app_info`, `app_update`, `log_check`, `systray`, `user_manual` | | Support dialogs and updates |

### Event bus

| Event / request | Payload | Emitted by → used by |
|---|---|---|
| `backend:connection` | Latest heartbeat result (`True`, `False`, or `None` while connecting) | `BackendModel` → workstation dashboard via `UiDispatcher` |
| `session:start` | `(LoginInfo, Booking or None)` | `LoginCtrl` → `RemoteSessionCtrl` |
| `session:started` | `RemoteSession` | `RemoteSessionCtrl` → `ActivityCtrl` |
| `session:end` | — | `LoginCtrl` → `RemoteSessionCtrl` |
| `session:ended` | — | `RemoteSessionCtrl` → `ActivityCtrl` |
| `booking_update:show` | — | session dialog → `BookingUpdateCtrl` |
| `booking:changed` | — | `BookingUpdateCtrl` → `RemoteSessionCtrl` (re-read booking) |
| `get:remote_session` | → `RemoteSession` or `None` | `RemoteSessionCtrl` |
| `get:inactive_seconds` | → `float` | `ActivityCtrl` |
| `get:device_collector` | → `PnpDeviceCollector` | `MonitoringCtrl` |
| `devices:discover` | — | Device Scan dialog → `MonitoringCtrl` (one discovery snapshot) |
| `get:licenses` | → `list[LicenseObservation]` | `MonitoringCtrl` |
| `get:license_checks` | → `list[CheckState]` | `MonitoringCtrl` |

## Glossary (agent term → backend term)

| Agent | Backend | Notes |
|---|---|---|
| `ActivityStatus` (`offline, free, active, inactive`) | `ComputingActivityStatus` | Live activity; separate from booking status. The backend adds `maintaining` from Downtime; the agent never reports it |
| `BookingStatus` (`reserved, in_progress, completed, cancelled, expired`) | `BookingStatus` | |
| `Booking.booking_code`, `booked_for`, `starts_at`, `ends_at` | same names in `/agent/bookings/actions/*` | |
| `RemoteSession` | remote session (`AgentSessionLogReport`) | One login, login → logout |
| `remote_user_display_name`, `remote_computer`, `remote_ip` | same names in activity reports | Session logs call the client host `remote_host` |
| agent UID, agent identity | `AgentIdentity.agent_uid` | Not a credential; the Ed25519 key is |
| `ObservedDevice`, collector, snapshot | `DeviceObservation`, `collector_key`, `is_complete` | Collectors `pnp` (watch list) and `discovery` |
| PnP ID, hardware ID | `EquipmentHardwareId` (`pnp_id`, `vector_device`) | Registered on the unit by a coordinator; `Equipment.serial_number` is a label only |
| watch list | `expected_devices` in the monitoring policy (`ExpectedDevice`) | |
| computer name | Windows host name | The old term "SKU" is no longer used by the agent |
| web app (`frontend_url`) | Lab Mango frontend | |

## Conventions

- **Files and packages** are `snake_case`; one class per controller file named after the package
  (`remote_session/remote_session_ctrl.py` → `RemoteSessionCtrl`). Generated widget modules keep the
  build tools' `PascalCaseGui.py` names and are never edited by hand (except retranslated labels
  kept in sync with the `.ui` file).
- **Classes** `PascalCase` with role suffixes: `*Ctrl`, `*View`, `*Model`, `*Monitor` (polls state),
  `*Collector` (gathers and reports), `*Timer`.
- **Domain types** live in `app/model/types/`: enums subclass `str, Enum` with backend values;
  data classes are frozen. Times are naive local time inside the app and timezone-aware ISO 8601
  on the wire.
- **Backend calls** go through `BackendModel` only; controllers never build URLs. Writes that must
  not be lost (session logs, observations) are persisted before sending and retried idempotently.
- **Core vs app**: `src/core` has no Qt or Windows imports, so it is unit tested on CI; Windows and
  Qt specifics stay in `src/app`.
- **Shared packages** (`mvc`, `utils`, `service_gateway`, `pkgman`, `tools`) stay generic and
  backward compatible; app-specific code goes in `src/app` or `src/core`.
- **Logging** uses `[Area] message` prefixes (`[Backend]`, `[RemoteSession]`, `[USB]`, ...); grants,
  keys, OTPs and tokens are never logged.
- **Formatting**: ruff (`line-length = 120`) for `src/core`, `src/agent_cli.py` and `tests`.

## Persisted data

| Path (Windows) | Content | Compatibility |
|---|---|---|
| `%PROGRAMDATA%\LabMango\agent\identity.json` | Agent UID, server URL, backend key, key store tier | Written by `enroll` |
| Credential Manager `labmango_agent` / `keys\` | Ed25519 private key | Never leaves the computer |
| `%PROGRAMDATA%\LabMango\agent\session_log_outbox.json` | Session logs not yet acknowledged | |
| `%PROGRAMDATA%\LabMango\agent\observations_pnp.json`, `observations_discovery.json` | Last sequence and the pending observation batch per collector | |
| `%LOCALAPPDATA%\LabMango\settings\app_settings.yml` | Web app URL, TLS, AD, admins, safe mode | Older files stay valid |
| `%LOCALAPPDATA%\LabMango\logs\logs.db` | Local session and status log (SQLite) | Column names kept from earlier versions |
