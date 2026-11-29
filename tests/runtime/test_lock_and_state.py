import os

import pytest

from src.core.runtime import (
    AlreadyRunningError,
    ProcessLock,
    RunnerLifecycleState,
    RuntimeState,
    RuntimeStateStore,
    inspect_lock,
    is_pid_alive,
)


def test_process_lock_acquires_blocks_second_instance_and_releases(tmp_path):
    lock_path = tmp_path / "runner.lock"
    first = ProcessLock(lock_path, mode="daemon", version="2.8.0")
    meta = first.acquire()

    assert meta.pid == os.getpid()
    assert meta.mode == "daemon"
    assert meta.version == "2.8.0"

    locked, inspected = inspect_lock(lock_path)
    assert locked is True
    assert inspected is not None and inspected.pid == os.getpid()

    second = ProcessLock(lock_path, mode="daemon", version="2.8.0")
    with pytest.raises(AlreadyRunningError) as caught:
        second.acquire()
    assert caught.value.owner is not None and caught.value.owner.pid == os.getpid()

    first.release()
    locked_after, _ = inspect_lock(lock_path)
    assert locked_after is False

    # Re-acquiring succeeds once released
    with second as meta2:
        assert meta2.pid == os.getpid()


def test_is_pid_alive_detects_current_process_and_invalid_pids():
    assert is_pid_alive(os.getpid()) is True
    assert is_pid_alive(0) is False
    assert is_pid_alive(-1) is False


def test_runtime_state_store_round_trip_and_corrupt_recovery(tmp_path):
    store = RuntimeStateStore(tmp_path)
    assert store.load() is None

    saved = store.save(
        RuntimeState(
            mode="daemon",
            state=RunnerLifecycleState.RUNNING,
            pid=1234,
            agent_version="2.8.0",
            last_heartbeat_ok=True,
        )
    )
    assert saved.updated_at is not None

    loaded = store.load()
    assert loaded is not None
    assert loaded.state == RunnerLifecycleState.RUNNING
    assert loaded.pid == 1234

    updated = store.update(state=RunnerLifecycleState.DEGRADED, consecutive_heartbeat_failures=2)
    assert updated.state == RunnerLifecycleState.DEGRADED
    assert updated.consecutive_heartbeat_failures == 2
    assert updated.pid == 1234

    # Corrupt file returns None instead of crashing
    store.path.write_text("{broken json", encoding="utf-8")
    assert store.load() is None
