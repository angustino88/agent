# Changelog — mvc

## 1.1.0

### Fixed
- `EventBus.subscribe_once()` raised `AttributeError` (it called a non-existent `bus_subscribe`).
- `EventBus.unsubscribe()`, `Signal.disconnect()` and the tracked `bus_unsubscribe()` of
  `BaseModel` / `BaseView` / `BaseController` never removed **bound methods**: they compared with
  `is`, but `obj.method` is a new object on each access. Handlers now compare by equality, and the
  same bound method is no longer subscribed/connected twice.
- `Signal.connect()` crashed for built-in bound methods such as `list.append`.
- `Signal.emit()` dropped slots connected by another slot during the emit; slots may now connect
  or disconnect while it runs. `Signal.blocked()` is nesting-safe.
- `EventBus` wildcard matching folded case on Windows only (`fnmatch`); it is now case-sensitive
  everywhere. Exact and wildcard subscribers run in one global priority order.
- A `once=True` handler could run more than once under concurrent emits.
- Nested `BaseModel.batch()` blocks flushed events when the *inner* block exited.
- `ServiceContainer.get()` deadlocked when a factory resolved another service; circular factories
  now raise `CircularDependencyError`.
- `PluginManager.activate()` recursed forever on a dependency cycle; cycles and missing
  dependencies now raise `PluginError` naming the chain.
- `MacroCommand` is now atomic: a failing sub-command rolls back the ones that already ran.
- `BaseMainModel` undo/redo stacks are guarded by a lock (`execute_async` writes them from worker
  threads); a failing `undo()`/`redo()` leaves the history unchanged.
- Teardown and plugin-deactivation errors are logged instead of silently discarded.

### Added
- Lazy public API (PEP 562): the Qt-free core can be imported without PySide6.
- `EventBus.shutdown()`, `Signal.is_connected()`, `Signal.disconnect()` returns `bool`.
- `EventDef`, `PluginError`, `CircularDependencyError` exported from the package root.
- Installable distribution (`[build-system]`, declared `pydantic` dependency, `py.typed`).
