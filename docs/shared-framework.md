# Shared framework packages

Four packages under `src/` are built to be reused by other tools, not only by the Lab Mango agent.
Each is a uv workspace member with its own `pyproject.toml`, installs as a top-level package
(`mvc`, `utils`, `pkgman`, `service_gateway`), ships `py.typed`, and is also importable in this repo
as `src.<name>`.

| Package | Version | Purpose | Heavy dependencies |
|---|---|---|---|
| [`mvc`](../src/mvc/README.md) | 1.1.0 | MVC application framework: event bus, commands + middleware, undo/redo, task scheduling, state machine, plugins, DI container | PySide6 (only for the Qt layer; the core is stdlib-only) |
| [`utils`](../src/utils/README.md) | 1.0.0 | Config files (YAML/JSON/INI + schema), HTTP client, paths, files, zip, hashing, single instance, Windows helpers, Excel/MDF/SQL I/O | lazy per submodule |
| [`pkgman`](../src/pkgman/README.md) | 1.0.0 | Update check, verified download, staged install, backup and self-update | `requests`, `dirsync` |
| [`service_gateway`](../src/service_gateway/README.md) | 1.0.0 | Gateway client: HTTPS-first transport, token refresh, retry policy, package endpoints | `requests`, `utils` |

## Using them in another tool

As a uv workspace / path dependency:

```toml
[project]
dependencies = ["mvc", "service_gateway"]

[tool.uv.sources]
mvc = { path = "../agent/src/mvc", editable = true }
service_gateway = { path = "../agent/src/service_gateway", editable = true }
utils = { path = "../agent/src/utils", editable = true }
```

```python
from mvc import EventBus, ServiceContainer, StateMachine     # headless: no Qt imported
from service_gateway import GatewayClient, RetryPolicy
```

## Guarantees and checks

- `tests/framework/` covers the event bus, signals, commands/middleware, DI container, plugins,
  state machine, registry, lifecycle, retry policy, versions and the packaging itself
  (standalone imports in isolated mode, no Qt for the core, installable metadata).
- CI lints all four packages and runs `tests/framework` on Linux without Qt; the Windows job runs
  the Qt-backed part (`BaseMainModel` batching and undo/redo) as well.
- CI syncs with `uv sync --locked`, so a `uv.lock` that drifts from a `pyproject.toml` pin fails.

## Security defaults to review

`utils.ClientRequest` and `service_gateway.GatewayClient` keep `verify=False` and (gateway) HTTP
fallback by default for existing consumers. New tools should pass `verify=True` (or a CA bundle)
and `allow_http_fallback=False`.
