"""Linux sysfs USB device scanner (``/sys/bus/usb/devices``).

Produces canonical :class:`~src.core.monitoring.devices.ObservedDevice` instances using the exact
``USB\\VID_<XXXX>&PID_<YYYY>\\<SERIAL_OR_PORT>`` PnP ID format the Lab Mango backend expects:

- When a USB device reports a hardware ``serial`` in sysfs, its PnP ID is
  ``USB\\VID_<VID>&PID_<PID>\\<SERIAL>`` — portable across Windows and Linux.
- When no serial is present, the last segment encodes the bus/port path with ``&``
  (e.g. ``USB\\VID_<VID>&PID_<PID>\\BUS1&1-2.3``), matching Windows' port-bound semantics
  (:func:`~src.core.monitoring.devices.is_port_bound`).

Pure Python stdlib (no ``pyudev`` or Qt required).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from .devices import ObservedDevice, pnp_device, strip_control_chars

DEFAULT_SYSFS_USB_ROOT = Path("/sys/bus/usb/devices")


def _read_attr(device_dir: Path, name: str) -> str:
    try:
        return strip_control_chars((device_dir / name).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""


def _is_usb_device_dir(name: str) -> bool:
    """True for physical USB device nodes (e.g. ``1-2``, ``1-2.3``), skipping interfaces (``1-2:1.0``) and root hubs (``usb1``)."""
    if not name or ":" in name or name.startswith("usb"):
        return False
    return "-" in name


def build_linux_usb_pnp_id(vid: str, pid: str, *, serial: str = "", port_path: str = "") -> str:
    """Build a canonical backend-compatible PnP ID from USB VID/PID and serial or port."""
    vid_norm = strip_control_chars(vid).upper().zfill(4)
    pid_norm = strip_control_chars(pid).upper().zfill(4)
    if not vid_norm or not pid_norm:
        return ""
    serial_norm = strip_control_chars(serial).replace("\\", "_").replace("/", "_")
    if serial_norm:
        instance = serial_norm
    else:
        # Include '&' so is_port_bound() recognizes devices without a hardware serial.
        port_clean = strip_control_chars(port_path or "0").replace("\\", "_").replace("/", "_")
        instance = f"PORT&{port_clean}"
    return f"USB\\VID_{vid_norm}&PID_{pid_norm}\\{instance}"


def scan_sysfs_usb(sysfs_root: str | os.PathLike[str] = DEFAULT_SYSFS_USB_ROOT) -> dict[str, ObservedDevice]:
    """Scan Linux ``/sys/bus/usb/devices`` and return ``{observation_key: ObservedDevice}``."""
    root = Path(sysfs_root)
    if not root.is_dir():
        return {}

    found: dict[str, ObservedDevice] = {}
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return {}

    for entry in entries:
        if not _is_usb_device_dir(entry.name) or not entry.is_dir():
            continue
        vid = _read_attr(entry, "idVendor")
        pid = _read_attr(entry, "idProduct")
        if not vid or not pid:
            continue
        # Skip USB hubs (device class 09) so discovery surfaces lab instruments rather than internal hubs.
        dev_class = _read_attr(entry, "bDeviceClass").lower()
        if dev_class == "09":
            continue

        serial = _read_attr(entry, "serial")
        manufacturer = _read_attr(entry, "manufacturer")
        product = _read_attr(entry, "product")
        pnp_id = build_linux_usb_pnp_id(vid, pid, serial=serial, port_path=entry.name)
        name = _format_device_name(manufacturer, product, vid, pid)
        device = pnp_device(pnp_id, name=name, interface_name="USB")
        if device is not None:
            found[device.observation_key] = device
    return found


def _format_device_name(manufacturer: str, product: str, vid: str, pid: str) -> str:
    if product and manufacturer and not product.lower().startswith(manufacturer.lower()):
        return f"{manufacturer} {product}"
    if product:
        return product
    if manufacturer:
        return f"{manufacturer} ({vid.upper()}:{pid.upper()})"
    return f"USB Device {vid.upper()}:{pid.upper()}"


def default_usb_scanner() -> Optional[dict[str, ObservedDevice]]:
    """Convenience helper returning the Linux sysfs scan on POSIX or None on non-Linux hosts."""
    if os.name != "posix" or not DEFAULT_SYSFS_USB_ROOT.is_dir():
        return None
    return scan_sysfs_usb()
