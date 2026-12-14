"""mvc.ServiceContainer, PluginManager, StateMachine, Registry, Lifecycle."""

import threading

import pytest

from src.mvc.event_bus import EventBus
from src.mvc.lifecycle import Lifecycle, State
from src.mvc.plugin import Plugin, PluginError, PluginManager
from src.mvc.registry import Registry
from src.mvc.service import CircularDependencyError, ServiceContainer
from src.mvc.state_machine import StateMachine

# ---- ServiceContainer ------------------------------------------------------


class Config:
    pass


class Client:
    def __init__(self, config):
        self.config = config


def test_factory_may_resolve_its_own_dependencies():
    services = ServiceContainer()
    services.register(Config, Config)
    services.register(Client, lambda: Client(services.get(Config)))  # deadlocked with a plain Lock
    client = services.get(Client)
    assert client.config is services.get(Config)
    assert services.get(Client) is client


def test_circular_dependency_is_reported():
    services = ServiceContainer()
    services.register(Config, lambda: services.get(Client))
    services.register(Client, lambda: services.get(Config))
    with pytest.raises(CircularDependencyError, match="Config -> Client -> Config"):
        services.get(Config)


def test_reregistering_replaces_the_cached_instance():
    services = ServiceContainer()
    services.register(Config, Config)
    first = services.get(Config)
    services.register(Config, Config)
    assert services.get(Config) is not first


def test_singleton_is_created_once_across_threads():
    services, created = ServiceContainer(), []
    services.register(Config, lambda: created.append(1) or Config())
    threads = [threading.Thread(target=services.get, args=(Config,)) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert created == [1]


def test_missing_service():
    services = ServiceContainer()
    assert services.get_optional(Config) is None
    with pytest.raises(LookupError):
        services.get(Config)


# ---- PluginManager ---------------------------------------------------------


def _plugin(name, deps=(), log=None):
    class _P(Plugin):
        @property
        def name(self):
            return name

        @property
        def dependencies(self):
            return list(deps)

        def activate(self, ctx):
            if log is not None:
                log.append(f"+{name}")

        def deactivate(self):
            if log is not None:
                log.append(f"-{name}")

    return _P()


def test_plugins_activate_in_dependency_order():
    log = []
    manager = PluginManager(EventBus(), Registry())
    manager.register(_plugin("ui", ["core"], log))
    manager.register(_plugin("core", (), log))
    manager.activate_all()
    assert log == ["+core", "+ui"]
    with pytest.raises(RuntimeError):
        manager.deactivate("core")
    manager.deactivate_all()
    assert log[-2:] == ["-ui", "-core"]


def test_plugin_cycle_is_reported():
    manager = PluginManager(EventBus(), Registry())
    manager.register(_plugin("a", ["b"]))
    manager.register(_plugin("b", ["a"]))
    with pytest.raises(PluginError, match="a -> b -> a"):
        manager.activate("a")


def test_missing_plugin_dependency_is_reported():
    manager = PluginManager(EventBus(), Registry())
    manager.register(_plugin("a", ["ghost"]))
    with pytest.raises(PluginError, match="'a' depends on 'ghost'"):
        manager.activate("a")


# ---- StateMachine / Registry / Lifecycle -----------------------------------


def test_state_machine_guards_hooks_and_history():
    events = []
    allowed = {"go": False}
    sm = StateMachine("idle", track_history=True)
    sm.add_transition(
        "idle",
        "busy",
        guard=lambda: allowed["go"],
        on_exit=lambda: events.append("exit-idle"),
        on_enter=lambda: events.append("enter-busy"),
    )
    assert sm.transition("busy") is False
    allowed["go"] = True
    assert sm.transition("busy") is True
    assert events == ["exit-idle", "enter-busy"]
    assert sm.history == ["idle", "busy"]
    with pytest.raises(ValueError):
        sm.transition("nowhere")
    sm.reset()
    assert sm.state == "idle" and sm.history == ["idle"]


def test_registry_keys_and_subclasses():
    class Base:
        pass

    class Impl(Base):
        pass

    registry = Registry()
    a, b = Impl(), Impl()
    registry.register(a)
    registry.register(b, key="second")
    with pytest.raises(KeyError):
        registry.register(Impl())
    assert registry.get(Impl) is a and registry.get(Impl, "second") is b
    assert registry.get_all(Base) == []
    assert registry.get_all(Base, subclasses=True) == [a, b]
    with pytest.raises(LookupError):
        registry.get(Base)


def test_lifecycle_notifies_and_isolates_listener_errors():
    seen = []
    component = Lifecycle()
    component.on_state_change(lambda s: 1 / 0)
    component.on_state_change(seen.append)
    component._transition(State.RUNNING)
    component._transition(State.RUNNING)  # no-op
    assert seen == [State.RUNNING] and component.is_running()
