"""Enrollment: redeem a one-time grant with a locally generated Ed25519 key.

Workflow (backend ``POST /agent/enrollments``):

1. ``GET /agent/info`` gives the ``backend_key`` that the proof binds to.
2. Generate a key, journal it with a *pending* identity *before* sending, so a lost response is
   retried with the same key instead of silently creating another installation.
3. Send grant, public key and proof. On ``201`` mark the identity enrolled.

The grant is never written to disk or logs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

from . import errors
from .client import AgentApiClient
from .identity import AgentIdentity, IdentityState, IdentityStore, canonical_agent_uid
from .signing import AgentKey, enrollment_message

GRANT_PREFIX = "eg_"
MAX_CLOCK_SKEW_S = 300  # the backend refuses requests signed further off than this
REQUIRED_CAPABILITIES = ("enrollment", "request_signature_v1")


class AlreadyEnrolled(errors.AgentApiError):
    """This computer already holds an identity: one the backend accepts (``already_enrolled``), or another agent's."""


def enroll(
    store: IdentityStore,
    *,
    backend_url: str,
    agent_uid: str,
    grant: str,
    agent_version: str,
    fingerprint: str = "",
    verify: bool | str = True,
    extra: Optional[dict] = None,
    before_save: Optional[Callable[[], None]] = None,
    client_factory: Callable[..., AgentApiClient] = AgentApiClient,
    logger: Optional[object] = None,
) -> AgentIdentity:
    """Redeem ``grant``. ``extra`` is stored with the identity; ``before_save`` runs once the backend has answered
    and before anything is stored or the grant is used.

    An identity this computer already has for the same agent is kept while the backend accepts its key. Issuing a new
    grant ends that key ("Re-enroll" in the web app); then the grant is used, with a new key.
    """
    agent_uid = canonical_agent_uid(agent_uid)
    grant = (grant or "").strip()
    if not grant.startswith(GRANT_PREFIX):
        raise errors.EnrollmentRejected("Enrollment grant is invalid.", status=None, code="invalid_grant")
    if not agent_version.strip():
        raise ValueError("Agent version is required.")

    backend_url = backend_url.rstrip("/")
    client = client_factory(backend_url, verify=verify, logger=logger)
    try:
        info = client.get_info()
        missing = [cap for cap in REQUIRED_CAPABILITIES if not info.supports(cap)]
        if missing:
            raise errors.AgentApiError(f"Backend does not support: {', '.join(missing)}", code="unsupported_backend")
        if not info.backend_key:
            raise errors.AgentApiError("Backend did not report its backend_key.", code="unsupported_backend")

        existing = store.load()
        key: Optional[AgentKey] = None
        if existing is not None and existing.is_enrolled:
            if existing.agent_uid != agent_uid or existing.backend_key != info.backend_key:
                raise AlreadyEnrolled(
                    f"This computer is enrolled as agent {existing.agent_uid} on {existing.backend_key}; "
                    "unenroll first.",
                    code="enrolled_as_another",
                )
            if _is_accepted(client, existing, store.load_key(existing), agent_version, info.server_time):
                raise AlreadyEnrolled("This computer is already enrolled as this agent.", code="already_enrolled")
        elif existing is not None and existing.agent_uid == agent_uid and existing.backend_key == info.backend_key:
            key = store.load_key(existing)  # resume an interrupted enrollment with the same key
        elif existing is not None:
            store.clear()  # abandoned pending enrollment for another identity/backend

        if before_save is not None:
            before_save()
        if key is None:
            key = AgentKey.generate()
            store.save_key(agent_uid, key)
        identity = AgentIdentity(
            agent_uid=agent_uid,
            backend_url=backend_url,
            backend_key=info.backend_key,
            key_storage=store.key_store.storage_tier,
            public_key_sha256=key.public_key_sha256,
            state=IdentityState.PENDING,
            agent_version=agent_version,
            extra=dict(extra or {}),
        )
        store.save(identity)

        proof = key.sign(
            enrollment_message(
                backend_id=info.backend_key,
                agent_uid=agent_uid,
                grant=grant,
                public_key_der=key.public_key_der,
            )
        )
        enrolled = client.enroll(
            grant=grant,
            public_key=key.public_key_b64url,
            proof=proof,
            key_storage=identity.key_storage,
            agent_version=agent_version,
            fingerprint=fingerprint,
        )
        if enrolled.agent_uid and enrolled.agent_uid != agent_uid:
            raise errors.AgentApiError("Backend enrolled a different agent UID.", code="identity_mismatch")
        identity = identity.enrolled(enrolled.enrolled_at)
        store.save(identity)
        _pin_command_keys(
            store, enrolled.command_verify_keys, backend_key=info.backend_key, verify=verify, logger=logger
        )
        return identity
    finally:
        client.close()


def _is_accepted(
    client: AgentApiClient,
    identity: AgentIdentity,
    key: Optional[AgentKey],
    agent_version: str,
    server_time: Optional[datetime],
) -> bool:
    """Whether the backend still accepts the stored key. Any answer but yes or no is raised, so that a passing
    problem never costs this computer a key that works."""
    if key is None:
        return False
    client.set_credentials(identity, key)
    try:
        client.heartbeat(agent_version=agent_version)
        return True
    except errors.Unauthenticated as error:
        if error.status != 401:  # a proxy's 403, for example, says nothing about the key
            raise
        if server_time is not None:
            skew = (datetime.now(timezone.utc) - server_time).total_seconds()
            if abs(skew) > MAX_CLOCK_SKEW_S:
                raise errors.AgentApiError(
                    f"This computer's clock is {skew:.0f} s off, so the backend refuses its key; set the clock first.",
                    code="clock_skew",
                ) from None
        return False
    finally:
        client.set_credentials(None, None)


def _pin_command_keys(
    store: IdentityStore, keys: tuple, *, backend_key: str, verify: bool | str, logger: Optional[object]
) -> None:
    """Pin the enrollment response's command keys, only over verified TLS (design D2). New enrollment replaces."""
    from ..commands.keys import PinnedCommandKeys, tls_is_verified
    from ..commands.storage import commands_dir

    if not keys:
        return
    if not tls_is_verified(verify):
        if logger is not None:
            logger.warning("[Commands] TLS verification is off: command keys from enrollment are not pinned.")
        return
    try:
        PinnedCommandKeys(commands_dir(store.directory), backend_key=backend_key, logger=logger).pin(
            keys, source="enrollment", replace=True
        )
    except OSError as error:
        if logger is not None:
            logger.warning("[Commands] Command keys not pinned: %s", error)


def load_credentials(store: IdentityStore) -> tuple[Optional[AgentIdentity], Optional[AgentKey]]:
    """Return the enrolled identity and its key, or ``(identity_or_None, None)`` when unusable."""
    identity = store.load()
    if identity is None or not identity.is_enrolled:
        return identity, None
    return identity, store.load_key(identity)
