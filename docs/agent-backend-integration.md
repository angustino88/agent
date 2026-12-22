# Agent ↔ Backend Integration (signed agent API)

Status: implemented for every agent route the backend serves today.
Contract source: lab-mango `openapi/agents.yml`, `core/agents/` and `docs/agent-platform/`.

The backend no longer serves the legacy agent routes (`/api/labs/lab-status/sku/...`,
`/api/labs/lab-sessions/log`, `/api/labs/lab-bookings/code/...`, `/api/labs/lab-computers/...`,
`/api/labs/lab-monitoring`, `/api/labs/analytics/storage-quota`, `/api/labs/lab-audit/...`) and no
longer accepts a shared API key for agents. Each computer now enrolls once and signs every request
with its own Ed25519 key.

## Enrollment (once per computer)

An operator creates the agent in Lab Mango (computing inventory → Agent → Set up) and gets an
agent UID and a one-time grant (`eg_…`, at most 60 minutes). On the computer, as the account
that runs the agent:

```
LabMango enroll --url <server-url> --agent-uid <uuid> [--grant eg_...] [--unattended]
LabMango status [--json]
LabMango unenroll [--yes]
```

From source: `python src/main.py enroll ...` or `python src/agent_cli.py enroll ...`.
The grant can also come from `LABMANGO_AGENT_GRANT` or a hidden prompt; it is never written to
disk or logs. Exit codes follow lab-mango `docs/agent-platform/agent-cli.md`
(0 ok, 2 grant, 3 proof, 4 conflict or enrolled as another agent, 5 unreachable, 6 already enrolled as this agent, 7 the service is enrolled but the desktop app is not connected).
`--ca-bundle` sets a custom CA; `--insecure` allows `http://` and skips TLS checks (testing only).

State lives in `%PROGRAMDATA%\LabMango\agent\` (override with `LABMANGO_AGENT_HOME`):
`identity.json` (agent UID, server URL and backend key, no secrets) and the private key in the Windows
Credential Manager via `keyring` (`os_keystore`); a `keys\` file is the `software` fallback.
The Windows service has its own folder; see "The service's own folder" below.
Enrolled as administrator, the app gets a key of its own in the registry (`HKLM\SOFTWARE\LabMango\DesktopApp`): every
user of the computer can read it, only administrators can change it. An identity in the shared folder is then ignored.
Enrolled by a normal user, the key is in that user's Credential Manager and only their app can use it.

## TLS

Off by default because the gateway does not have a certificate yet. One switch in the per-user
`app_settings.yml` turns it on for the gateway, the legacy client and the agent API together:

```yaml
tls:
  verify: true          # check certificates
  ca_bundle: ""         # optional path to an internal CA bundle
```

With `verify: true` the gateway client also stops falling back to plain HTTP. The command line
does not read this file: `enroll` refuses `http://` URLs and checks certificates unless
`--insecure` is given, and `--ca-bundle` points it at an internal CA.

## Request signing

`X-Agent-Id`, `X-Agent-Timestamp` (unix seconds, ±300 s), `X-Agent-Nonce` (16 random bytes,
single use) and `X-Agent-Signature`: Ed25519 over the NUL-joined
`labmango-agent-request-v1, backend_key, agent_uid, METHOD, path, timestamp, nonce, sha256_hex(body)`.
The signed path is the backend path (`/agent/...`); a proxy must forward it unchanged (or strip only a
prefix that is part of the enrolled URL).

**Server URL.** The setup dialog in the web app shows it in the enroll command:

| Environment | `--url` | |
|---|---|---|
| Production | The public Nginx or Router address (`VITE_AGENT_URL` in the web app) | The application server is never exposed; only Nginx/Router is reachable from lab computers |
| Development | The backend directly (`VITE_API_URL`), with `--insecure` for `http://` | |

The URL is not a secret: every request is signed with the computer's own key and enrollment needs a
one-time grant. The agent holds no backend API key and no production backend address in its settings.
The proxy must pass the path, the body and the `X-Agent-*`, `Idempotency-Key` and `If-None-Match`
headers unchanged (requests are signed over the body hash) and allow bodies of at least 256 KiB.
Redirects are never followed. Implementation: `src/core/agent_api/signing.py`, `client.py`.

