"""run_command (owner decision D13): checks, the background run, reports, and the process runner itself."""

from __future__ import annotations

import base64
import sys
import time

import pytest

from src.core.agent_api import errors
from src.core.commands import Phase, RejectReason
from src.core.commands.os_hooks import command_argv, run_process
from tests.commands.test_executor import FakeClient
from tests.commands.test_typed_actions import Fakes, bodies, envelope, make

OUTPUT = {
    "exit_code": 0,
    "stdout": "ok\r\n",
    "stderr": "",
    "duration_ms": 12,
    "is_truncated": False,
    "is_timed_out": False,
}


@pytest.fixture
def fakes():
    return Fakes()


@pytest.fixture
def client():
    return FakeClient()


PARAMS = {"shell": "cmd", "command_line": "ipconfig /all", "timeout_seconds": 60}


def runner(fakes, output=OUTPUT):
    def run(shell, line, timeout):
        fakes.calls.append(("run_command", shell, line, timeout))
        if isinstance(output, Exception):
            raise output
        return dict(output)

    return run


# --- checks ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "params",
    [
        {**PARAMS, "shell": "bash"},
        {**PARAMS, "command_line": ""},
        {**PARAMS, "command_line": "   "},
        {**PARAMS, "command_line": 42},
        {**PARAMS, "command_line": "x" * 8001},
        {**PARAMS, "command_line": "dir\x00"},
        {**PARAMS, "timeout_seconds": 4},
        {**PARAMS, "timeout_seconds": 601},
        {**PARAMS, "timeout_seconds": True},
        {**PARAMS, "lines": 5},
    ],
)
def test_bad_parameters_are_refused_before_anything_runs(tmp_path, fakes, client, params):
    outcome = make(tmp_path, fakes, client, run_command=runner(fakes)).handle(envelope("run_command", params))
    assert outcome.status == "rejected_by_agent"
    assert outcome.result_code == RejectReason.INVALID_PARAMS
    assert fakes.calls == []


# --- the executor ------------------------------------------------------------------------------------------------


def test_runs_on_a_background_thread_after_the_ack_and_reports_the_output(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client, run_command=runner(fakes))
    outcome = executor.handle(envelope("run_command", PARAMS))

    assert outcome.status == Phase.RUNNING
    assert fakes.calls == []  # not yet: the heartbeat loop is not blocked
    assert [delay for delay, _ in fakes.scheduled] == [0.0]
    assert executor.resume() is None  # still running: no "interrupted"

    fakes.scheduled[0][1]()

    assert fakes.calls == [("run_command", "cmd", "ipconfig /all", 60)]
    assert client.statuses() == ["acked", "succeeded"]
    assert bodies(client, "succeeded") == [{"status": "succeeded", "result_code": "exit_code_0", "result": OUTPUT}]
    assert executor.load_checkpoint() is None


def test_a_non_zero_exit_code_still_succeeds_with_its_output(tmp_path, fakes, client):
    output = {**OUTPUT, "exit_code": 5, "stderr": "Access is denied.\r\n"}
    executor = make(tmp_path, fakes, client, run_command=runner(fakes, output))
    executor.handle(envelope("run_command", PARAMS))
    fakes.scheduled[0][1]()
    assert bodies(client, "succeeded") == [{"status": "succeeded", "result_code": "exit_code_5", "result": output}]


def test_a_timeout_fails_with_the_output_so_far(tmp_path, fakes, client):
    output = {**OUTPUT, "exit_code": None, "is_timed_out": True}
    executor = make(tmp_path, fakes, client, run_command=runner(fakes, output))
    executor.handle(envelope("run_command", PARAMS))
    fakes.scheduled[0][1]()
    assert bodies(client, "failed") == [{"status": "failed", "result_code": "command_timed_out", "result": output}]


def test_a_shell_that_cannot_start_fails(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client, run_command=runner(fakes, FileNotFoundError("cmd.exe")))
    executor.handle(envelope("run_command", PARAMS))
    fakes.scheduled[0][1]()
    assert bodies(client, "failed") == [
        {"status": "failed", "result_code": "command_not_started", "detail": "FileNotFoundError"}
    ]


def test_without_the_hook_it_fails_after_the_ack(tmp_path, fakes, client):
    outcome = make(tmp_path, fakes, client, run_command=None).handle(envelope("run_command", PARAMS))
    assert outcome.status == "failed"
    assert client.statuses() == ["acked", "failed"]
    assert fakes.scheduled == []


def test_an_agent_restart_while_it_runs_reports_interrupted_and_never_reruns(tmp_path, fakes, client):
    make(tmp_path, fakes, client, run_command=runner(fakes)).handle(envelope("run_command", PARAMS))
    restarted = make(tmp_path, fakes, client, run_command=runner(fakes))  # the thread died with the old process

    outcome = restarted.resume()

    assert outcome is not None and outcome.status == "failed"
    assert bodies(client, "failed") == [{"status": "failed", "result_code": "interrupted"}]
    assert fakes.calls == []


