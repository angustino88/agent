import copy
import subprocess

import pytest

from src.core.licensing import VECTOR_LICENSE_CLIENT, CheckStatus, SafetyPolicy, parse_check, run_check
from src.core.licensing import probes
from src.core.licensing.checks import Probe


def command_probe(path):
    return Probe(type="command", executable=str(path), args=("-listlicenses",), timeout_s=5)


def test_untrusted_connection_only_runs_trusted_paths(tmp_path):
    exe = tmp_path / "tool.exe"
    exe.write_text("")
    policy = SafetyPolicy(allowed_roots=(str(tmp_path),), allow_configured_paths=False)
    with pytest.raises(probes.ProbeRejected) as caught:
        probes.run_command(command_probe(exe), policy)
    assert caught.value.error_code == "untrusted_connection"


def test_paths_outside_allowed_roots_are_rejected(tmp_path):
    policy = SafetyPolicy(allowed_roots=(str(tmp_path / "allowed"),), allow_configured_paths=True)
    for path in (str(tmp_path / "other" / "tool.exe"), "relative.exe", str(tmp_path / "allowed" / ".." / "x.exe")):
        with pytest.raises(probes.ProbeRejected):
            policy.check_path(path)


def test_trusted_command_runs_without_shell(monkeypatch, tmp_path):
    exe = tmp_path / "Vector.LicenseClient.exe"
    exe.write_text("")
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, stdout=b"<Containers/>", stderr=b"")

    monkeypatch.setattr(probes.subprocess, "run", fake_run)
    policy = SafetyPolicy(allowed_roots=(), trusted_paths=frozenset({str(exe)}))
    assert probes.run_command(command_probe(exe), policy) == b"<Containers/>"
    args, kwargs = calls[0]
    assert args == [str(exe), "-listlicenses"] and "shell" not in kwargs and kwargs["timeout"] == 5


def check_for(exe):
    data = copy.deepcopy(VECTOR_LICENSE_CLIENT)
    data["probe"]["executable"] = str(exe)
    return parse_check(data)


@pytest.mark.parametrize(
    "error, status, code",
    [
        (probes.ProbeUnavailable("missing"), CheckStatus.NOT_INSTALLED, "not_installed"),
        (probes.ProbeFailed("timeout", "slow"), CheckStatus.FAILED, "timeout"),
        (probes.ProbeRejected("path_not_allowed", "no"), CheckStatus.REJECTED, "path_not_allowed"),
        (RuntimeError("boom"), CheckStatus.FAILED, "internal_error"),
    ],
)
def test_runner_classifies_failures(tmp_path, error, status, code):
    def reader(probe, policy):
        raise error

    result = run_check(check_for(tmp_path / "x.exe"), SafetyPolicy(), reader=reader)
    assert (result.status, result.error_code, result.licenses) == (status, code, ())


def test_runner_ok_and_parse_error(tmp_path):
    ok = run_check(check_for(tmp_path / "x.exe"), SafetyPolicy(), reader=lambda p, s: b"<Containers/>")
    assert ok.status == CheckStatus.OK and ok.is_complete and ok.licenses == ()
    bad = run_check(check_for(tmp_path / "x.exe"), SafetyPolicy(), reader=lambda p, s: b"garbage")
    assert (bad.status, bad.error_code) == (CheckStatus.FAILED, "parse_error")


def test_registry_probe_respects_untrusted_connection_policy():
    reg_probe = Probe(type="registry", hive="HKLM", key=r"SOFTWARE\Test", values=("Lic",))
    policy = SafetyPolicy(allow_configured_paths=False)
    with pytest.raises(probes.ProbeRejected) as caught:
        probes.read_registry(reg_probe, policy)
    assert caught.value.error_code == "untrusted_connection"


def test_symlink_outside_allowed_root_is_rejected(tmp_path):
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    link = allowed / "escape.txt"
    link.symlink_to(secret)

    policy = SafetyPolicy(allowed_roots=(str(allowed),), allow_configured_paths=True)
    with pytest.raises(probes.ProbeRejected) as caught:
        policy.check_path(str(link))
    assert caught.value.error_code == "path_not_allowed"


def test_report_clamps_duration_and_strips_control_chars():
    from datetime import datetime, timezone

    from src.core.licensing.models import CheckResult
    from src.core.licensing.report import result_body

    res = CheckResult(
        check_key="vector-license-client",
        revision=1,
        status=CheckStatus.FAILED,
        started_at=datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc),
        duration_ms=99_999_999,
        licenses=(),
        error_code="err\x00code\n" + "x" * 100,
        error_message="bad\x07output\r\nline2",
    )
    body = result_body(res, sequence=1)
    assert body["duration_ms"] == 3_600_000
    assert len(body["error"]["code"]) <= 64
    assert "\x00" not in body["error"]["code"] and "\n" not in body["error"]["code"]
    assert "\x07" not in body["error"]["message"] and "\r" not in body["error"]["message"]


def test_a_program_needs_a_program_folder_a_file_does_not(tmp_path):
    programs, data = tmp_path / "programs", tmp_path / "data"
    policy = SafetyPolicy(
        allowed_roots=(str(programs), str(data)), program_roots=(str(programs),), allow_configured_paths=True
    )
    planted = str(data / "evil.exe")
    assert policy.check_path(planted) == planted
    with pytest.raises(probes.ProbeRejected):
        policy.check_path(planted, is_program=True)
