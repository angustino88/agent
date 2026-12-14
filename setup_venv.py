"""Bootstrap the repository's locked Python 3.14 workspace."""

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"


def uv_command() -> list[str]:
    if executable := shutil.which("uv"):
        return [executable]
    if importlib.util.find_spec("uv") is None:
        print("Installing uv with the current Python interpreter.", flush=True)
        if importlib.util.find_spec("pip") is None:
            subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], check=False)
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "uv"], check=True)
        except subprocess.CalledProcessError:
            print(
                "Could not install uv with pip. Install uv first (https://docs.astral.sh/uv/) and rerun this script.",
                file=sys.stderr,
            )
            raise
    return [sys.executable, "-m", "uv"]


def main() -> int:
    if sys.version_info[:2] != (3, 14):
        print("Run this script with Python 3.14.", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env["UV_PROJECT_ENVIRONMENT"] = str(VENV)
    try:
        command = uv_command()
        subprocess.run(
            [*command, "sync", "--python", sys.executable, "--all-packages", "--frozen"],
            cwd=ROOT,
            env=env,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        return error.returncode

    print(f"Workspace ready in {VENV}")
    if os.name == "nt":
        print(r"Open the desktop app with .\run_app.bat --show")
    else:
        print("Open the desktop app with .venv/bin/python src/main.py --show")
    return 0


if __name__ == "__main__":
    sys.exit(main())
