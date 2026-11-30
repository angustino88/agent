"""Cross-platform host hardware and OS model (WMI on Windows, /etc/os-release + DMI + psutil on Linux)."""

from __future__ import annotations

import os
import platform
import socket
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from src.mvc.base_model import BaseModel
from src.utils.windows import WindowsUtil

try:
    import wmi  # type: ignore[import-not-found]
except ImportError:
    wmi = None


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
                    "name": desc,
                    "driver_version": None,
                    "video_processor": desc,
                    "memory_mb": None,
                }
            )
    return gpus


class ComputerModel(BaseModel):
    def __init__(self):
        super().__init__()
        self._app_version = "0.0.0"
        self.c = None
        self.computer_system = None
        self.bios = None
        self.os = None
        self.processor = None
        self.gpus: list[Any] = []

        self._computer_name = WindowsUtil.get_hostname()
        self._computer_ip = WindowsUtil.get_ipv4()

        if os.name == "nt" and wmi is not None:
            self.c = wmi.WMI()
            self.computer_system = self.c.Win32_ComputerSystem()[0]
            self.bios = self.c.Win32_BIOS()[0]
            self.os = self.c.Win32_OperatingSystem()[0]
            self.processor = self.c.Win32_Processor()[0]
            self.gpus = self.c.Win32_VideoController()
            self._os_name = self.os.Caption
        else:
            os_rel = _parse_os_release()
            self._os_name = os_rel.get("PRETTY_NAME") or f"{platform.system()} {platform.release()}"

    def _parse_wmi_date(self, wmi_date: str):
        if not wmi_date:
            return None
        try:
            dt = datetime.strptime(wmi_date.split(".")[0], "%Y%m%d%H%M%S")
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return wmi_date

    def init(self):
        self._app_version = self.model.config_model.app_config.APP_VERSION

    @property
    def os_name(self):
        return self._os_name

    @property
    def computer_name(self):
        return self._computer_name

    @property
    def computer_ip(self):
        return self._computer_ip

    def get_system_info(self):
        try:
            boot_time = datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            boot_time = None

        if self.c is not None:
            def safe_get(obj, attr, default=None):
                try:
                    return getattr(obj, attr, default)
                except Exception:
                    return default

            return {
                "os_name": safe_get(self.os, "Caption", platform.system()),
                "os_version": safe_get(self.os, "Version", platform.version()),
                "os_build": safe_get(self.os, "BuildNumber"),
                "architecture": platform.machine(),
                "hostname": self._computer_name,
                "ip_address": self._computer_ip,
                "boot_time": boot_time,
                "os_manufacturer": safe_get(self.os, "Manufacturer", "Microsoft Corporation"),
                "system_name": safe_get(self.computer_system, "Name", self._computer_name),
                "system_manufacturer": safe_get(self.computer_system, "Manufacturer"),
                "system_model": safe_get(self.computer_system, "Model"),
                "system_type": safe_get(self.computer_system, "SystemType"),
                "system_sku": safe_get(self.computer_system, "SKUNumber"),
                "processor_name": safe_get(self.processor, "Name"),
                "processor_speed_mhz": safe_get(self.processor, "MaxClockSpeed"),
                "processor_cores": safe_get(self.processor, "NumberOfCores"),
                "processor_logical": safe_get(self.processor, "NumberOfLogicalProcessors"),
                "bios_version": safe_get(self.bios, "SMBIOSBIOSVersion"),
                "bios_release_date": self._parse_wmi_date(safe_get(self.bios, "ReleaseDate")),
                "baseboard_manufacturer": safe_get(self.computer_system, "Manufacturer"),
                "baseboard_product": safe_get(self.computer_system, "Product"),
                "baseboard_version": safe_get(self.computer_system, "Version"),
                "platform_role": safe_get(self.computer_system, "Role"),
                "secure_boot_state": safe_get(self.computer_system, "SecureBootState"),
                "agent_version": self._app_version,
                "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }

        os_rel = _parse_os_release()
        cpu_freq = psutil.cpu_freq()
        dmi = Path("/sys/class/dmi/id")
        return {
            "os_name": self._os_name,
            "os_version": os_rel.get("VERSION_ID") or platform.release(),
            "os_build": platform.release(),
            "architecture": platform.machine(),
            "hostname": self._computer_name,
            "ip_address": self._computer_ip,
            "boot_time": boot_time,
            "os_manufacturer": os_rel.get("NAME") or platform.system(),
            "system_name": self._computer_name,
            "system_manufacturer": _read_text(dmi / "sys_vendor"),
            "system_model": _read_text(dmi / "product_name"),
            "system_type": f"{platform.machine()} {platform.system()}",
            "system_sku": _read_text(dmi / "product_sku"),
            "processor_name": _linux_cpu_model(),
            "processor_speed_mhz": int(cpu_freq.max or cpu_freq.current) if cpu_freq else None,
            "processor_cores": psutil.cpu_count(logical=False),
            "processor_logical": psutil.cpu_count(logical=True),
            "bios_version": _read_text(dmi / "bios_version"),
            "bios_release_date": _read_text(dmi / "bios_date"),
            "baseboard_manufacturer": _read_text(dmi / "board_vendor"),
            "baseboard_product": _read_text(dmi / "board_name"),
            "baseboard_version": _read_text(dmi / "board_version"),
            "platform_role": _read_text(dmi / "chassis_type"),
            "secure_boot_state": None,
            "agent_version": self._app_version,
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def get_gpu_info(self):
        if self.c is not None:
            return [
                {
                    "name": getattr(g, "Name", None),
                    "driver_version": getattr(g, "DriverVersion", None),
                    "video_processor": getattr(g, "VideoProcessor", None),
                    "memory_mb": getattr(g, "AdapterRAM", None),
                }
                for g in self.gpus
            ]
        return _linux_gpus()

    def get_memory_info(self):
        memory = psutil.virtual_memory()
        return {
            "total_gb": round(memory.total / (1024**3), 2),
            "available_gb": round(memory.available / (1024**3), 2),
            "used_gb": round(memory.used / (1024**3), 2),
            "percent": memory.percent,
        }

    def get_disk_usage(self):
        disk_data = []
        for p in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(p.mountpoint)
                disk_data.append(
                    {
                        "name": p.device,
                        "total_gb": round(usage.total / (1024**3), 2),
                        "used_gb": round(usage.used / (1024**3), 2),
                        "free_gb": round(usage.free / (1024**3), 2),
                        "percent": usage.percent,
                    }
                )
            except PermissionError:
                continue
        return disk_data

    def get_network_info(self):
        hostname = socket.gethostname()
        try:
            ip_address = socket.gethostbyname(hostname)
        except Exception:
            ip_address = self._computer_ip
        return {
            "hostname": hostname,
            "ip_address": ip_address,
        }

    def get_battery_info(self):
        battery = psutil.sensors_battery()
        if not battery:
            return None
        return {
            "percent": battery.percent,
            "plugged_in": battery.power_plugged,
            "secs_left": battery.secsleft,
        }

    def get_full_info(self):
        return {
            "system_info": self.get_system_info(),
            "memory_info": self.get_memory_info(),
            "disk_info": self.get_disk_usage(),
            "network_info": self.get_network_info(),
            "battery_info": self.get_battery_info(),
        }