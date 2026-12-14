"""The shared packages work as standalone, installable libraries."""

import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"


def _run(code: str) -> subprocess.CompletedProcess:
    # -I: isolated mode, so only the packages on the explicit path are importable
    return subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(SRC)!r}); {code}"],
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_mvc_core_imports_without_qt():
    result = _run(
        "import mvc; from mvc import EventBus, Signal, StateMachine, ServiceContainer, PluginManager, "
        "MacroCommand, MiddlewarePipeline, Registry, Lifecycle, Event, EventDef; "
        "assert not any(m.startswith('PySide6') for m in sys.modules), 'Qt was imported'"
    )
    assert result.returncode == 0, result.stderr


def test_mvc_public_api_names_resolve():
    pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
    pytest.importorskip("croniter")
    pytest.importorskip("pydantic")
    result = _run("import mvc; [getattr(mvc, n) for n in mvc.__all__]; from mvc import _FieldMarker")
    assert result.returncode == 0, result.stderr


def test_mvc_unknown_attribute():
    result = _run("import mvc; mvc.DoesNotExist")
    assert result.returncode != 0 and "has no attribute 'DoesNotExist'" in result.stderr


def test_service_gateway_imports_as_top_level_package():
    pytest.importorskip("requests")
    pytest.importorskip("urllib3")
    result = _run(
        "import service_gateway, service_gateway._http as h, utils.http_client as u; "
        "assert h.ClientRequest is u.ClientRequest"
    )
    assert result.returncode == 0, result.stderr


def test_pyproject_metadata_is_installable():
    import tomllib

    for name in ("mvc", "utils", "pkgman", "service_gateway"):
        data = tomllib.loads((SRC / name / "pyproject.toml").read_text(encoding="utf-8"))
        assert data["build-system"]["build-backend"] == "setuptools.build_meta", name
        assert data["project"]["version"] != "0.0.0", name
        assert (SRC / name / "py.typed").is_file(), name


def test_mvc_static_imports_match_lazy_exports():
    import ast

    tree = ast.parse((SRC / "mvc" / "__init__.py").read_text(encoding="utf-8"))
    guarded = next(n for n in tree.body if isinstance(n, ast.If) and getattr(n.test, "id", "") == "TYPE_CHECKING")
    static = {alias.name for node in guarded.body for alias in node.names}
    exports = next(
        n.value for n in tree.body if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == "_EXPORTS"
    )
    lazy = {key.value for key in exports.keys}
    assert static == lazy
