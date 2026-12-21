"""Signed backend commands (capability ``commands_v1``): verify, acknowledge, restart, report. Qt-free."""

from .envelope import (
    COMMAND_SIGNATURE_CONTEXT,
    CommandEnvelope,
    CommandRejected,
    RejectReason,
    command_message,
    verify_envelope,
)
from .executor import Checkpoint, CommandExecutor, CommandOutcome, Phase
from .keys import PinnedCommandKeys, tls_is_verified
from .os_hooks import boot_time, restart_windows, supports_commands
from .storage import commands_dir, prepare_commands_dir

__all__ = [
    "COMMAND_SIGNATURE_CONTEXT",
    "Checkpoint",
    "CommandEnvelope",
    "CommandExecutor",
    "CommandOutcome",
    "CommandRejected",
    "Phase",
    "PinnedCommandKeys",
    "RejectReason",
    "boot_time",
    "command_message",
    "commands_dir",
    "prepare_commands_dir",
    "restart_windows",
    "supports_commands",
    "tls_is_verified",
    "verify_envelope",
]
