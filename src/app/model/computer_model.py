"""Cross-platform host hardware and OS model (delegates to ``src.core.monitoring.system_info``)."""

from __future__ import annotations

import os
import platform
from typing import Any

from src.core.monitoring.system_info import (
    _parse_os_release,
    _parse_wmi_date,
    collect_battery_info,
    collect_computing_profile,
    collect_disk_usage,
    collect_gpu_info,
    collect_memory_info,
    collect_network_info,
    collect_system_info,
    detect_primary_ipv4,
)
from src.mvc.base_model import BaseModel
from src.utils.windows import WindowsUtil

try:
    import wmi  # type: ignore[import-not-found]
except ImportError:
    wmi = None


class ComputerModel(BaseModel):
    def __init__(self):
        super().__init__()
        self._app_version = "0.0.0"
        self._backend_url = ""
        self.c = None
        self.computer_system = None
        self.bios = None
        self.os = None
        self.processor = None
        self.gpus: list[Any] = []

        self._computer_name = WindowsUtil.get_hostname()
        self._computer_ip = detect_primary_ipv4()

        if os.name == "nt" and wmi is not None:
            self.c = wmi.WMI()
            systems = self.c.Win32_ComputerSystem()
            bios_list = self.c.Win32_BIOS()
            os_list = self.c.Win32_OperatingSystem()
            proc_list = self.c.Win32_Processor()
            self.computer_system = systems[0] if systems else None
            self.bios = bios_list[0] if bios_list else None
            self.os = os_list[0] if os_list else None
            self.processor = proc_list[0] if proc_list else None
            self.gpus = list(self.c.Win32_VideoController())
            self._os_name = getattr(self.os, "Caption", None) or f"{platform.system()} {platform.release()}"
        else:
            os_rel = _parse_os_release()
            self._os_name = os_rel.get("PRETTY_NAME") or f"{platform.system()} {platform.release()}"

    def _parse_wmi_date(self, wmi_date: str):
        return _parse_wmi_date(wmi_date)

    def init(self):
        self._app_version = str(self.model.config_model.app_config.APP_VERSION)

    def _current_backend_url(self) -> str:
        try:
            return self.model.backend_model.backend_url or self._backend_url
        except Exception:
            return self._backend_url

    @property
    def os_name(self):
        return self._os_name

    @property
    def computer_name(self):
        return self._computer_name

    @property
    def computer_ip(self):
        """Dynamically detect current primary IPv4 (falls back to last known IP if offline)."""
        fresh = detect_primary_ipv4(self._current_backend_url())
        if fresh:
            self._computer_ip = fresh
        return self._computer_ip

    def get_system_info(self):
        return collect_system_info(
            agent_version=str(self._app_version),
            backend_url=self._current_backend_url(),
            wmi_connection=self.c,
        )

    def get_gpu_info(self):
        return collect_gpu_info(self.c)

    def get_memory_info(self):
        return collect_memory_info()

    def get_disk_usage(self):
        return collect_disk_usage()

    def get_network_info(self):
        return collect_network_info(backend_url=self._current_backend_url())

    def get_battery_info(self):
        return collect_battery_info()

    def get_computing_profile(self):
        return collect_computing_profile(
            agent_version=str(self._app_version),
            backend_url=self._current_backend_url(),
            wmi_connection=self.c,
        )

    def get_full_info(self):
        return {
            "system_info": self.get_system_info(),
            "memory_info": self.get_memory_info(),
            "disk_info": self.get_disk_usage(),
            "gpu_info": self.get_gpu_info(),
            "network_info": self.get_network_info(),
            "battery_info": self.get_battery_info(),
        }
