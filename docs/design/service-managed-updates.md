# Updates through the Windows service (agent design)

**Status:** Draft, waiting for the owner's approval. Nothing here is implemented. · **Tier:** T2 · **Date:** 2026-12-22
**Repositories:** `agent` (almost all of it), `lab-mango` (one field in the heartbeat response).
**Why T2:** the service runs as SYSTEM, so whatever it installs has full rights on every lab PC.

## 1. Problem

The desktop app updates itself: every 60 minutes it asks the service gateway for a new version and copies the files over
its own folder (`src/app/controller/app_update/app_update_ctrl.py`, `src/pkgman/updater.py`). With the app and the
Windows service on every lab PC this has five problems:

| # | Problem | Evidence |
|---|---|---|
| P1 | It fails for a normal user, who cannot write to `Program Files`. | the app has the rights of who signed in |
| P2 | It does not run when nobody is signed in. | the app starts at sign-in |
| P3 | It does not stop or restart the service. Files the service has open may not be replaced, and the service keeps running the old code. | `updater.py` has no step for the service |
| P4 | It does not check who made the package. The checksum comes from the same server as the package and is optional. | `installer.py`, "No checksum provided; skipping verification." |
| P5 | Only `LabMango.exe` is backed up, so a bad update cannot be undone. | `updater.py`, step 2 |

## 2. Goals

| ID | Acceptance criterion |
|---|---|
| AC1 | A PC with the service updates whoever is signed in, and when nobody is. |
| AC2 | Only a package signed with the release key is installed. One changed, missing or extra file stops the update and nothing is replaced. |
| AC3 | An older or equal version is never installed. |
| AC4 | No update starts while the PC has a booking in progress, or while that is unknown. |
| AC5 | After an update the service runs the new version, and so does the desktop app if it was running. |
| AC6 | If the new version is not healthy within 5 minutes, the old version is back and running without anyone's help. That version is not tried again on this PC. |
| AC7 | A power cut at any moment leaves the old or the new version complete, and the service starts after the next boot. |
| AC8 | A normal user cannot change what is installed, at any step. |
| AC9 | Enrollment, keys, settings and unsent reports are kept. |

**Not included:** Linux, forced downgrades, choosing a version per PC in the web app.

## 3. What stays and what changes

| Part | Decision |
|---|---|
| Version check (`package/update` on the service gateway) | Kept, same request |
| Download (`PackageInstaller.download`) | Kept; the checksum is required, and only `http(s)` addresses are accepted (today a local path works too) |
| Copying over the running folder (`PackageUpdater`, `dirsync`) | Not used by the service; it swaps whole folders (section 5) |
| Update window in the app | Shows the version and status only, on PCs with the service |
| Hourly self-update in the app | Off when the service is installed, so there is one updater. Kept on PCs without the service, with the new signature check |

**Server login.** The gateway login sends the user name `AGENT_<computer name>` and no password
(`GatewayModel.init`, `GatewayService.login`). The service can do the same without any user's settings. It also means the
login proves nothing, so the safety must come from the signature. The gateway's own code is in none of our three
repositories: its behaviour is **not verified** here.

## 4. Package signature

Today the build signs `LabMango.exe` (`_internal\package.sig`) and `index.json`. Neither is enough: the many other
program files, which the service also loads, are not covered, and `index.json` does not contain the checksum.

The build adds two files to the ZIP:

- `_internal\release.json`: `{"format": 1, "name", "version", "platform", "released_at", "files": {"<path>": "<sha256>"}}`,
  with every file of the package except these two;
- `_internal\release.sig`: Ed25519 over `labmango-release-v1` + NUL + the exact bytes of `release.json`.

They travel inside the package, so the gateway and the package server need no change.

The service checks, in this order: size limits; the signature, with a public key built into the installed program;
name, platform and a version above its own; every file's hash; no file that is not listed. It checks the unpacked files
in a folder users cannot write to, and installs exactly those files.

**The key.** This key decides what runs as SYSTEM on every lab PC. The current build key has a password-protected copy
in git (`prj/config/keys/ed25519_priv_encrypted.pem`), so everyone who can read the repository can try passwords on it.
**Recommendation:** make a new release key that is never committed. It lives in the release workflow's secret, with one
offline backup. The program accepts a list of public keys, so a release signed with the old key can bring the next one.
It is a different key from the one that signs remote commands.

## 5. Installing

`C:\Program Files\LabMango` stands for the installed folder, wherever it is (for example `C:\pacman\LabMango`). The
folders lie next to each other on the same disk, so a swap is two renames and not a copy of many files:

```
C:\Program Files\LabMango\            running version
C:\Program Files\LabMango_update\     only SYSTEM and administrators
    staged\      new version, checked
    previous\    old version, kept until the next update
    state.json   the current step
    swap.ps1     the helper
```

```mermaid
sequenceDiagram
    participant S as Service (old)
    participant H as Helper (SYSTEM)
    participant N as Service (new)
    S->>S: check, download, unpack, verify
    S->>S: wait until allowed (section 6)
    S->>H: write state, register recovery task, start helper
    H->>S: stop service and desktop app
    H->>H: LabMango -> previous, staged -> LabMango
    H->>N: start
    alt healthy within 5 minutes
        N->>H: state = healthy
        H->>H: remove recovery task, start desktop app
    else
        H->>H: stop, swap back, start old version, remember the bad version
    end
```

