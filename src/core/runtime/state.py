"""Atomic persisted runtime state shared between the running agent and CLI diagnostics.

Stored at ``<agent_home>/runtime_state.json``. Contains only non-secret operational telemetry:
lifecycle state, PID, version, heartbeat results, sync timestamps, outbox depth, and clock skew.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..agent_api.identity import atomic_write


class RunnerLifecycleState:
    STARTING = "starting"
    RUNNING = "running"
    DEGRADED = "degraded"
    AUTH_REJECTED = "auth_rejected"
    NOT_ENROLLED = "not_enrolled"
    DRAINING = "draining"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RuntimeState:
    mode: str = "daemon"  # "daemon" | "desktop"
    state: str = RunnerLifecycleState.STOPPED
    pid: int = 0
    agent_version: str = ""
    started_at: Optional[str] = None
    updated_at: Optional[str] = None
    last_heartbeat_at: Optional[str] = None
    last_heartbeat_ok: Optional[bool] = None
    last_heartbeat_error: Optional[str] = None
    consecutive_heartbeat_failures: int = 0
    last_policy_sync_at: Optional[str] = None
    last_license_sync_at: Optional[str] = None
    pending_session_logs: int = 0
    clock_skew_seconds: Optional[float] = None
    last_command_id: Optional[str] = None
    last_command_status: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RuntimeStateStore:
    """Atomically reads and writes ``runtime_state.json`` inside the agent state folder."""

    FILE_NAME = "runtime_state.json"

    def __init__(self, directory: str | os.PathLike[str]):
        self._dir = Path(directory)

    @property
    def path(self) -> Path:
        return self._dir / self.FILE_NAME

    def load(self) -> Optional[RuntimeState]:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return None
            known = set(RuntimeState.__dataclass_fields__)
            return RuntimeState(**{k: v for k, v in raw.items() if k in known})
        except (OSError, ValueError, TypeError):
            return None

    def save(self, state: RuntimeState) -> RuntimeState:
        stamped = replace(state, updated_at=datetime.now(timezone.utc).isoformat())
        self._dir.mkdir(parents=True, exist_ok=True)
        atomic_write(self.path, json.dumps(asdict(stamped), indent=2, sort_keys=True))
        return stamped

    def update(self, **changes: Any) -> RuntimeState:
        current = self.load() or RuntimeState()
        known = set(RuntimeState.__dataclass_fields__)
        filtered = {k: v for k, v in changes.items() if k in known}
        return self.save(replace(current, **filtered))
