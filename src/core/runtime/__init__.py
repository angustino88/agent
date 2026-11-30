"""Production runtime primitives for running the Lab Mango agent headlessly or as a service.

Qt-free and cross-platform (Windows, Linux, macOS).
"""

from .backoff import FailureTracker, RetryPolicy, jittered_interval
from .doctor import DiagnosticCheck, DiagnosticReport, run_diagnostics
from .lock import AlreadyRunningError, LockMetadata, ProcessLock, inspect_lock, is_pid_alive
from .logging_utils import JsonLineFormatter, SecretRedactingFilter, configure_agent_logging, redact_secrets
from .runner import AgentRunner, CycleSummary, RunnerConfig, compute_clock_skew_seconds
from .service import (
    CommandResult,
    LaunchdServiceBackend,
    ServiceError,
    ServiceStatus,
    SystemdServiceBackend,
    WindowsServiceBackend,
    get_service_backend,
)
from .state import RunnerLifecycleState, RuntimeState, RuntimeStateStore

__all__ = [
    "AgentRunner",
    "AlreadyRunningError",
    "CommandResult",
    "CycleSummary",
    "DiagnosticCheck",
    "DiagnosticReport",
    "FailureTracker",
    "JsonLineFormatter",
    "LaunchdServiceBackend",
    "LockMetadata",
    "ProcessLock",
    "RetryPolicy",
    "RunnerConfig",
    "RunnerLifecycleState",
    "RuntimeState",
    "RuntimeStateStore",
    "SecretRedactingFilter",
    "ServiceError",
    "ServiceStatus",
    "SystemdServiceBackend",
    "WindowsServiceBackend",
    "compute_clock_skew_seconds",
    "configure_agent_logging",
    "get_service_backend",
    "inspect_lock",
    "is_pid_alive",
    "jittered_interval",
    "redact_secrets",
    "run_diagnostics",
]