## Feature mapping

| Agent feature | Before | Now (owner) |
|---|---|---|
| Liveness & version | — | `POST /agent/heartbeat` every 60 s with `agent_version` (`BackendModel.send_heartbeat`, `AgentRunner`) |
| Computing profile (OS, IP, disks, system info) | `PUT /api/labs/lab-computers/...` | `PATCH /agent/equipment/computing-profile` on startup, change, and every 30 min (checked every 5 min; `ComputingProfileReporter`, `MonitoringCtrl`, `AgentRunner`) |
| Live activity | `PUT /api/labs/lab-status/sku/{sku}` | `PATCH /agent/equipment/activity` on change and every 5 min (`ActivityCtrl`, `AgentRunner`); reports `offline` on clean shutdown |
| Storage quota | `POST /api/labs/analytics/storage-quota` | Local `quota_report.json` + `POST /agent/storage-quotas` when supported (`StorageQuotaMonitor`, `BackendModel`) |
| Remote session log | `POST /api/labs/lab-sessions/log` | `POST /agent/session-logs` through a bounded on-disk outbox, retried with the same `event_key` (`RemoteSessionCtrl`) |
| Booking login | `GET /api/labs/lab-bookings/code/{code}` + local checks | `validate` (read-only) → AD lookup → `check-in`, booking becomes `in_progress` (`LoginCtrl`) |
| Operator screens | admin list from `/api/user-groups` | `POST /agent/users/actions/check-access` at login, cached 5 min; `login.admin_usernames` only when the backend cannot answer (`LoginCtrl._is_admin`, `BackendModel.lab_operator_status`) |
| Booking follow-up | same GET every 5 min | `validate`; not eligible means the booking ended (`SessionTimer`) |
| Extend booking | `PATCH /api/labs/lab-bookings/{id}` | `POST /agent/bookings/actions/extend` with readable refusal reasons (`BookingUpdateCtrl`) |
| End booking | `PATCH ... status=done` | `POST /agent/bookings/actions/complete` |
| Monitored devices | filter list from `/api/labs/lab-computers`, events to `/api/labs/lab-monitoring` | the policy's `expected_devices` (watch list, registered PnP IDs) → only those devices, as complete snapshots to `POST /agent/device-observations/actions/report` with `hardware_ids`; the backend matches registered IDs (`PnpDeviceCollector`, `DeviceObservationReporter`, `AgentRunner`) |
| Monitoring policy | — | `GET /agent/monitoring-policy` every 2 min with ETag (`MonitoringCtrl`, `AgentRunner`) |
| License checks | — | `GET /agent/license-checks` with ETag, then each due run persisted in `license_report_outbox.json` and sent to `POST /agent/license-checks/{key}/actions/report` (`LicenseCollector`, `BackendModel`, `AgentRunner`); the backend matches by license serial and updates expiry and version |
| Backend available | `GET <backend root>` | `GET /agent/info` |
| Remote restart | — | heartbeat `pending_commands` → `POST /agent/commands/actions/claim` → verify → `POST /agent/commands/{id}/actions/report` (`CommandExecutor`, `AgentRunner`; Windows service only, capability `commands_v1`) |

