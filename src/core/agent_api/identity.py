"""Persistent agent identity: non-secret state on disk, private key in a key store.

The identity file never contains the grant or the private key. The private key lives in a
:class:`KeyStore`; the OS keystore (``keyring``: Windows Credential Manager, macOS Keychain,
Secret Service) is preferred and the file store is a software fallback.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Optional, Protocol

from ..winsys import service_home, system_tool
from .signing import AgentKey, b64url, b64url_decode

KEYRING_SERVICE = "labmango_agent"


APP_KEY_FOLDER = "app_keys"


def canonical_agent_uid(value: str) -> str:
    """The backend compares the header to ``str(UUID(...))``: lowercase, hyphenated."""
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, AttributeError) as error:
        raise ValueError("Agent UID must be a UUID.") from error


class IdentityState:
    PENDING = "pending"  # key generated and journaled, enrollment not confirmed yet
    ENROLLED = "enrolled"


@dataclass(frozen=True)
class AgentIdentity:
    agent_uid: str
    backend_url: str
    backend_key: str
    key_storage: str
    public_key_sha256: str
    state: str = IdentityState.PENDING
    agent_version: str = ""
    enrolled_at: Optional[str] = None
    extra: dict = field(default_factory=dict)

    @property
    def is_enrolled(self) -> bool:
        return self.state == IdentityState.ENROLLED

    def enrolled(self, enrolled_at: Optional[str]) -> "AgentIdentity":
        return replace(self, state=IdentityState.ENROLLED, enrolled_at=enrolled_at)


# --------------------------------------------------------------------------- key stores


class KeyStore(Protocol):
    storage_tier: str  # backend KeyStorageEnum: "tpm" | "os_keystore" | "software"

    def load(self, agent_uid: str) -> Optional[AgentKey]: ...

    def save(self, agent_uid: str, key: AgentKey) -> None: ...

    def delete(self, agent_uid: str) -> None: ...


class KeyringKeyStore:
    """Private key in the OS credential store via ``keyring``."""

    storage_tier = "os_keystore"

    def __init__(self, service: str = KEYRING_SERVICE):
        import keyring  # imported lazily: optional on non-desktop hosts

        self._keyring = keyring
        self._service = service

    @staticmethod
    def _name(agent_uid: str) -> str:
        return f"agent_key:{agent_uid}"

    def load(self, agent_uid: str) -> Optional[AgentKey]:
        value = self._keyring.get_password(self._service, self._name(agent_uid))
        return AgentKey.from_private_bytes(b64url_decode(value)) if value else None

    def save(self, agent_uid: str, key: AgentKey) -> None:
        self._keyring.set_password(self._service, self._name(agent_uid), b64url(key.private_bytes))

    def delete(self, agent_uid: str) -> None:
        try:
            self._keyring.delete_password(self._service, self._name(agent_uid))
        except Exception:
            pass


class FileKeyStore:
    """Software fallback: one raw key file per identity, owner-only permissions where supported."""

    storage_tier = "software"

    def __init__(self, directory: str | os.PathLike, *, for_service: bool = False):
        """``for_service``: only SYSTEM and administrators get rights, not the account that runs this."""
        self._dir = Path(directory)
        self._for_service = for_service

    def _path(self, agent_uid: str) -> Path:
        return self._dir / f"{agent_uid}.key"

    def load(self, agent_uid: str) -> Optional[AgentKey]:
        path = self._path(agent_uid)
        if not path.exists():
            return None
        return AgentKey.from_private_bytes(b64url_decode(path.read_text(encoding="ascii").strip()))

    def save(self, agent_uid: str, key: AgentKey) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(self._dir, 0o700)
        if os.name == "nt":
            _restrict_windows_acl(self._dir, include_user=not self._for_service)  # first: the file inherits it
        key_path = self._path(agent_uid)
        atomic_write(key_path, b64url(key.private_bytes), private=True)
        if os.name == "nt" and self._for_service:
            # An owner can always change the rights, and the owner is whoever enrolled.
            _icacls(str(self._dir), "/setowner", "*S-1-5-32-544", "/T")
            _icacls(str(self._dir), "/remove", "*S-1-3-4", "/T")  # OWNER RIGHTS

    def delete(self, agent_uid: str) -> None:
        try:
            self._path(agent_uid).unlink()
        except FileNotFoundError:
            pass


class AppKeyStore(FileKeyStore):
    """The desktop app's own key, readable by everyone who can sign in to this computer: the app runs as any of
    them. It can report and handle bookings, but the backend refuses it on the command routes."""

    def save(self, agent_uid: str, key: AgentKey) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        atomic_write(self._path(agent_uid), b64url(key.private_bytes))


def _restrict_windows_acl(folder: Path, *, include_user: bool) -> None:
    """Best-effort Windows ACL tightening of a key folder: SYSTEM, Administrators, and maybe the current user."""
    import getpass

    grants = ["*S-1-5-18:(OI)(CI)(F)", "*S-1-5-32-544:(OI)(CI)(F)"]  # SYSTEM, BUILTIN\Administrators
    try:
        user = getpass.getuser() if include_user else ""
        if user:
            grants.append(f"{user}:(OI)(CI)(F)")
    except Exception:
        pass
    _icacls(str(folder), "/inheritance:r", *(part for grant in grants for part in ("/grant:r", grant)))


def _icacls(*arguments: str) -> None:
    import subprocess

    try:
        subprocess.run([system_tool("icacls.exe"), *arguments], capture_output=True, timeout=10, check=False)
    except OSError:
        pass


def default_key_store(fallback_dir: str | os.PathLike) -> KeyStore:
    """OS keystore when a usable backend exists, otherwise the file store."""
    try:
        import keyring
        from keyring.backends import fail

        if not isinstance(keyring.get_keyring(), fail.Keyring):
            return KeyringKeyStore()
    except Exception:
        pass
    return FileKeyStore(fallback_dir)


# --------------------------------------------------------------------------- identity store


class IdentityStore:
    """Reads and writes ``identity.json`` atomically and pairs it with a key store."""

    FILE_NAME = "identity.json"

    def __init__(self, directory: str | os.PathLike, key_store: Optional[KeyStore] = None):
        self._dir = Path(directory)
        self._key_store = key_store or default_key_store(self._dir / "keys")

    @property
    def directory(self) -> Path:
        return self._dir

    @property
    def key_store(self) -> KeyStore:
        return self._key_store

    @property
    def path(self) -> Path:
        return self._dir / self.FILE_NAME

    def load(self) -> Optional[AgentIdentity]:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            known = {f for f in AgentIdentity.__dataclass_fields__}
            identity = AgentIdentity(**{k: v for k, v in raw.items() if k in known})
            # The UID names key files, and users can write the desktop app's identity file.
            return replace(identity, agent_uid=canonical_agent_uid(identity.agent_uid))
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def save(self, identity: AgentIdentity) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        atomic_write(self.path, json.dumps(asdict(identity), indent=2, sort_keys=True))

    def load_key(self, identity: AgentIdentity) -> Optional[AgentKey]:
        """The identity's key from the configured store, else from the file fallback.

        Enrollment and the app may pick different stores (e.g. the OS keystore was unavailable to
        one of them); either is accepted, but only a key matching the enrolled public key is used.
        """
        stores = [self._key_store]
        if not isinstance(self._key_store, FileKeyStore):
            stores.append(FileKeyStore(self._dir / "keys"))
        stores.append(AppKeyStore(self._dir / APP_KEY_FOLDER))
        for store in stores:
            key = store.load(identity.agent_uid)
            if key is not None and key.public_key_sha256 == identity.public_key_sha256:
                return key
        return None

    def save_key(self, agent_uid: str, key: AgentKey) -> None:
        self._key_store.save(agent_uid, key)

    def clear(self) -> None:
        identity = self.load()
        if identity is not None:
            self._key_store.delete(identity.agent_uid)
            FileKeyStore(self._dir / "keys").delete(identity.agent_uid)
            AppKeyStore(self._dir / APP_KEY_FOLDER).delete(identity.agent_uid)
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


def atomic_write(path: Path, text: str, *, private: bool = False) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        if private and os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def service_identity_store() -> IdentityStore:
    """The Windows service's identity. The key is a file there, not in the OS keystore: that one belongs to an
    account, so what an administrator stores at enrollment SYSTEM could not read."""
    home = service_home()
    return IdentityStore(home, key_store=FileKeyStore(home / "keys", for_service=True))


def default_agent_home(app_name: str = "LabMango") -> Path:
    """Machine-wide agent state folder of the desktop app and ``run``. The Windows service has its own
    (``winsys.service_home``), because users can write this one.

    ``LABMANGO_AGENT_HOME`` overrides it. Windows: ``%PROGRAMDATA%\\<app>\\agent``; elsewhere
    ``/var/lib/<app>/agent`` when writable, else ``~/.<app>/agent``.
    """
    override = os.environ.get("LABMANGO_AGENT_HOME")
    if override:
        return Path(override)
    if os.name == "nt":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / app_name / "agent"
    system = Path("/var/lib") / app_name.lower() / "agent"
    if os.access(system.parent if system.parent.exists() else Path("/var/lib"), os.W_OK):
        return system
    return Path.home() / f".{app_name.lower()}" / "agent"
