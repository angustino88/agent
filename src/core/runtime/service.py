"""Cross-platform OS service management (``labmango-agent service ...``).

Modeled after GitHub Actions Runner's ``svc.sh`` / Windows service installer and specified in
``lab-mango/docs/agent-platform/agent-cli.md``:

- **Windows**: Windows Service Control Manager (``sc.exe``) with automatic crash recovery
  (``sc failure ... actions= restart/5000/restart/15000/restart/60000``).
- **Linux**: ``systemd`` service unit (system or ``--user`` scope) with ``Restart=always``,
  restart burst limiting, graceful ``SIGTERM`` stop timeout, and filesystem hardening.
- **macOS**: ``launchd`` plist (LaunchDaemon or ``--user`` LaunchAgent) with ``KeepAlive`` and
  ``ThrottleInterval``.

All external OS commands go through an injectable ``cmd_runner`` so every platform backend is unit
tested deterministically on any OS.
"""

from __future__ import annotations

import os
import plistlib
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from ..winsys import system_tool

DEFAULT_WINDOWS_SERVICE_NAME = "LabMangoAgent"
DEFAULT_UNIX_SERVICE_NAME = "labmango-agent"
DEFAULT_MACOS_LABEL = "com.labmango.agent"
DEFAULT_DISPLAY_NAME = "Lab Mango Agent"
DEFAULT_DESCRIPTION = "Lab Mango host agent: heartbeats, session outbox delivery, device and license monitoring."


class ServiceError(RuntimeError):
    """Raised when an OS service installation or control command fails."""


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


CommandRunner = Callable[[Sequence[str]], CommandResult]


