"""Structured logging and secret redaction for the Lab Mango agent runtime.

Every log record emitted by the agent passes through :class:`SecretRedactingFilter` so enrollment
grants (``eg_...``), request signatures, bearer tokens, and raw key material can never reach log
files or crash diagnostics.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

DEFAULT_MAX_BYTES = 10 * 1024 * 1024  # 10 MiB per rotating log file
DEFAULT_BACKUP_COUNT = 5

_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # One-time enrollment grants: eg_<token>
    (re.compile(r"\beg_[A-Za-z0-9_\-]{4,}\b"), "eg_[REDACTED]"),
    # HTTP Authorization bearer/basic tokens
    (re.compile(r"(?i)(Authorization\s*[:=]\s*(?:Bearer|Basic|Token)\s+)[^\s,;\"']+"), r"\1[REDACTED]"),
    # Signed agent header values if ever dumped
    (re.compile(r"(?i)(X-Agent-Signature\s*[:=]\s*['\"]?)[A-Za-z0-9_\-=+/]{8,}"), r"\1[REDACTED]"),
    # Explicit grant/private_key JSON or key=value pairs
    (
        re.compile(r'(?i)(["\']?(?:grant|private_key|api_key|password|secret)["\']?\s*[:=]\s*["\']?)([^\s"\',}]+)'),
        r"\1[REDACTED]",
    ),
    # PEM private key blocks
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED PRIVATE KEY]",
    ),
)


def redact_secrets(text: str) -> str:
    """Scrub enrollment grants, signatures, bearer tokens, and private keys from *text*."""
    if not text:
        return text
    result = text
    for pattern, replacement in _REDACT_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class SecretRedactingFilter(logging.Filter):
    """Logging filter that redacts sensitive tokens before any handler formats the record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = redact_secrets(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            if isinstance(record.msg, str):
                record.msg = redact_secrets(record.msg)
        return True


class JsonLineFormatter(logging.Formatter):
    """Compact JSON-lines formatter suitable for log shippers (Loki, Fluent Bit, Splunk)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "pid": record.process,
            "thread": record.threadName,
            "msg": redact_secrets(record.getMessage()),
        }
        event = getattr(record, "event", None)
        if event:
            payload["event"] = str(event)
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict) and fields:
            payload["fields"] = {k: redact_secrets(str(v)) if isinstance(v, str) else v for k, v in fields.items()}
        if record.exc_info:
            payload["exc"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_agent_logging(
    log_dir: str | os.PathLike[str],
    *,
    logger_name: str = "labmango.runner",
    level: str = "INFO",
    json_logs: bool = False,
    console: bool = True,
    max_bytes: int = DEFAULT_MAX_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
    file_name: str = "agent.log",
) -> tuple[logging.Logger, Optional[Path]]:
    """Configure rotating file + optional console logging with secret redaction.

    Returns ``(logger, log_file_path)``. If the log directory is not writable, falls back to
    console-only logging instead of crashing startup.
    """
    logger = logging.getLogger(logger_name)
    numeric_level = getattr(logging, str(level or "INFO").upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    for existing in list(logger.handlers):
        try:
            existing.flush()
            existing.close()
        except Exception:
            pass
        logger.removeHandler(existing)

    redactor = SecretRedactingFilter()
    formatter: logging.Formatter = (
        JsonLineFormatter()
        if json_logs
        else logging.Formatter("[%(asctime)s] [%(levelname)s] [pid=%(process)d] %(message)s", "%Y-%m-%d %H:%M:%S")
    )

    log_path: Optional[Path] = None
    try:
        target_dir = Path(log_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        log_path = target_dir / file_name
        file_handler = RotatingFileHandler(log_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.addFilter(redactor)
        logger.addHandler(file_handler)
    except OSError:
        log_path = None

    if console or log_path is None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(redactor)
        logger.addHandler(stream_handler)

    return logger, log_path
