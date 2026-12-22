"""The desktop app's identity on a computer that an administrator enrolled.

The app runs as whoever is signed in, so everyone who can sign in may read its key. Only administrators may change it:
an app started with administrator rights must not follow an identity that a user has planted. The registry below HKLM
gives exactly those rights, and unlike a folder in ProgramData it cannot hold a user's links.

On a computer enrolled by a normal user the identity stays in the shared folder, as before.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Optional

from .identity import AgentIdentity, IdentityStore, atomic_write, canonical_agent_uid
from .signing import AgentKey, b64url, b64url_decode

REGISTRY_KEY = r"SOFTWARE\LabMango\DesktopApp"
VALUE_NAME = "Identity"


def _read() -> str:
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY, 0, access) as key:
            return str(winreg.QueryValueEx(key, VALUE_NAME)[0])
    except OSError:
        return ""


def _write(text: str) -> None:
    if sys.platform != "win32":
        raise OSError("only Windows keeps the desktop app's identity in the registry")
    import winreg

    access = winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY, 0, access) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, text)


def _delete() -> None:
    if sys.platform != "win32":
        return
    import winreg

    try:
        winreg.DeleteKeyEx(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY, winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        pass


def save_managed(identity: AgentIdentity, key: AgentKey, *, ca_bundle: str = "") -> None:
    """Store identity and key as one value, so a reader never sees half of a change."""
    _write(json.dumps({"identity": asdict(identity), "key": b64url(key.private_bytes), "ca_bundle": ca_bundle}))


def load_managed() -> Optional[tuple[AgentIdentity, AgentKey]]:
    """The identity an administrator gave the app, or ``None``."""
    try:
        raw = json.loads(_read())
        known = AgentIdentity.__dataclass_fields__
        identity = AgentIdentity(**{name: value for name, value in raw["identity"].items() if name in known})
        identity = replace(identity, agent_uid=canonical_agent_uid(identity.agent_uid))
        key = AgentKey.from_private_bytes(b64url_decode(raw["key"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    if key.public_key_sha256 != identity.public_key_sha256:
        return None
    if raw.get("ca_bundle"):
        identity = replace(identity, extra={**identity.extra, "tls_verify": _own_ca_bundle(str(raw["ca_bundle"]))})
    return identity, key


def clear_managed() -> None:
    _delete()


def _own_ca_bundle(text: str) -> bool | str:
    """This user's copy of the CA bundle: ``requests`` needs a file, and the service's folder is closed to users."""
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "LabMango"
    path = folder / "ca-bundle.pem"
    try:
        if not path.is_file() or path.read_bytes() != text.encode("latin-1"):
            folder.mkdir(parents=True, exist_ok=True)
            atomic_write(path, text.encode("latin-1"))
    except OSError:
        return True
    return str(path)


class DesktopIdentityStore(IdentityStore):
    """The shared folder, unless an administrator gave the app an identity: then only that one counts."""

    @property
    def is_managed(self) -> bool:
        return load_managed() is not None

    def load(self) -> Optional[AgentIdentity]:
        managed = load_managed()
        return managed[0] if managed is not None else super().load()

    def load_key(self, identity: AgentIdentity) -> Optional[AgentKey]:
        managed = load_managed()
        if managed is not None:
            return managed[1] if managed[1].public_key_sha256 == identity.public_key_sha256 else None
        return super().load_key(identity)