The backend decides booking eligibility (approval, this computer's bench, time window). A backend
with the `booking_refusal_reasons` capability says why it refuses a code (`refusal.code`:
`not_found`, `computer_not_placed`, `wrong_computer`, `pending_approval`, `rejected`, `cancelled`,
`completed`, `expired`, `not_started`, `check_in_window_closed`, `ended`); the login screen shows a
matching hint (`BOOKING_REFUSAL_HINTS`), with the start time for `not_started`. Older backends send no
reason and the screen keeps the generic message. Bookings are identified by code only.

**Operator screens** (update check, Settings, Server config, Device monitor, Log check, Health check)
follow the person's Lab Mango role: lab coordinators and administrators get them. The agent asks
`POST /agent/users/actions/check-access` (capability `user_access`) at login and caches the answer for
5 minutes. The local `login.admin_usernames` list decides only when the backend cannot answer: offline,
not enrolled, an older backend, or a local account Lab Mango does not know (such as `adminlab`). A
person Lab Mango knows but who is not an operator does not get the screens even if listed locally.
This only enables screens on the computer; the backend checks every action itself.

### Remote commands (restart and other typed actions)

An operator queues a typed action in Lab Mango; the backend refuses a user-facing one (restart, shutdown,
logoff, lock) during an in-progress booking unless overridden with a reason. Design and state machine:
lab-mango `docs/proposals/agent-remote-restart.md` and `core/agents/features/commands/docs/spec.md`.
The agent (`src/core/commands`, run by `AgentRunner` in the Windows service) does no booking or activity
check of its own, but runs nothing unless every check passes:

1. The envelope's Ed25519 signature verifies against a **pinned** command key (context
   `labmango-agent-command-v1`; golden vector `tests/commands/command_signature_vector.json`, a copy of the
   backend's). `agent_uid` and `backend_key` are its own; `expires_at` has not passed by backend-corrected
   time (offset from `/agent/info`; unknown or over 60 s → `clock_untrusted`); the `command_id` is not in the
   journal; the action is a known one and carries only its own parameters (`envelope.ACTION_PARAMS`;
   `delay_seconds` 10–600, `lines` 1–5000); it is not issued in the future or valid for over 30 min
   (`invalid_lifetime`), so it cannot outlive the journal. A refusal is reported as
   `rejected_by_agent` with that reason code. That includes an envelope whose signature is wrong, so whoever can
   answer in the backend's place can make a waiting command end as refused, but never make one run. A command that was
   already accepted and only waits for its acknowledgment is not affected by such a copy.
2. It writes `command_checkpoint.json` with the boot time, then reports `acked` and **acts only after
   the backend accepts it**. `409` (cancelled or expired meanwhile) or another final refusal stops it. After no
   answer, or `409 request_in_progress`, the same ack is sent again every cycle until `expires_at`; the checkpoint
   keeps the envelope for that, and drops it once the ack is accepted.
3. The action (`src/core/commands/actions.py`): fixed code, except `run_command`, which runs the signed command
   line it carries (owner decision D13):

   | Action | What the agent does | Reported |
   |---|---|---|
   | `restart` / `shutdown` | `reboot_pending`, then `shutdown.exe /r` or `/s /t <delay> /c <message> /d p:4:1` (no shell) | after boot, a newer boot time → `succeeded`; same boot time after delay + 5 min → `failed` (`<action>_did_not_happen`). A computer that stays off cannot report: the backend confirms a shutdown by the missing heartbeats |
   | `logoff` | warns the console user (`WTSSendMessageW`), logs the console session off after the delay (`WTSLogoffSession`); a timer, or `resume` after an agent restart; never twice, and never more than 2 min late | `succeeded` once nobody is signed in, or `nobody_signed_in`; `signed_out_by_restart` if the computer restarted first; `failed` (`interrupted`) if it is too late or the agent stopped during it |
   | `lock` | disconnects the console session (`WTSDisconnectSession`): lock screen, programs keep running | `succeeded` once the session is disconnected |
   | `restart_agent` | exits with code 75 without telling the service manager, whose recovery action (`sc failure … restart/5000`) starts it again. Only under the Windows service host; otherwise `failed` (`not_running_as_service`) | the new process reports `succeeded` (`agent_restarted`) |
   | `collect_logs` | the last `lines` lines of its own `agent.log` (already redacted), ≤ 200 000 characters of JSON | `succeeded` with `result: {lines, is_truncated}` |
   | `list_processes` | psutil: PID, name, user, CPU %, memory MB, start time of up to 500 processes, busiest first; no command lines | `succeeded` with `result: {processes, is_truncated}` |
   | `run_command` | runs `command_line` once **as the agent service account (SYSTEM)** on a background thread, so heartbeats go on: `cmd.exe /d /s /c "<line>"` or `powershell.exe -NoProfile -NonInteractive -EncodedCommand …`, no input, no window. After `timeout_seconds` (5–600) the process and everything it started are killed. A program it leaves running in the background keeps running and does not hold up the result. NUL characters are removed. Each stream is read up to 256 KiB, then shortened to fit 200 000 characters of JSON | `succeeded` (`exit_code_<n>`, any exit code) or `failed` (`command_timed_out`) with `result: {exit_code, stdout, stderr, duration_ms, is_truncated, is_timed_out}`; `failed` (`command_not_started`) if the shell cannot start. If the agent stops while it runs: `failed` (`interrupted`), never run again |

4. The final report is stored in the checkpoint before it is sent, so a retry sends the same body with the
   same idempotency key. If the backend refuses the report for good, the result is dropped and the command is
   reported as `failed` (`result_refused`).

Checked on real Windows by CI (`tests/commands/test_on_windows.py`): `cmd` and PowerShell quoting, Unicode, exit
codes, timeout with tree kill, background programs, and that users cannot write to the service's folder. **Not yet
run on a real computer:** the Windows service itself, enrollment, restart, shutdown, the
session calls (`logoff`, `lock`, the warning) and the service restart; those are covered by tests with fakes only.

**Who runs commands.** Only the Windows service (`service run-windows-service`, SYSTEM) runs commands by
default; a copy started by a user from the command line or the desktop app does not, unless `enable_commands`
is set in its `RunnerConfig` (tests, development).

**The service's own folder.** The Windows service keeps everything it trusts in
`%SystemRoot%\System32\config\systemprofile\AppData\Local\LabMango\agent` (`src/core/winsys.py`): identity, private
key (a file, because SYSTEM cannot read an administrator's Credential Manager), pinned command keys, checkpoint,
journal and logs. Only SYSTEM and administrators can write there or in any folder above it. The service never reads
or writes `%PROGRAMDATA%\LabMango\agent`, which any user can change, and ignores `--home` and
`LABMANGO_AGENT_HOME`. Nothing is moved over from the old place. The service starts
no program the backend names: of the license checks it runs only the built-in ones (Vector License Client,
`-listlicenses`), with their own arguments; it leaves the others to the desktop app. It names Windows tools (`shutdown.exe`, `taskkill.exe`, `icacls.exe`, `sc.exe`) by full path.

- `enroll` run **as administrator** enrolls the service and gives the desktop app its own key (`PUT /agent/app-key`), because
  the app runs as whoever is signed in. The backend refuses that key on the command routes, so a user who reads it
  cannot fetch commands or fake their results. `service connect-app` repeats this step. Nothing is
  written to or deleted from the shared folder, where a user could have put a link. Run by a
  normal user it enrolls only the desktop app and says so.
- **Computers enrolled before this change** are enrolled once more, as administrator, with a new grant from the web
  app. The old key is not taken over: it was readable by users. Until then the service logs that it is not enrolled
  and sends no heartbeat; the desktop app keeps working with the old key.
- `status`, `doctor` and `unenroll` run as administrator look at the service; `unenroll` removes
  the service's identity and the app's key. An identity a user enrolled in the shared folder is removed by that user.
- "Re-enroll" in the web app ends the old key. Running `enroll` with the new grant then replaces it: the stored key is
  kept only while the backend accepts it. A running service or app picks the new key up at its next heartbeat.
- The desktop app starts no program from ProgramData, where every user can put files. With administrator rights and
  an identity from the shared folder it runs only the built-in license checks.
- While the service sends heartbeats, the backend refuses the app's device list, computer details and built-in license
  results (`403 reported_by_service`); the app drops them quietly.
- **Known limit:** the app starts with the highest rights of the signed-in user, because its self-update replaces
  files in Program Files. For an administrator that means full rights while it writes logs and outboxes to the shared
  folder.
- The service sends no activity report: only the app sees who uses the computer.
- Session logs the desktop app has not sent are sent by the desktop app only, no longer by the service.

**Command keys** are pinned in `commands\command_keys.json` in the service's folder, for one backend, from the installer, from the
enrollment response, or by one `GET /agent/command-keys`. Network sources are used only with TLS
verification on, and an existing pin is never replaced by a fetch. With TLS off and no installer key every
command is refused (`no_pinned_key`). To pin a rotated key, re-enroll or install the new installer.

### Device observations

Equipment is recognised by the **PnP device instance ID** a coordinator registered on the unit
(`EquipmentHardwareId`), never by the inventory's `serial_number`. The monitoring policy lists the
computer's expected devices with their IDs; the agent scans `Win32_PnPEntity` every 5 s and reports
only those devices (collector `pnp`), as complete snapshots:

- a change counts after 3 matching scans; the first scan after a new watch list is the baseline,
  so no false "disconnected" is sent while debouncing;
- unchanged devices are resent every half `freshness_seconds` (60 s) to keep them fresh;
- the sequence is the wall clock in milliseconds, never below the last one sent;
- each batch (`Idempotency-Key` + body) is stored in `agent\observations_pnp.json` before sending
  and resent byte-identical until acknowledged;
- the policy (watch list) is re-read every 2 minutes; `304` when unchanged.

**Registering a new device:** in the Device Scan dialog an administrator sees each device's PnP
instance path (live plug/unplug log) and can **Push** a discovery snapshot (collector `discovery`) of
the connected USB devices that are not on the watch list. They appear in Lab Monitoring; **Link**
registers the device's PnP ID on the chosen unit, and the next policy sync puts it on the watch list.
Discovery rows never count as presence, reporting or alerts.

## Removed / replaced legacy mechanisms

| Feature | What happens now |
|---|---|
| USB filter list (`monitored_devices` JSON), audit events | Replaced by registered PnP IDs and expected devices |
| OTP via the backend's `/api/send-otp` | OTP is sent through the service gateway only |
| Shared API key | Removed; the server URL comes from the enrolled identity |

## Behaviour changes

- An administrator login without a booking reports activity `active` and is never marked `inactive`.
  The agent reports only what it observes (`offline`, `free`, `active`, `inactive`). Maintenance is a
  Downtime window scheduled in the lab app; the backend shows `maintaining` for a computer (or its bench)
  while such a window is current, and refuses an agent report with `status: maintaining`
  (`422 validation_failed`).
- Booking codes: only the `BOOKING-` prefix is normalised; the rest is matched exactly by the backend.
## Headless runner, OS service & diagnostics

The agent supports GitHub-Actions-runner-style headless execution and OS service management
(`src/core/runtime/`), without requiring Qt or an interactive desktop session:

```
LabMango enroll --url <server-url> --agent-uid <uuid> [--grant eg_...] [--unattended]
LabMango service install [--start] [--user] [--allow-custom-path]
LabMango service connect-app
LabMango service start | stop | restart | status [--json] | uninstall
LabMango run [--once] [--json-logs] [--log-level INFO]
LabMango status [--json]
LabMango doctor [--json] [--offline]
LabMango unenroll [--yes]
LabMango version [--json]
```

- **Windows**: registers a Windows Service (`LabMangoAgent`) via `sc.exe` with automatic crash recovery
  (`restart/5000/restart/15000/restart/60000`) hosted by `pywin32` (`src/core/runtime/windows_service.py`).
- **Linux**: installs a hardened `systemd` unit (`Restart=always`, burst limits, `SIGTERM` graceful drain,
  `NoNewPrivileges=true`, `ProtectSystem=strict`).
- **macOS**: installs a `launchd` plist (`KeepAlive`, `RunAtLoad`, `ThrottleInterval`).
- **Runtime guarantees**: single-instance advisory lockfile (`runner.lock`), atomic operational telemetry
  (`runtime_state.json`), jittered heartbeats, bounded exponential backoff with `Retry-After` precedence,
  auth-revocation backoff, secret-redacting rotating logs (text or JSONL), and corrupt outbox quarantine.

## Not done yet

- **Privileged OS login-gate enforcement**: booking login gating remains in the desktop tray app;
  hard OS-level session enforcement (privileged service ↔ UI IPC) is a separate design phase.

## Dependencies

`pyproject.toml` (root plus the workspace members `tools`, `src/pkgman`, `src/utils`, `src/mvc`,
`src/service_gateway`) and `uv.lock` are the single source; `setup_venv.py` runs
`uv sync --all-packages --frozen`. The old `requirements.txt` had drifted and was removed.

## Tests

```
uv run pytest -q                # unit tests (no network); CI runs them on Windows
LABMANGO_E2E_URL=... LABMANGO_E2E_AGENT_UID=... LABMANGO_E2E_GRANT=eg_... \
LABMANGO_E2E_BOOKING_CODE=... pytest tests/integration -q   # against a running backend
```

The end-to-end test enrolls, heartbeats, reports activity, validates / checks in / extends /
completes a booking, sends an idempotent session log, reads the monitoring policy with ETag and
replays an observation batch, then checks that a wrong key gets `401`.
