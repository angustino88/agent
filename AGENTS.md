# Lab Mango agent: guide for coding agents

Read [docs/architecture.md](docs/architecture.md) first. It covers the layout, features, event bus and conventions.

## Which code belongs to this repository

| Path | Owner | Notes |
|---|---|---|
| `src/app`, `src/core`, `src/main.py`, `src/agent_cli.py` | This agent | Change freely; follow docs/architecture.md |
| `src/mvc`, `src/utils`, `src/service_gateway`, `src/pkgman`, `tools` | Shared repositories | Used by several tools; git submodules upstream |
| `src/app/view/widgets/*Gui.py`, `src/qt_embedded/resources.py` | Generated | Edit the `.ui`/`.qrc` source and regenerate |

A folder with its own `pyproject.toml` is a shared package in a separate repository. Before you review or change one:

- Framework modules this agent does not import are used by other tools. They are not dead code.
- A fix to a shared package belongs in that package's repository. Here, note it or make the smallest
  compatible change and say it must go upstream.
- After a shared package changes its dependencies, run `uv lock` and commit `uv.lock` (CI runs `uv lock --check`).
- The package's own `AGENTS.md` applies to work inside that package.

## Commands

```sh
uv sync --python 3.14 --all-packages --frozen
uv run --no-sync python scripts/compile_ui.py --check
uv run ruff check src/app src/core src/agent_cli.py src/main.py tests scripts setup_venv.py
QT_QPA_PLATFORM=offscreen uv run pytest -q
```
