"""Tests for host system info collection, WMI fixes, and ComputingProfileReporter."""

from __future__ import annotations

import json
from types import SimpleNamespace

from src.core.agent_api import AgentApiClient, AgentIdentity, AgentKey
from src.core.monitoring.system_info import (
    ComputingProfileReporter,
    _wmi_bytes_to_mb,
    collect_computing_profile,
    collect_system_info,
    detect_primary_ipv4,
)
from tests.fakes import AGENT_UID, BACKEND_KEY, FakeSession


def _enrolled_client(session: FakeSession) -> AgentApiClient:
    key = AgentKey.generate()
    identity = AgentIdentity(
        agent_uid=AGENT_UID,
        backend_url="https://backend.example/api/dept_a",
        backend_key=BACKEND_KEY,
        key_storage="software",
        public_key_sha256=key.public_key_sha256,
        state="enrolled",
        agent_version="2.9.0",
    )
    return AgentApiClient(identity.backend_url, identity=identity, key=key, session=session)


def test_wmi_bytes_to_mb_converts_bytes_safely():
    assert _wmi_bytes_to_mb(4 * 1024 * 1024 * 1024) == 4096
    assert _wmi_bytes_to_mb(512 * 1024 * 1024) == 512
    assert _wmi_bytes_to_mb(0) is None
    assert _wmi_bytes_to_mb(-1) is None
    assert _wmi_bytes_to_mb(None) is None


def test_detect_primary_ipv4_never_returns_loopback():
    ip = detect_primary_ipv4()
    if ip is not None:
        assert not ip.startswith("127.")


def test_detect_primary_ipv4_handles_denied_udp_socket(monkeypatch):
    from src.core.monitoring import system_info

    def denied(*_):
        raise PermissionError("socket creation denied")

    monkeypatch.setattr(system_info.socket, "socket", denied)
    monkeypatch.setattr(system_info, "psutil", None)
    assert detect_primary_ipv4() is None


def test_collect_system_info_with_wmi_uses_baseboard_and_converts_gpu_ram():
    class FakeWmi:
        def Win32_ComputerSystem(self):
            return [
                SimpleNamespace(
                    Name="LAB-PC-07",
                    Manufacturer="Dell Inc.",
                    Model="Precision 5860",
                    SystemType="x64-based PC",
                    SystemSKUNumber="SKU-5860",
                    PCSystemType=1,
                )
            ]

        def Win32_BIOS(self):
            return [SimpleNamespace(SMBIOSBIOSVersion="1.14.0", ReleaseDate="20250601000000.000000+000")]

        def Win32_OperatingSystem(self):
            return [
                SimpleNamespace(
                    Caption="Microsoft Windows 11 Enterprise",
                    Version="10.0.22631",
                    BuildNumber="22631",
                    Manufacturer="Microsoft Corporation",
                )
            ]

        def Win32_Processor(self):
            return [
                SimpleNamespace(
                    Name="Intel Xeon W",
                    MaxClockSpeed=3500,
                    NumberOfCores=12,
                    NumberOfLogicalProcessors=24,
                )
            ]

        def Win32_BaseBoard(self):
            return [SimpleNamespace(Manufacturer="Dell Inc.", Product="0ABCD1", Version="A01")]

        def Win32_VideoController(self):
            return [
                SimpleNamespace(
                    Name="NVIDIA RTX A2000",
                    DriverVersion="31.0.15.5123",
                    VideoProcessor="NVIDIA RTX A2000",
                    AdapterRAM=4 * 1024 * 1024 * 1024,
                )
            ]

    info = collect_system_info(agent_version="2.9.0", wmi_connection=FakeWmi())
    assert info["os_name"] == "Microsoft Windows 11 Enterprise"
    assert info["baseboard_manufacturer"] == "Dell Inc."
    assert info["baseboard_product"] == "0ABCD1"
    assert info["baseboard_version"] == "A01"
    assert info["platform_role"] == "1"
    assert info["gpus"][0]["memory_mb"] == 4096
    assert info["memory"]["capacity_gb"] > 0
    assert info["agent_version"] == "2.9.0"


def test_collect_computing_profile_matches_backend_wire_shape():
    profile = collect_computing_profile(agent_version="2.9.0")
    assert set(profile) == {"os_name", "ip_address", "disk_usage", "system_info"}
    assert isinstance(profile["os_name"], str)
    assert isinstance(profile["disk_usage"], list)
    for disk in profile["disk_usage"]:
        assert {"name", "mountpoint", "capacity_gb", "used_gb", "free_gb", "percent"} == set(disk)
    assert "capacity_gb" in profile["system_info"]["memory"]
    assert "gpus" in profile["system_info"]


def test_computing_profile_reporter_coalesces_unchanged_and_resends_on_change_or_interval():
    now = [1000.0]
    snapshot = {
        "os_name": "Ubuntu 24.04",
        "ip_address": "10.0.0.5",
        "disk_usage": [],
        "system_info": {"os_name": "Ubuntu 24.04", "last_updated": "2026-11-30 10:00:00"},
    }
    session = FakeSession().queue(200, {"data": {}}).queue(200, {"data": {}}).queue(200, {"data": {}})
    client = _enrolled_client(session)

    reporter = ComputingProfileReporter(
        resend_interval_s=1800.0,
        collector=lambda: dict(snapshot),
        clock=lambda: now[0],
    )

    # First call sends immediately
    assert reporter.report_if_due(client) is True
    assert len(session.sent) == 1
    assert session.sent[0].method == "PATCH"
    assert session.sent[0].url.endswith("/agent/equipment/computing-profile")

    # Only last_updated changed within interval -> skipped
    now[0] += 60.0
    snapshot["system_info"] = {"os_name": "Ubuntu 24.04", "last_updated": "2026-11-30 10:01:00"}
    assert reporter.report_if_due(client) is False
    assert len(session.sent) == 1

    # IP changed -> sent immediately
    snapshot["ip_address"] = "10.0.0.6"
    assert reporter.report_if_due(client) is True
    assert len(session.sent) == 2
    assert json.loads(session.sent[1].body)["ip_address"] == "10.0.0.6"

    # Unchanged but resend_interval elapsed -> resent
    now[0] += 1801.0
    assert reporter.report_if_due(client) is True
    assert len(session.sent) == 3
