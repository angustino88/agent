"""Utility library — clean public API with lazy submodule loading.

Uses PEP 562 ``__getattr__`` so importing lightweight submodules (e.g. ``src.utils.fingerprint``
or ``src.utils.remote_desktop``) in the headless CLI does not eagerly import Qt, openpyxl,
asammdf, or platform-specific modules.
"""

from __future__ import annotations

import importlib

_EXPORTS: dict[str, tuple[str, str]] = {
    "classproperty": (".class_property", "classproperty"),
    "classproperty_support": (".class_property", "classproperty_support"),
    "ConfigDefault": (".config", "ConfigDefault"),
    "ConfigFileManager": (".config", "ConfigFileManager"),
    "ConfigValidator": (".config", "ConfigValidator"),
    "IniParserUtil": (".config", "IniParserUtil"),
    "JsonParserUtil": (".config", "JsonParserUtil"),
    "YamlParserUtil": (".config", "YamlParserUtil"),
    "ConversionUtil": (".conversion", "ConversionUtil"),
    "elapsed_str": (".datetime", "elapsed_str"),
    "iso_datetime": (".datetime", "iso_datetime"),
    "local_now": (".datetime", "local_now"),
    "parse_iso": (".datetime", "parse_iso"),
    "timestamp_ms": (".datetime", "timestamp_ms"),
    "utc_now": (".datetime", "utc_now"),
    "DictUtil": (".dict", "DictUtil"),
    "DirUtil": (".dir", "DirUtil"),
    "EmailHandler": (".email", "EmailHandler"),
    "EmailHandlerError": (".email", "EmailHandlerError"),
    "ExcelUtil": (".excel", "ExcelUtil"),
    "FileUtil": (".file", "FileUtil"),
    "HashUtil": (".hash", "HashUtil"),
    "ClientRequest": (".http_client", "ClientRequest"),
    "ClientResponse": (".http_client", "ClientResponse"),
    "ListUtil": (".list", "ListUtil"),
    "MDFReader": (".mdf", "MDFReader"),
    "metaclass_factory": (".metaclass", "metaclass_factory"),
    "OTPService": (".otp", "OTPService"),
    "PathUtil": (".path", "PathUtil"),
    "InstanceScope": (".single_instance", "InstanceScope"),
    "SingleInstance": (".single_instance", "SingleInstance"),
    "SystemTray": (".systray", "SystemTray"),
    "Timer": (".timer", "Timer"),
    "WindowsUtil": (".windows", "WindowsUtil"),
    "ZipUtil": (".zip", "ZipUtil"),
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name: str):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    module = importlib.import_module(module_name, __name__)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value
