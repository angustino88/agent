"""Command verify keys pinned on this computer (design decision D2).

``<agent_home>/commands/command_keys.json`` holds ``{"keys": [{"key_id", "public_key"}], "source", "backend_key",
"pinned_at"}``. Only the service's home (``winsys.service_home``) is trusted: no user can write it.
Trusted sources, in order:

* ``installer``: the signed installer writes the file before the first start;
* ``enrollment``: the enrollment response (``command_verify_keys``), over a verified TLS connection;
* ``tls_fetch``: one ``GET /agent/command-keys`` by an enrolled agent, over a verified TLS connection, only
  while nothing is pinned.

A pinned set is never replaced by a fetch, so a compromised web backend cannot swap in its own key. Key
rotation: the backend serves the old and the new key together; agents that pinned only the old one are
re-pinned by re-enrollment or a new installer. ``/agent/info`` is never used (it is unauthenticated).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from ..agent_api.identity import atomic_write
from .envelope import load_public_key

FILE_NAME = "command_keys.json"


def tls_is_verified(verify: Any) -> bool:
    """``requests`` ``verify``: ``True`` or a CA bundle path verifies; ``False`` (or empty) does not."""
    return verify is True or (isinstance(verify, str) and bool(verify.strip()))


def _valid(keys: Iterable[Any]) -> dict[str, str]:
    valid: dict[str, str] = {}
    for item in keys or ():
        if not isinstance(item, Mapping):
            continue
        key_id, public = item.get("key_id"), item.get("public_key")
        if not isinstance(key_id, str) or not key_id or not isinstance(public, str):
            continue
        try:
            load_public_key(public)
        except ValueError:
            continue
        valid[key_id] = public
    return valid


class PinnedCommandKeys:
    def __init__(self, directory: str | Path, *, backend_key: str = "", logger: Any = None):
        """With ``backend_key``, keys pinned for another backend are ignored (and may be replaced)."""
        self._path = Path(directory) / FILE_NAME
        self._backend_key = backend_key
        self._logger = logger

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict[str, str]:
        """``{key_id: public_key}``; empty when nothing (valid) is pinned."""
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            if self._logger is not None:
                self._logger.error("[Commands] %s is unreadable; no command key is trusted.", self._path)
            return {}
        if not isinstance(raw, dict):
            return {}
        # The installer's file names no backend: it is written before enrollment, by an administrator.
        bound_to = raw.get("backend_key")
        if bound_to and self._backend_key and bound_to != self._backend_key:
            return {}
        return _valid(raw.get("keys"))

    def source(self) -> Optional[str]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return raw.get("source") if isinstance(raw, dict) else None

    def pin(self, keys: Iterable[Any], *, source: str, replace: bool = False) -> bool:
        """Pin ``keys``; without ``replace`` only when nothing is pinned yet. Returns True when written."""
        valid = _valid(keys)
        if not valid or (self.load() and not replace):
            return False
        self._path.parent.mkdir(parents=True, exist_ok=True)
        document = {
            "keys": [{"key_id": key_id, "public_key": public} for key_id, public in sorted(valid.items())],
            "source": source,
            "backend_key": self._backend_key,
            "pinned_at": datetime.now(timezone.utc).isoformat(),
        }
        atomic_write(self._path, json.dumps(document, indent=2, sort_keys=True))
        if self._logger is not None:
            self._logger.info("[Commands] Pinned command key(s) %s from %s.", ", ".join(sorted(valid)), source)
        return True
