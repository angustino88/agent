"""Wire body of ``POST /agent/license-checks/{key}/actions/report`` (lab-mango `core/agents/api/license_checks.py`).

One body per run of one check. When ``status`` is ``ok`` the license list is complete for that
check and carrier set, so licenses it no longer lists are gone; for any other status the backend
keeps the previous licenses and only records the failed run.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ..monitoring.devices import strip_control_chars
from .models import CheckResult, CheckStatus, LicenseObservation

MAX_DURATION_MS = 3_600_000


def _iso(value: datetime | None) -> str | None:
    return value.astimezone().isoformat() if value else None


def license_body(lic: LicenseObservation) -> dict:
    carrier: dict = {"type": lic.carrier_type}
    if lic.carrier_hardware_id:
        carrier["hardware_id"] = lic.carrier_hardware_id.to_body()
    if lic.carrier_equipment_uid:
        carrier["equipment_uid"] = strip_control_chars(lic.carrier_equipment_uid)[:64]
    body = {
        "observation_key": strip_control_chars(lic.observation_key)[:255],
        "vendor": strip_control_chars(lic.vendor)[:128],
        "product_code": strip_control_chars(lic.product_code)[:128],
        "product_name": strip_control_chars(lic.product_name)[:255],
        "carrier": carrier,
        "expires_at": _iso(lic.expires_at),
        "final_expires_at": _iso(lic.final_expires_at),
        "max_version": strip_control_chars(lic.max_version)[:64],
        "is_reactivatable": lic.is_reactivatable,
    }
    if lic.license_serial:
        body["license_serial"] = strip_control_chars(lic.license_serial)[:128]
    return body


def result_body(result: CheckResult, sequence: int) -> dict:
    duration_ms = max(0, min(MAX_DURATION_MS, int(result.duration_ms)))
    body = {
        "revision": result.revision,
        "sequence": sequence,
        "status": result.status,
        "started_at": result.started_at.astimezone().isoformat(),
        "reported_at": datetime.now(timezone.utc).isoformat(),
        "duration_ms": duration_ms,
        "is_complete": result.status == CheckStatus.OK,
        "licenses": [license_body(lic) for lic in result.licenses] if result.status == CheckStatus.OK else [],
    }
    if result.error_code:
        body["error"] = {
            "code": strip_control_chars(result.error_code)[:64],
            "message": strip_control_chars(result.error_message)[:512],
        }
    return body