def test_a_lost_report_is_resent_without_running_it_again(tmp_path, fakes, client):
    client.fail["succeeded"] = errors.AgentApiError("down", status=503)
    executor = make(tmp_path, fakes, client, run_command=runner(fakes))
    executor.handle(envelope("run_command", PARAMS))
    fakes.scheduled[0][1]()
    assert executor.load_checkpoint() is not None

    executor.resume()

    first, second = bodies(client, "succeeded")
    assert first == second
    assert len(fakes.calls) == 1
    assert executor.load_checkpoint() is None


# --- the process runner (real processes; the agent targets Windows, the runner itself is portable) ---------------


def test_command_argv_for_cmd_passes_the_line_unescaped():
    argv, encoding = command_argv("cmd", 'echo "a & b" > out.txt')
    assert isinstance(argv, str)
    assert argv.endswith('cmd.exe" /d /s /c "echo "a & b" > out.txt"')
    assert encoding == "oem"


def test_command_argv_for_powershell_encodes_the_script():
    argv, encoding = command_argv("powershell", "Get-Service 'W32Time'")
    assert isinstance(argv, list) and argv[-2] == "-EncodedCommand"
    script = base64.b64decode(argv[-1]).decode("utf-16-le")
    assert script.endswith("Get-Service 'W32Time'")
    assert "OutputEncoding" in script
    assert encoding == "utf-8"


def test_command_argv_refuses_other_shells():
    with pytest.raises(ValueError):
        command_argv("bash", "ls")


py = sys.executable


def test_run_process_returns_exit_code_and_both_streams():
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
    result = run_process([py, "-c", code], 30)
    assert result["exit_code"] == 3
    assert result["stdout"].strip() == "out"
    assert result["stderr"].strip() == "err"
    assert result["is_timed_out"] is False
    assert result["is_truncated"] is False


def test_run_process_gives_no_input():
    result = run_process([py, "-c", "import sys; print(repr(sys.stdin.read()))"], 30)
    assert result["stdout"].strip() == "''"


@pytest.mark.skipif(sys.platform == "win32", reason="uses a POSIX child")
def test_run_process_kills_the_whole_tree_on_timeout(tmp_path):
    marker = tmp_path / "child-alive"
    child = tmp_path / "child.py"
    child.write_text(f"import time\ntime.sleep(3)\nopen({str(marker)!r}, 'w').close()\n")
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, {str(child)!r}])\n"
        "print('started', flush=True)\n"
        "time.sleep(60)\n"
    )
    code = parent
    began = time.monotonic()
    result = run_process([py, str(code)], 1)
    assert time.monotonic() - began < 10
    assert result["is_timed_out"] is True
    assert result["exit_code"] is None
    assert result["stdout"].strip() == "started"
    time.sleep(3.5)
    assert not marker.exists()  # the grandchild was killed too


def test_run_process_bounds_a_huge_output():
    result = run_process([py, "-c", "print('x' * 2_000_000)"], 30, max_stream_bytes=50_000, max_json_chars=20_000)
    assert result["exit_code"] == 0
    assert result["is_truncated"] is True
    assert len(result["stdout"]) <= 20_000
    assert result["stdout"].startswith("xxx")


def test_run_process_replaces_undecodable_bytes():
    result = run_process([py, "-c", "import sys; sys.stdout.buffer.write(b'ok \\xff')"], 30)
    assert result["stdout"] == "ok \ufffd"


def test_a_result_the_backend_refuses_is_dropped_and_the_command_closed(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client, run_command=runner(fakes))
    executor.handle(envelope("run_command", PARAMS))
    client.fail["succeeded"] = errors.AgentApiError("bad", status=400, code="validation_error")
    fakes.scheduled[0][1]()

    final = bodies(client, "failed")[0]
    assert final["result_code"] == "result_refused" and "result" not in final
    assert executor.load_checkpoint() is None


def test_a_finishing_thread_leaves_the_next_commands_checkpoint(tmp_path, fakes, client):
    """The main loop may resend the stored report and start the next command before the thread is done."""
    executor = make(tmp_path, fakes, client, run_command=runner(fakes))
    executor.handle(envelope("run_command", PARAMS))
    client.fail["succeeded"] = errors.BackendUnreachable("down")
    fakes.scheduled[0][1]()
    executor.resume()
    executor.handle(envelope("restart", {"delay_seconds": 30}))
    fakes.scheduled[0][1]()  # a late callback of the first command
    assert executor.load_checkpoint().action == "restart"


@pytest.mark.skipif(sys.platform == "win32", reason="uses sh")
def test_a_program_left_in_the_background_does_not_block_the_result():
    started = time.monotonic()
    result = run_process(["sh", "-c", "echo hi; sleep 30 &"], 20)
    assert time.monotonic() - started < 15
    assert result["stdout"] == "hi\n" and result["exit_code"] == 0 and not result["is_timed_out"]


@pytest.mark.skipif(sys.platform == "win32", reason="uses sh")
def test_output_before_a_timeout_is_kept():
    result = run_process(["sh", "-c", "echo early; exec sleep 30"], 1)
    assert result["is_timed_out"] and result["stdout"] == "early\n"


def test_nul_characters_are_removed_from_the_output():
    result = run_process([sys.executable, "-c", r"import sys; sys.stdout.write('a\0b')"], 20)
    assert result["stdout"] == "ab"
