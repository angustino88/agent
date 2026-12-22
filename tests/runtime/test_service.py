import plistlib

import pytest

from src.core.runtime import (
    CommandResult,
    LaunchdServiceBackend,
    ServiceError,
    SystemdServiceBackend,
    WindowsServiceBackend,
    get_service_backend,
)


def test_systemd_backend_install_status_and_uninstall(tmp_path):
    calls: list[list[str]] = []

    def fake_cmd(argv):
        calls.append(list(argv))
        if argv[-2:] == ["is-active", "labmango-agent"]:
            return CommandResult(0, stdout="active\n")
        return CommandResult(0)

    unit_dir = tmp_path / "systemd"
    backend = SystemdServiceBackend(
        agent_home=tmp_path / "agent",
        unit_dir=unit_dir,
        run_as_user="labmango",
        cmd_runner=fake_cmd,
        exec_argv=["/opt/labmango/LabMango", "--home", str(tmp_path / "agent"), "run"],
    )

    status = backend.install(start=True)
    assert status.installed is True
    assert status.running is True
    assert status.state == "running"

    unit_text = backend.unit_path.read_text(encoding="utf-8")
    assert "Restart=always" in unit_text
    assert "KillSignal=SIGTERM" in unit_text
    assert "NoNewPrivileges=true" in unit_text
    assert "User=labmango" in unit_text
    assert "LABMANGO_AGENT_HOME=" in unit_text
    assert ["systemctl", "daemon-reload"] in calls
    assert ["systemctl", "enable", "labmango-agent"] in calls
    assert ["systemctl", "start", "labmango-agent"] in calls

    backend.uninstall()
    assert not backend.unit_path.exists()
    assert backend.status().state == "not_installed"


def test_windows_service_backend_install_configures_recovery_and_queries_state(tmp_path):
    calls: list[list[str]] = []
    installed = {"yes": False, "running": False}

    def fake_cmd(argv):
        calls.append(list(argv))
        action = argv[1]
        if action == "query":
            if not installed["yes"]:
                return CommandResult(1060, stdout="FAILED 1060: The specified service does not exist")
            state = "4  RUNNING" if installed["running"] else "1  STOPPED"
            return CommandResult(0, stdout=f"STATE              : {state}\n")
        if action == "create":
            installed["yes"] = True
            return CommandResult(0)
        if action == "start":
            installed["running"] = True
            return CommandResult(0)
        if action == "stop":
            installed["running"] = False
            return CommandResult(0)
        if action == "delete":
            installed["yes"] = False
            installed["running"] = False
            return CommandResult(0)
        return CommandResult(0)

    backend = WindowsServiceBackend(
        agent_home=tmp_path / "agent",
        cmd_runner=fake_cmd,
        exec_argv=[
            r"C:\Program Files\LabMango\LabMango.exe",
            "--home",
            str(tmp_path / "agent"),
            "service",
            "run-windows-service",
        ],
    )
    assert backend.status().state == "not_installed"

    status = backend.install(start=True)
    assert status.installed is True
    assert status.running is True
    assert any(c[1] == "create" and "start=" in c and "auto" in c for c in calls)
    assert any(c[1] == "failure" and "actions=" in c and "restart/5000/restart/15000/restart/60000" in c for c in calls)
    assert any(c[1] == "start" for c in calls)

    stopped = backend.stop()
    assert stopped.running is False and stopped.state == "stopped"

    removed = backend.uninstall()
    assert removed.installed is False and removed.state == "not_installed"


def test_launchd_backend_writes_valid_plist(tmp_path):
    calls: list[list[str]] = []

    def fake_cmd(argv):
        calls.append(list(argv))
        if argv[:2] == ["launchctl", "list"]:
            return CommandResult(0, stdout='{\n "PID" = 4321;\n};')
        return CommandResult(0)

    backend = LaunchdServiceBackend(
        agent_home=tmp_path / "agent",
        plist_dir=tmp_path / "LaunchAgents",
        user_scope=True,
        cmd_runner=fake_cmd,
        exec_argv=["/usr/local/bin/labmango", "--home", str(tmp_path / "agent"), "run"],
    )
    status = backend.install(start=True)
    assert status.installed is True and status.running is True

    parsed = plistlib.loads(backend.unit_path.read_bytes())
    assert parsed["Label"] == "com.labmango.agent"
    assert parsed["RunAtLoad"] is True
    assert parsed["KeepAlive"] == {"SuccessfulExit": False}


def test_service_backend_raises_service_error_on_command_failure(tmp_path):
    backend = SystemdServiceBackend(
        agent_home=tmp_path / "agent",
        unit_dir=tmp_path / "systemd",
        cmd_runner=lambda _argv: CommandResult(1, stderr="Permission denied"),
    )
    with pytest.raises(ServiceError, match="Permission denied"):
        backend.start()


def test_get_service_backend_selects_platform(tmp_path):
    assert isinstance(get_service_backend(agent_home=tmp_path, platform_name="win32"), WindowsServiceBackend)
    assert isinstance(get_service_backend(agent_home=tmp_path, platform_name="linux"), SystemdServiceBackend)
    assert isinstance(get_service_backend(agent_home=tmp_path, platform_name="darwin"), LaunchdServiceBackend)


def test_starting_a_windows_service_that_runs_already_is_no_error(tmp_path):
    def fake_cmd(argv):
        return CommandResult(1056 if argv[1] == "start" else 0, stdout="STATE : 4 RUNNING")

    backend = WindowsServiceBackend(agent_home=tmp_path, cmd_runner=fake_cmd, exec_argv=["LabMango.exe"])
    assert backend.install(start=True).running and backend.start().running