- **Helper:** a program cannot rename the folder it runs from, so a small fixed script does it. It takes no input from
  the server. It is copied from the installed version, not from the new package.
- **Power cut:** if it happens between the two renames there is no `LabMango` folder, so the service cannot start and
  repair itself. Therefore a scheduled task (SYSTEM, at boot) is registered **before** the swap. It reads `state.json`,
  finishes or undoes the swap, and is removed after success.
- **Folder in use:** if another program holds a file open, the rename fails. The helper tries for 60 seconds, then
  starts the old version again. The next attempt is a day later.
- **Healthy** means: the new service started, read its identity and finished one full cycle. If the server answered the
  old version before the update, it must accept a heartbeat of the new one too. A server that is down does not cause a
  rollback.
- **Going back must stay possible:** a release may add fields to stored files but must not make them unreadable for the
  version before it.
- **Chocolatey:** `choco upgrade` and the service take the same lock, so they never run together. The helper updates
  `Version` in `HKLM\SOFTWARE\LabMango\Agent`; Chocolatey's own list keeps showing the version it installed.
- **Disk space:** about three times the program's size plus the ZIP must be free, or the update waits.

## 6. When it may install

All of these must hold:

1. No booking is in progress on this PC. The backend adds `is_booking_in_progress` to the heartbeat response. The value
   must be at most 2 minutes old; without it (older backend, no connection) the service does not install. A measurement
   can run with nobody signed in, so looking at Windows sessions is not enough.
2. No remote command is running or waiting for its result.
3. The PC's turn has come (rollout, below).
4. If someone is signed in without a booking, they saw a notice 5 minutes before. Their own programs are not touched;
   only the tray app closes for about a minute.

**Rollout.** Installing on all PCs at once would also break all PCs at once. Each PC waits a fixed part of 24 hours after
it first sees a version, calculated from its agent ID. PCs marked as pilot (`HKLM`, set with an installer parameter)
install at once. To stop a bad release, the gateway offers the older version as latest again: PCs that have not
installed it yet drop it.

## 7. Backend change

`POST /agent/heartbeat` gets one more response field, `is_booking_in_progress` (boolean). It is an addition, so it does
not break older agents. It needs no migration. It costs one indexed query per heartbeat; the existing booking check for
remote commands is reused. The web app already shows each agent's version, which is how you see the progress.

## 8. Threats

| Threat | Answer |
|---|---|
| Somebody controls the gateway, the package server or the network | Can delay or hide updates, but cannot install anything: the signature is missing. |
| An old, vulnerable version is offered | Refused: the version must be higher. |
| A user swaps files between check and install | The folders are writable only for SYSTEM and administrators, from creation on. |
| A ZIP with paths outside its folder, or a huge ZIP | Paths are refused before unpacking; limits on size and number of files. |
| The release key is stolen | **The remaining big risk.** The attacker still needs the gateway or the network. Keep the key out of git, sign only in the release workflow, plan its rotation. |
| Program folder outside `Program Files`, such as `C:\pacman\LabMango` | The package has locked it already (`src/core/program_folder.py`); the update folder beside it gets the same rights. |

## 9. Tests

| Criterion | Test |
|---|---|
| AC2, AC3 | Unit tests: changed, missing and extra file, wrong key, wrong name, older version, bad path in the ZIP |
| AC4 | Agent: booking, unknown, too old. Backend: the field for each booking status, and the query count |
| AC5, AC6, AC9 | Windows CI: real service, small test package; good version, version that crashes, version that hangs |
| AC7 | Windows CI: stop the helper after each step, run the recovery task, check that a complete version runs |
| AC8 | Windows CI: read the rights of the update folder; try links in place of it |
| All | By hand on one lab PC, then the pilot PCs, before the rollout |

**To try first, before the rest is built:** renaming the folder right after the service stops, and starting the desktop
app in the signed-in user's session from SYSTEM. Both are assumptions about Windows that I have not tested.

## 10. Steps

1. **Signature:** `release.json` and `release.sig` in the build, and the check in the app's current updater.
2. **Backend:** the heartbeat field.
3. **Service:** check, download, verify and wait. It only logs what it would install.
4. **Swap, health check, going back, recovery.** On for pilot PCs, then for all.
5. **Desktop app with normal rights** (`HighestAvailable` → `LeastPrivilege` in `setup.bat`): done with the install in any
   folder. The desktop app no longer updates itself where the service is installed; until step 4 an administrator does.

The first version with step 4 must be installed on each PC once by an administrator. This is the same visit that adds
and enrolls the service.

## 11. Alternatives

| Alternative | Why not |
|---|---|
| Keep the self-update in the app | P1–P3 stay |
| Service runs `choco upgrade` | Needs Chocolatey and a package source on every PC, and still does not go back by itself |
| MSI or Windows app installer with updates | Good, but it replaces the whole build and installation |
| Remote command "update" from the web app | Useful later on top of this; alone it needs somebody to click for each PC |

## 12. Decisions needed from the owner

| ID | Question | Recommendation |
|---|---|---|
| U1 | Which key signs releases? | A new key that is never in git |
| U2 | What if a booking is in progress? | Always wait, without a time limit; the log says why |
| U3 | What if someone is signed in without a booking? | Show a notice, install after 5 minutes |
| U4 | How fast? | Pilot PCs at once, all others spread over 24 hours |
| U5 | "Update now" button in the app? | Not in the first version: it would let any user start an action of the service |
| U6 | Desktop app with normal rights afterwards (step 5)? | Yes |