def default_command_runner(argv: Sequence[str]) -> CommandResult:
    try:
        completed = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # the desktop app asks too
        )
    except FileNotFoundError as error:
        raise ServiceError(f"Required system tool not found: {argv[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise ServiceError(f"Service command timed out: {' '.join(argv)}") from error
    return CommandResult(completed.returncode, completed.stdout or "", completed.stderr or "")


@dataclass(frozen=True)
class ServiceStatus:
    installed: bool
    running: bool
    state: str  # "running" | "stopped" | "not_installed" | "unknown"
    service_name: str
    platform: str  # "windows" | "systemd" | "launchd"
    unit_path: Optional[str] = None
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_executable_argv(
    *,
    agent_home: Path,
    subcommand: Sequence[str],
    frozen: Optional[bool] = None,
    executable: Optional[str] = None,
    cli_script: Optional[Path] = None,
) -> list[str]:
    """Build the command-line argv a service manager should execute."""
    is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe = executable or sys.executable
    if is_frozen:
        base = [str(exe)]
    else:
        script = cli_script or (Path(__file__).resolve().parents[2] / "agent_cli.py")
        base = [str(exe), str(script)]
    return [*base, "--home", str(agent_home), *list(subcommand)]


# --------------------------------------------------------------------------- Linux (systemd)


def render_systemd_unit(
    *,
    exec_start: Sequence[str],
    agent_home: Path,
    service_name: str = DEFAULT_UNIX_SERVICE_NAME,
    description: str = DEFAULT_DESCRIPTION,
    user: Optional[str] = None,
    user_scope: bool = False,
) -> str:
    exec_line = " ".join(shlex.quote(arg) for arg in exec_start)
    lines = [
        "[Unit]",
        f"Description={description}",
        "After=network-online.target",
        "Wants=network-online.target",
        "StartLimitIntervalSec=300",
        "StartLimitBurst=5",
        "",
        "[Service]",
        "Type=simple",
        f"ExecStart={exec_line}",
        f"WorkingDirectory={agent_home}",
        f"Environment=LABMANGO_AGENT_HOME={agent_home}",
        "Restart=always",
        "RestartSec=5",
        "TimeoutStopSec=30",
        "KillMode=mixed",
        "KillSignal=SIGTERM",
    ]
    if user and not user_scope:
        lines.append(f"User={user}")
    if not user_scope:
        lines.extend(
            [
                "NoNewPrivileges=true",
                "PrivateTmp=true",
                "ProtectSystem=strict",
                f"ReadWritePaths={agent_home}",
            ]
        )
    lines.extend(
        [
            "",
            "[Install]",
            "WantedBy=default.target" if user_scope else "WantedBy=multi-user.target",
            "",
        ]
    )
    return "\n".join(lines)


class SystemdServiceBackend:
    platform = "systemd"

    def __init__(
        self,
        *,
        agent_home: Path,
        service_name: str = DEFAULT_UNIX_SERVICE_NAME,
        user_scope: bool = False,
        run_as_user: Optional[str] = None,
        unit_dir: Optional[Path] = None,
        cmd_runner: CommandRunner = default_command_runner,
        exec_argv: Optional[Sequence[str]] = None,
    ):
        self.agent_home = Path(agent_home)
        self.service_name = service_name
        self.user_scope = user_scope
        self.run_as_user = run_as_user
        self._cmd = cmd_runner
        self._exec_argv = (
            list(exec_argv) if exec_argv else resolve_executable_argv(agent_home=self.agent_home, subcommand=("run",))
        )
        if unit_dir is not None:
            self.unit_dir = Path(unit_dir)
        elif user_scope:
            self.unit_dir = Path.home() / ".config" / "systemd" / "user"
        else:
            self.unit_dir = Path("/etc/systemd/system")

    @property
    def unit_path(self) -> Path:
        return self.unit_dir / f"{self.service_name}.service"

    def _systemctl(self, *args: str) -> CommandResult:
        cmd = ["systemctl", "--user", *args] if self.user_scope else ["systemctl", *args]
        return self._cmd(cmd)

    def _check(self, result: CommandResult, action: str) -> None:
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit code {result.returncode}"
            raise ServiceError(f"systemctl {action} failed: {detail}")

    def install(self, *, start: bool = False) -> ServiceStatus:
        self.agent_home.mkdir(parents=True, exist_ok=True)
        self.unit_dir.mkdir(parents=True, exist_ok=True)
        content = render_systemd_unit(
            exec_start=self._exec_argv,
            agent_home=self.agent_home,
            service_name=self.service_name,
            user=self.run_as_user,
            user_scope=self.user_scope,
        )
        self.unit_path.write_text(content, encoding="utf-8")
        self._check(self._systemctl("daemon-reload"), "daemon-reload")
        self._check(self._systemctl("enable", self.service_name), "enable")
        if start:
            self._check(self._systemctl("start", self.service_name), "start")
        return self.status()

    def start(self) -> ServiceStatus:
        self._check(self._systemctl("start", self.service_name), "start")
        return self.status()

    def stop(self) -> ServiceStatus:
        self._check(self._systemctl("stop", self.service_name), "stop")
        return self.status()

    def restart(self) -> ServiceStatus:
        self._check(self._systemctl("restart", self.service_name), "restart")
        return self.status()

    def uninstall(self) -> ServiceStatus:
        self._systemctl("stop", self.service_name)
        self._systemctl("disable", self.service_name)
        try:
            self.unit_path.unlink()
        except FileNotFoundError:
            pass
        self._systemctl("daemon-reload")
        return self.status()

    def status(self) -> ServiceStatus:
        installed = self.unit_path.exists()
        if not installed:
            return ServiceStatus(
                installed=False,
                running=False,
                state="not_installed",
                service_name=self.service_name,
                platform=self.platform,
                unit_path=str(self.unit_path),
            )
        try:
            res = self._systemctl("is-active", self.service_name)
        except ServiceError as error:
            return ServiceStatus(
                installed=True,
                running=False,
                state="unknown",
                service_name=self.service_name,
                platform=self.platform,
                unit_path=str(self.unit_path),
                detail=str(error),
            )
        raw_state = res.stdout.strip().lower()
        running = res.returncode == 0 and raw_state == "active"
        state = (
            "running"
            if running
            else ("stopped" if raw_state in ("inactive", "dead", "failed") else raw_state or "unknown")
        )
        return ServiceStatus(
            installed=True,
            running=running,
            state=state,
            service_name=self.service_name,
            platform=self.platform,
            unit_path=str(self.unit_path),
            detail=raw_state or res.stderr.strip(),
        )


# --------------------------------------------------------------------------- Windows (SCM via sc.exe)


def _quote_windows_arg(arg: str) -> str:
    if not arg or any(ch in arg for ch in (" ", "\t", '"')):
        return '"' + arg.replace('"', '\\"') + '"'
    return arg


def format_windows_binpath(argv: Sequence[str]) -> str:
    return " ".join(_quote_windows_arg(part) for part in argv)


_ALREADY_RUNNING = 1056


class WindowsServiceBackend:
    platform = "windows"

    def __init__(
        self,
        *,
        agent_home: Path,
        service_name: str = DEFAULT_WINDOWS_SERVICE_NAME,
        display_name: str = DEFAULT_DISPLAY_NAME,
        cmd_runner: CommandRunner = default_command_runner,
        exec_argv: Optional[Sequence[str]] = None,
    ):
        self.agent_home = Path(agent_home)
        self.service_name = service_name
        self.display_name = display_name
        self._cmd = cmd_runner
        self._exec_argv = (
            list(exec_argv)
            if exec_argv
            else resolve_executable_argv(
                agent_home=self.agent_home,
                subcommand=("service", "run-windows-service"),
            )
        )

    def _sc(self, *args: str) -> CommandResult:
        return self._cmd([system_tool("sc.exe"), *args])

    def _check(self, result: CommandResult, action: str) -> None:
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit code {result.returncode}"
            raise ServiceError(f"sc.exe {action} failed: {detail}")

    def install(self, *, start: bool = False) -> ServiceStatus:
        self.agent_home.mkdir(parents=True, exist_ok=True)
        bin_path = format_windows_binpath(self._exec_argv)
        current = self.status()
        if current.installed:
            self._check(
                self._sc("config", self.service_name, "binPath=", bin_path, "start=", "auto"),
                "config",
            )
        else:
            self._check(
                self._sc(
                    "create",
                    self.service_name,
                    "binPath=",
                    bin_path,
                    "start=",
                    "auto",
                    "DisplayName=",
                    self.display_name,
                ),
                "create",
            )
        self._sc("description", self.service_name, DEFAULT_DESCRIPTION)
        # Automatic recovery: restart after 5s, 15s, then 60s; reset failure count after 24h.
        self._sc(
            "failure",
            self.service_name,
            "reset=",
            "86400",
            "actions=",
            "restart/5000/restart/15000/restart/60000",
        )
        if start:
            self.start()
        return self.status()

    def start(self) -> ServiceStatus:
        result = self._sc("start", self.service_name)
        if result.returncode != _ALREADY_RUNNING:
            self._check(result, "start")
        return self.status()

    def stop(self) -> ServiceStatus:
        self._check(self._sc("stop", self.service_name), "stop")
        return self.status()

    def restart(self) -> ServiceStatus:
        self._sc("stop", self.service_name)
        self._check(self._sc("start", self.service_name), "start")
        return self.status()

    def uninstall(self) -> ServiceStatus:
        self._sc("stop", self.service_name)
        res = self._sc("delete", self.service_name)
        if res.returncode != 0 and "1060" not in (res.stdout + res.stderr):
            self._check(res, "delete")
        return self.status()

    def status(self) -> ServiceStatus:
        try:
            res = self._sc("query", self.service_name)
        except ServiceError as error:
            return ServiceStatus(
                installed=False,
                running=False,
                state="unknown",
                service_name=self.service_name,
                platform=self.platform,
                detail=str(error),
            )
        combined = f"{res.stdout}\n{res.stderr}"
        if res.returncode != 0:
            # 1060 = ERROR_SERVICE_DOES_NOT_EXIST
            if "1060" in combined or "does not exist" in combined.lower():
                return ServiceStatus(
                    installed=False,
                    running=False,
                    state="not_installed",
                    service_name=self.service_name,
                    platform=self.platform,
                )
            return ServiceStatus(
                installed=False,
                running=False,
                state="unknown",
                service_name=self.service_name,
                platform=self.platform,
                detail=combined.strip(),
            )
        upper = combined.upper()
        if "RUNNING" in upper:
            state, running = "running", True
        elif "STOPPED" in upper:
            state, running = "stopped", False
        elif "START_PENDING" in upper:
            state, running = "starting", False
        elif "STOP_PENDING" in upper:
            state, running = "stopping", False
        else:
            state, running = "unknown", False
        return ServiceStatus(
            installed=True,
            running=running,
            state=state,
            service_name=self.service_name,
            platform=self.platform,
        )


# --------------------------------------------------------------------------- macOS (launchd)


def render_launchd_plist(
    *,
    exec_start: Sequence[str],
    agent_home: Path,
    label: str = DEFAULT_MACOS_LABEL,
) -> bytes:
    log_dir = agent_home / "logs"
    payload = {
        "Label": label,
        "ProgramArguments": list(exec_start),
        "WorkingDirectory": str(agent_home),
        "EnvironmentVariables": {"LABMANGO_AGENT_HOME": str(agent_home)},
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 5,
        "StandardOutPath": str(log_dir / "launchd.stdout.log"),
        "StandardErrorPath": str(log_dir / "launchd.stderr.log"),
    }
    return plistlib.dumps(payload, fmt=plistlib.FMT_XML)


class LaunchdServiceBackend:
    platform = "launchd"

    def __init__(
        self,
        *,
        agent_home: Path,
        service_name: str = DEFAULT_MACOS_LABEL,
        user_scope: bool = False,
        plist_dir: Optional[Path] = None,
        cmd_runner: CommandRunner = default_command_runner,
        exec_argv: Optional[Sequence[str]] = None,
    ):
        self.agent_home = Path(agent_home)
        self.service_name = service_name
        self.user_scope = user_scope
        self._cmd = cmd_runner
        self._exec_argv = (
            list(exec_argv) if exec_argv else resolve_executable_argv(agent_home=self.agent_home, subcommand=("run",))
        )
        if plist_dir is not None:
            self.plist_dir = Path(plist_dir)
        elif user_scope:
            self.plist_dir = Path.home() / "Library" / "LaunchAgents"
        else:
            self.plist_dir = Path("/Library/LaunchDaemons")

    @property
    def unit_path(self) -> Path:
        return self.plist_dir / f"{self.service_name}.plist"

    def _check(self, result: CommandResult, action: str) -> None:
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"exit code {result.returncode}"
            raise ServiceError(f"launchctl {action} failed: {detail}")

    def install(self, *, start: bool = False) -> ServiceStatus:
        (self.agent_home / "logs").mkdir(parents=True, exist_ok=True)
        self.plist_dir.mkdir(parents=True, exist_ok=True)
        self.unit_path.write_bytes(
            render_launchd_plist(
                exec_start=self._exec_argv,
                agent_home=self.agent_home,
                label=self.service_name,
            )
        )
        if start:
            self._check(self._cmd(["launchctl", "load", "-w", str(self.unit_path)]), "load")
        return self.status()

    def start(self) -> ServiceStatus:
        self._check(self._cmd(["launchctl", "load", "-w", str(self.unit_path)]), "load")
        return self.status()

    def stop(self) -> ServiceStatus:
        self._check(self._cmd(["launchctl", "unload", str(self.unit_path)]), "unload")
        return self.status()

    def restart(self) -> ServiceStatus:
        self._cmd(["launchctl", "unload", str(self.unit_path)])
        self._check(self._cmd(["launchctl", "load", "-w", str(self.unit_path)]), "load")
        return self.status()

    def uninstall(self) -> ServiceStatus:
        self._cmd(["launchctl", "unload", "-w", str(self.unit_path)])
        try:
            self.unit_path.unlink()
        except FileNotFoundError:
            pass
        return self.status()

    def status(self) -> ServiceStatus:
        if not self.unit_path.exists():
            return ServiceStatus(
                installed=False,
                running=False,
                state="not_installed",
                service_name=self.service_name,
                platform=self.platform,
                unit_path=str(self.unit_path),
            )
        try:
            res = self._cmd(["launchctl", "list", self.service_name])
        except ServiceError as error:
            return ServiceStatus(
                installed=True,
                running=False,
                state="unknown",
                service_name=self.service_name,
                platform=self.platform,
                unit_path=str(self.unit_path),
                detail=str(error),
            )
        running = res.returncode == 0 and '"PID"' in res.stdout
        return ServiceStatus(
            installed=True,
            running=running,
            state="running" if running else "stopped",
            service_name=self.service_name,
            platform=self.platform,
            unit_path=str(self.unit_path),
        )


def get_service_backend(
    *,
    agent_home: Path,
    service_name: Optional[str] = None,
    user_scope: bool = False,
    run_as_user: Optional[str] = None,
    cmd_runner: CommandRunner = default_command_runner,
    platform_name: Optional[str] = None,
) -> WindowsServiceBackend | SystemdServiceBackend | LaunchdServiceBackend:
    """Return the native service manager backend for the current OS."""
    plat = (platform_name or sys.platform).lower()
    if plat.startswith("win") or (platform_name is None and os.name == "nt"):
        return WindowsServiceBackend(
            agent_home=agent_home,
            service_name=service_name or DEFAULT_WINDOWS_SERVICE_NAME,
            cmd_runner=cmd_runner,
        )
    if plat == "darwin":
        return LaunchdServiceBackend(
            agent_home=agent_home,
            service_name=service_name or DEFAULT_MACOS_LABEL,
            user_scope=user_scope,
            cmd_runner=cmd_runner,
        )
    return SystemdServiceBackend(
        agent_home=agent_home,
        service_name=service_name or DEFAULT_UNIX_SERVICE_NAME,
        user_scope=user_scope,
        run_as_user=run_as_user,
        cmd_runner=cmd_runner,
    )
