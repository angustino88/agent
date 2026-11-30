"""Cross-platform host hardware/OS/disk/network collector and state reporter (Qt-free).

Collects the computing profile snapshot sent to ``PATCH /agent/equipment/computing-profile``:
- ``os_name``: OS display name
- ``ip_address``: dynamically detected non-loopback IPv4 (prefers the interface routing toward the backend)
- ``disk_usage``: list of mounted partition usage stats (GB and percent)
- ``system_info``: bounded allowlisted hardware/OS/memory/GPU/network/battery dictionary
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import platform
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from ..agent_api import errors
from ..agent_api.client import AgentApiClient

try:
    import psutil  # type: ignore[import-not-found]
except ImportError:
    psutil = None

try:
    import wmi  # type: ignore[import-not-found]
except ImportError:
    wmi = None

DEFAULT_STATE_RESEND_SECONDS = 1800.0  # resend unchanged snapshot every 30 min


def _read_text(path: str | Path) -> str | None:
    try:
        value = Path(path).read_text(encoding="utf-8", errors="replace").strip()
        return value or None
    except OSError:
        return None


def _parse_os_release(path: str | Path = "/etc/os-release") -> dict[str, str]:
    info: dict[str, str] = {}
    text = _read_text(path)
    if not text:
        return info
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        info[key.strip()] = value.strip().strip('"').strip("'")
    return info


def _linux_cpu_model() -> str | None:
    text = _read_text("/proc/cpuinfo")
    if text:
        for line in text.splitlines():
            if line.lower().startswith("model name") and ":" in line:
                return line.split(":", 1)[1].strip()
    return platform.processor() or None


def _linux_gpus() -> list[dict[str, Any]]:
    try:
        completed = subprocess.run(
            ["lspci"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    gpus: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        lower = line.lower()
        if "vga compatible controller" in lower or "3d controller" in lower or "display controller" in lower:
            desc = line.split(":", 2)[-1].strip()
            gpus.append(
                {
                    "name": desc[:255],
                    "driver_version": None,
                    "video_processor": desc[:255],
                    "memory_mb": None,
                }
            )
    return gpus[:16]


def _parse_wmi_date(wmi_date: Any) -> Optional[str]:
    if not wmi_date:
        return None
    text = str(wmi_date)
    try:
        dt = datetime.strptime(text.split(".")[0], "%Y%m%d%H%M%S")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return text[:64]


def _safe_int(value: Any, *, min_value: int | None = None) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if min_value is not None and parsed < min_value:
        return None
    return parsed


def _safe_str(value: Any, max_len: int) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text[:max_len] if text else None


def _is_usable_ipv4(addr: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(addr.strip())
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def _probe_udp_source_ip(host: str, port: int) -> Optional[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((host, port))
        candidate = sock.getsockname()[0]
        return candidate if _is_usable_ipv4(candidate) else None
    except OSError:
        return None
    finally:
        sock.close()


def detect_primary_ipv4(backend_url: str = "") -> Optional[str]:
    """Detect the computer's current non-loopback IPv4 address.

    Prefers the interface routing toward ``backend_url`` (works on isolated lab VLANs without
    internet), then falls back to ``8.8.8.8:80``, and finally to the first usable IPv4 interface
    reported by ``psutil.net_if_addrs()``.
    """
    if backend_url:
        parsed = urllib.parse.urlparse(backend_url)
        if parsed.hostname:
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            ip = _probe_udp_source_ip(parsed.hostname, port)
            if ip:
                return ip
    ip = _probe_udp_source_ip("8.8.8.8", 80)
    if ip:
        return ip
    if psutil is not None:
        try:
            stats = psutil.net_if_stats()
            for iface, addrs in psutil.net_if_addrs().items():
                if iface in stats and not stats[iface].isup:
                    continue
                for entry in addrs:
                    if entry.family == socket.AF_INET and _is_usable_ipv4(entry.address):
                        return entry.address
        except Exception:
            pass
    return None


def detect_primary_mac(ipv4: Optional[str] = None) -> Optional[str]:
    """Return the MAC address of the interface holding ``ipv4``, else the first active link interface."""
    if psutil is not None:
        try:
            if_addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
        except Exception:
            return None
        if ipv4:
            for iface, addrs in if_addrs.items():
                if any(a.family == socket.AF_INET and a.address == ipv4 for a in addrs):
                    for entry in addrs:
                        if entry.family == psutil.AF_LINK and entry.address and entry.address != "00:00:00:00:00:00":
                            return entry.address.replace("-", ":").upper()[:64]
        for iface, addrs in if_addrs.items():
            if iface in stats and not stats[iface].isup:
                continue
            for entry in addrs:
                if entry.family == psutil.AF_LINK and entry.address and entry.address != "00:00:00:00:00:00":
                    return entry.address.replace("-", ":").upper()[:64]
        return None

    # Stdlib fallback on Linux sysfs when psutil is not installed
    net_dir = Path("/sys/class/net")
    if net_dir.is_dir():
        for iface_dir in sorted(net_dir.iterdir()):
            if iface_dir.name == "lo":
                continue
            addr = _read_text(iface_dir / "address")
            if addr and addr != "00:00:00:00:00:00":
                return addr.replace("-", ":").upper()[:64]
    return None


def _windows_secure_boot() -> Optional[bool]:
    if os.name != "nt":
        return None
    try:
        import winreg  # type: ignore[import-not-found]

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\SecureBoot\State",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "UEFISecureBootEnabled")
            return bool(int(val))
    except Exception:
        return None


def _wmi_first(connection: Any, class_name: str) -> Any:
    try:
        items = getattr(connection, class_name)()
        return items[0] if items else None
    except Exception:
        return None


def _wmi_list(connection: Any, class_name: str) -> list[Any]:
    try:
        return list(getattr(connection, class_name)())
    except Exception:
        return []


def _wmi_bytes_to_mb(raw: Any) -> Optional[int]:
    val = _safe_int(raw)
    if val is None or val <= 0:
        return None
    # Win32_VideoController.AdapterRAM is in bytes.
    return max(1, val // (1024 * 1024))


def _linux_meminfo() -> dict[str, Any]:
    text = _read_text("/proc/meminfo")
    if not text:
        return {"capacity_gb": 0.0, "available_gb": 0.0, "used_gb": 0.0, "percent": 0.0}
    values_kb: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        parts = rest.strip().split()
        if parts and parts[0].isdigit():
            values_kb[key.strip()] = int(parts[0])
    total_kb = values_kb.get("MemTotal", 0)
    avail_kb = values_kb.get("MemAvailable", values_kb.get("MemFree", 0))
    used_kb = max(0, total_kb - avail_kb)
    gib = 1024**2  # KiB -> GiB
    pct = round((used_kb / total_kb) * 100.0, 2) if total_kb > 0 else 0.0
    return {
        "capacity_gb": round(total_kb / gib, 2),
        "available_gb": round(avail_kb / gib, 2),
        "used_gb": round(used_kb / gib, 2),
        "percent": pct,
    }


def collect_memory_info() -> dict[str, Any]:
    if psutil is None:
        return _linux_meminfo()
    memory = psutil.virtual_memory()
    return {
        "capacity_gb": round(memory.total / (1024**3), 2),
        "available_gb": round(memory.available / (1024**3), 2),
        "used_gb": round(memory.used / (1024**3), 2),
        "percent": round(float(memory.percent), 2),
    }


def collect_disk_usage() -> list[dict[str, Any]]:
    disks: list[dict[str, Any]] = []
    if psutil is None:
        mount = "/" if os.name != "nt" else os.environ.get("SystemDrive", "C:") + "\\"
        try:
            usage = shutil.disk_usage(mount)
        except OSError:
            return disks
        if usage.total > 0:
            pct = round((usage.used / usage.total) * 100.0, 2)
            disks.append(
                {
                    "name": mount.rstrip("\\") or "/",
                    "mountpoint": mount,
                    "capacity_gb": round(usage.total / (1024**3), 2),
                    "used_gb": round(usage.used / (1024**3), 2),
                    "free_gb": round(usage.free / (1024**3), 2),
                    "percent": pct,
                }
            )
        return disks
    for part in psutil.disk_partitions(all=False):
        if part.fstype in ("squashfs", "tmpfs", "devtmpfs"):
            continue
        if part.mountpoint.startswith("/snap"):
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        if usage.total <= 0:
            continue
        name = part.device.rstrip("\\") if os.name == "nt" else part.device
        disks.append(
            {
                "name": name[:128],
                "mountpoint": part.mountpoint[:255],
                "capacity_gb": round(usage.total / (1024**3), 2),
                "used_gb": round(usage.used / (1024**3), 2),
                "free_gb": round(usage.free / (1024**3), 2),
                "percent": round(float(usage.percent), 2),
            }
        )
        if len(disks) >= 64:
            break
    return disks


def collect_network_info(*, backend_url: str = "") -> dict[str, Any]:
    hostname = socket.gethostname()
    ip_address = detect_primary_ipv4(backend_url)
    mac_address = detect_primary_mac(ip_address)
    return {
        "hostname": hostname[:255],
        "ip_address": ip_address,
        "mac_address": mac_address,
    }


def collect_battery_info() -> Optional[dict[str, Any]]:
    if psutil is None:
        return None
    try:
        battery = psutil.sensors_battery()
    except Exception:
        return None
    if not battery:
        return None
    secs = _safe_int(battery.secsleft)
    return {
        "percent": round(max(0.0, min(100.0, float(battery.percent))), 2),
        "plugged_in": bool(battery.power_plugged) if battery.power_plugged is not None else None,
        "secs_left": secs,
    }


def collect_gpu_info(wmi_connection: Any = None) -> list[dict[str, Any]]:
    if wmi_connection is not None:
        return [
            {
                "name": _safe_str(getattr(g, "Name", None), 255),
                "driver_version": _safe_str(getattr(g, "DriverVersion", None), 128),
                "video_processor": _safe_str(getattr(g, "VideoProcessor", None), 255),
                "memory_mb": _wmi_bytes_to_mb(getattr(g, "AdapterRAM", None)),
            }
            for g in _wmi_list(wmi_connection, "Win32_VideoController")[:16]
        ]
    return _linux_gpus()


def collect_system_info(
    *,
    agent_version: str = "0.0.0",
    backend_url: str = "",
    wmi_connection: Any = None,
) -> dict[str, Any]:
    """Collect OS, hardware, CPU, BIOS, baseboard, memory, GPU, network, and battery facts."""
    hostname = socket.gethostname()
    network = collect_network_info(backend_url=backend_url)
    ip_address = network["ip_address"]
    mac_address = network["mac_address"]
    boot_time: Optional[str] = None
    if psutil is not None:
        try:
            boot_time = datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            boot_time = None

    memory = collect_memory_info()
    battery = collect_battery_info()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = wmi_connection
    if conn is None and os.name == "nt" and wmi is not None:
        try:
            conn = wmi.WMI()
        except Exception:
            conn = None

    if conn is not None:
        cs = _wmi_first(conn, "Win32_ComputerSystem")
        bios = _wmi_first(conn, "Win32_BIOS")
        os_obj = _wmi_first(conn, "Win32_OperatingSystem")
        proc = _wmi_first(conn, "Win32_Processor")
        board = _wmi_first(conn, "Win32_BaseBoard")

        def _get(obj: Any, attr: str, default: Any = None) -> Any:
            if obj is None:
                return default
            try:
                val = getattr(obj, attr, default)
                return default if val is None else val
            except Exception:
                return default

        os_name = _safe_str(_get(os_obj, "Caption"), 255) or f"{platform.system()} {platform.release()}"
        return {
            "os_name": os_name,
            "os_version": _safe_str(_get(os_obj, "Version", platform.version()), 128),
            "os_build": _safe_str(_get(os_obj, "BuildNumber"), 128),
            "os_manufacturer": _safe_str(_get(os_obj, "Manufacturer", "Microsoft Corporation"), 255),
            "architecture": _safe_str(platform.machine(), 64),
            "hostname": _safe_str(hostname, 255),
            "ip_address": ip_address,
            "mac_address": mac_address,
            "boot_time": boot_time,
            "system_name": _safe_str(_get(cs, "Name", hostname), 255),
            "system_manufacturer": _safe_str(_get(cs, "Manufacturer"), 255),
            "system_model": _safe_str(_get(cs, "Model"), 255),
            "system_type": _safe_str(_get(cs, "SystemType"), 128),
            "system_sku": _safe_str(_get(cs, "SystemSKUNumber") or _get(cs, "SKUNumber"), 128),
            "processor_name": _safe_str(_get(proc, "Name"), 255),
            "processor_speed_mhz": _safe_int(_get(proc, "MaxClockSpeed"), min_value=0),
            "processor_cores": _safe_int(_get(proc, "NumberOfCores"), min_value=0),
            "processor_logical": _safe_int(_get(proc, "NumberOfLogicalProcessors"), min_value=0),
            "bios_version": _safe_str(_get(bios, "SMBIOSBIOSVersion"), 128),
            "bios_release_date": _parse_wmi_date(_get(bios, "ReleaseDate")),
            "baseboard_manufacturer": _safe_str(_get(board, "Manufacturer"), 255),
            "baseboard_product": _safe_str(_get(board, "Product"), 255),
            "baseboard_version": _safe_str(_get(board, "Version"), 128),
            "platform_role": _safe_str(_get(cs, "PCSystemType"), 64),
            "secure_boot_state": _windows_secure_boot(),
            "memory": memory,
            "gpus": collect_gpu_info(conn),
            "network": network,
            "battery": battery,
            "agent_version": _safe_str(agent_version, 64),
            "last_updated": now_str,
        }

    os_rel = _parse_os_release()
    os_name = os_rel.get("PRETTY_NAME") or f"{platform.system()} {platform.release()}"
    cpu_freq = None
    if psutil is not None:
        try:
            cpu_freq = psutil.cpu_freq()
        except Exception:
            cpu_freq = None
    dmi = Path("/sys/class/dmi/id")
    logical_cores = psutil.cpu_count(logical=True) if psutil is not None else os.cpu_count()
    physical_cores = psutil.cpu_count(logical=False) if psutil is not None else logical_cores
    return {
        "os_name": _safe_str(os_name, 255),
        "os_version": _safe_str(os_rel.get("VERSION_ID") or platform.release(), 128),
        "os_build": _safe_str(platform.release(), 128),
        "os_manufacturer": _safe_str(os_rel.get("NAME") or platform.system(), 255),
        "architecture": _safe_str(platform.machine(), 64),
        "hostname": _safe_str(hostname, 255),
        "ip_address": ip_address,
        "mac_address": mac_address,
        "boot_time": boot_time,
        "system_name": _safe_str(hostname, 255),
        "system_manufacturer": _safe_str(_read_text(dmi / "sys_vendor"), 255),
        "system_model": _safe_str(_read_text(dmi / "product_name"), 255),
        "system_type": _safe_str(f"{platform.machine()} {platform.system()}", 128),
        "system_sku": _safe_str(_read_text(dmi / "product_sku"), 128),
        "processor_name": _safe_str(_linux_cpu_model(), 255),
        "processor_speed_mhz": _safe_int(cpu_freq.max or cpu_freq.current, min_value=0) if cpu_freq else None,
        "processor_cores": _safe_int(physical_cores, min_value=0),
        "processor_logical": _safe_int(logical_cores, min_value=0),
        "bios_version": _safe_str(_read_text(dmi / "bios_version"), 128),
        "bios_release_date": _safe_str(_read_text(dmi / "bios_date"), 64),
        "baseboard_manufacturer": _safe_str(_read_text(dmi / "board_vendor"), 255),
        "baseboard_product": _safe_str(_read_text(dmi / "board_name"), 255),
        "baseboard_version": _safe_str(_read_text(dmi / "board_version"), 128),
        "platform_role": _safe_str(_read_text(dmi / "chassis_type"), 64),
        "secure_boot_state": None,
        "memory": memory,
        "gpus": _linux_gpus(),
        "network": network,
        "battery": battery,
        "agent_version": _safe_str(agent_version, 64),
        "last_updated": now_str,
    }


def collect_computing_profile(
    *,
    agent_version: str = "0.0.0",
    backend_url: str = "",
    wmi_connection: Any = None,
) -> dict[str, Any]:
    """Build the wire payload for ``PATCH /agent/equipment/computing-profile``."""
    sys_info = collect_system_info(
        agent_version=agent_version,
        backend_url=backend_url,
        wmi_connection=wmi_connection,
    )
    disk_usage = collect_disk_usage()
    return {
        "os_name": sys_info.get("os_name") or "",
        "ip_address": sys_info.get("ip_address"),
        "disk_usage": disk_usage,
        "system_info": sys_info,
    }


def _profile_fingerprint(payload: dict[str, Any]) -> str:
    """Stable digest of a computing profile snapshot, ignoring volatile timestamp."""
    stable = dict(payload)
    sys_info = dict(payload.get("system_info") or {})
    sys_info.pop("last_updated", None)
    stable["system_info"] = sys_info
    raw = json.dumps(stable, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class ComputingProfileReporter:
    """Coalesced sender for ``PATCH /agent/equipment/computing-profile``.

    Sends immediately on startup or whenever the profile fingerprint changes, and periodically
    refreshes every ``resend_interval_s`` seconds even when unchanged.
    """

    def __init__(
        self,
        *,
        resend_interval_s: float = DEFAULT_STATE_RESEND_SECONDS,
        collector: Callable[[], dict[str, Any]] = collect_computing_profile,
        clock: Callable[[], float] = time.monotonic,
        logger: Any = None,
    ):
        self._resend_interval_s = max(60.0, float(resend_interval_s))
        self._collector = collector
        self._clock = clock
        self._logger = logger
        self._lock = threading.Lock()
        self._last_fingerprint: Optional[str] = None
        self._last_sent_at: float = 0.0

    def reset(self) -> None:
        with self._lock:
            self._last_fingerprint = None
            self._last_sent_at = 0.0

    def report_if_due(self, client: AgentApiClient, *, force: bool = False) -> bool:
        """Collect and push computing profile if changed or due. Returns True when a report was sent."""
        payload = self._collector()
        fingerprint = _profile_fingerprint(payload)
        now = self._clock()
        with self._lock:
            due = (
                force
                or self._last_fingerprint is None
                or fingerprint != self._last_fingerprint
                or (now - self._last_sent_at) >= self._resend_interval_s
            )
        if not due:
            return False
        try:
            client.report_computing_profile(payload)
        except errors.AgentApiError:
            raise
        with self._lock:
            self._last_fingerprint = fingerprint
            self._last_sent_at = self._clock()
        if self._logger is not None:
            self._logger.info(
                "[ComputingProfile] Reported os=%s ip=%s disks=%d",
                payload.get("os_name") or "-",
                payload.get("ip_address") or "-",
                len(payload.get("disk_usage") or []),
            )
        return True
