"""MVC framework — public API with lazy submodule loading.

Provides base classes for Model–View–Controller architecture with an event
bus, command pipeline, task scheduling, lifecycle management, typed
registry, plugin system, service container, and typed events.

Names are resolved on first access (PEP 562), so the Qt-free core
(``EventBus``, ``Signal``, ``StateMachine``, ``Command``, ``Middleware``,
``ServiceContainer``, ``PluginManager``, ``Registry``, ``Lifecycle``,
``Event``/``EventDef``) can be used by headless tools, services and tests
without importing PySide6.  Touching a Qt-backed name (``BaseView``,
``TaskRunner``, ``BaseThread`` …) imports Qt at that point.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

__version__ = "1.1.0"

# public name -> (submodule, attribute)
_EXPORTS: dict[str, tuple[str, str]] = {
    # MVC base classes (Qt)
    "BaseController": (".base_controller", "BaseController"),
    "BaseMainController": (".base_controller", "BaseMainController"),
    "BaseModel": (".base_model", "BaseModel"),
    "BaseMainModel": (".base_model", "BaseMainModel"),
    "BaseView": (".base_view", "BaseView"),
    "BaseMainView": (".base_view", "BaseMainView"),
    "ViewState": (".base_view", "ViewState"),
    "Router": (".router", "Router"),
    "Route": (".router", "Route"),
    # Threading / scheduling (Qt)
    "BaseThread": (".base_thread", "BaseThread"),
    "EHandle": (".base_thread", "EHandle"),
    "WorkerThread": (".worker_thread", "WorkerThread"),
    "WorkerRelay": (".worker_thread", "WorkerRelay"),
    "TaskEngine": (".task_engine", "TaskEngine"),
    "TaskRunner": (".task_runner", "TaskRunner"),
    "Schedule": (".task_schedule", "Schedule"),
    "ScheduledTask": (".task_schedule", "ScheduledTask"),
    "task": (".task_schedule", "task"),
    # UI helpers (Qt)
    "WidgetConsole": (".console", "WidgetConsole"),
    "MessageBoxConsole": (".console", "MessageBoxConsole"),
    "log_events": (".event_logger", "log_events"),
    "UIDependency": (".dependency", "UIDependency"),
    "IconMixin": (".icon", "IconMixin"),
    "slot_guard": (".slot_guard", "slot_guard"),
    # Event system (Qt-free)
    "Event": (".event", "Event"),
    "EventDef": (".event_def", "EventDef"),
    "EventBus": (".event_bus", "EventBus"),
    "throttle": (".event_bus", "throttle"),
    "debounce": (".event_bus", "debounce"),
    "Signal": (".signal", "Signal"),
    # Lifecycle & state (Qt-free)
    "Lifecycle": (".lifecycle", "Lifecycle"),
    "State": (".lifecycle", "State"),
    "StateMachine": (".state_machine", "StateMachine"),
    # Command pattern & middleware (Qt-free)
    "Command": (".command", "Command"),
    "MacroCommand": (".command", "MacroCommand"),
    "Middleware": (".middleware", "Middleware"),
    "LoggingMiddleware": (".middleware", "LoggingMiddleware"),
    "MiddlewarePipeline": (".middleware", "MiddlewarePipeline"),
    # Extensibility (Qt-free)
    "Plugin": (".plugin", "Plugin"),
    "PluginContext": (".plugin", "PluginContext"),
    "PluginManager": (".plugin", "PluginManager"),
    "PluginError": (".plugin", "PluginError"),
    "Registry": (".registry", "Registry"),
    "ServiceContainer": (".service", "ServiceContainer"),
    "CircularDependencyError": (".service", "CircularDependencyError"),
    # Declarative config markers (pydantic)
    "MarkedConfig": (".config", "MarkedConfig"),
    "RuntimeDir": (".config", "RuntimeDir"),
    "BundledPath": (".config", "BundledPath"),
    "LogFile": (".config", "LogFile"),
    "ConfigFile": (".config", "ConfigFile"),
    "SecretField": (".config", "SecretField"),
    "ServiceUrl": (".config", "ServiceUrl"),
    "EnvOverride": (".config", "EnvOverride"),
}

# Private marker classes kept importable from the package root for backward compatibility.
_PRIVATE_EXPORTS: dict[str, tuple[str, str]] = {
    name: (".config", name)
    for name in (
        "_FieldMarker",
        "_RuntimeDirMarker",
        "_BundledPathMarker",
        "_LogFileMarker",
        "_ConfigFileMarker",
        "_SecretFieldMarker",
        "_ServiceUrlMarker",
        "_EnvOverrideMarker",
    )
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    target = _EXPORTS.get(name) or _PRIVATE_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    value = getattr(importlib.import_module(module_name, __name__), attr_name)
    globals()[name] = value  # cache: later lookups bypass __getattr__
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))


if TYPE_CHECKING:  # static analysers and IDEs see the real symbols
    from .base_controller import (
        BaseController as BaseController,
        BaseMainController as BaseMainController,
    )
    from .base_model import (
        BaseMainModel as BaseMainModel,
        BaseModel as BaseModel,
    )
    from .base_thread import (
        BaseThread as BaseThread,
        EHandle as EHandle,
    )
    from .base_view import (
        BaseMainView as BaseMainView,
        BaseView as BaseView,
        ViewState as ViewState,
    )
    from .command import (
        Command as Command,
        MacroCommand as MacroCommand,
    )
    from .config import (
        BundledPath as BundledPath,
        ConfigFile as ConfigFile,
        EnvOverride as EnvOverride,
        LogFile as LogFile,
        MarkedConfig as MarkedConfig,
        RuntimeDir as RuntimeDir,
        SecretField as SecretField,
        ServiceUrl as ServiceUrl,
    )
    from .console import (
        MessageBoxConsole as MessageBoxConsole,
        WidgetConsole as WidgetConsole,
    )
    from .dependency import UIDependency as UIDependency
    from .event import Event as Event
    from .event_bus import (
        EventBus as EventBus,
        debounce as debounce,
        throttle as throttle,
    )
    from .event_def import EventDef as EventDef
    from .event_logger import log_events as log_events
    from .icon import IconMixin as IconMixin
    from .lifecycle import (
        Lifecycle as Lifecycle,
        State as State,
    )
    from .middleware import (
        LoggingMiddleware as LoggingMiddleware,
        Middleware as Middleware,
        MiddlewarePipeline as MiddlewarePipeline,
    )
    from .plugin import (
        Plugin as Plugin,
        PluginContext as PluginContext,
        PluginError as PluginError,
        PluginManager as PluginManager,
    )
    from .registry import Registry as Registry
    from .router import (
        Route as Route,
        Router as Router,
    )
    from .service import (
        CircularDependencyError as CircularDependencyError,
        ServiceContainer as ServiceContainer,
    )
    from .signal import Signal as Signal
    from .slot_guard import slot_guard as slot_guard
    from .state_machine import StateMachine as StateMachine
    from .task_engine import TaskEngine as TaskEngine
    from .task_runner import TaskRunner as TaskRunner
    from .task_schedule import (
        Schedule as Schedule,
        ScheduledTask as ScheduledTask,
        task as task,
    )
    from .worker_thread import (
        WorkerRelay as WorkerRelay,
        WorkerThread as WorkerThread,
    )
