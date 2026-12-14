"""Generate or verify the Qt Designer forms with the workspace's PySide6 compiler."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDGETS = ROOT / "src" / "app" / "view" / "widgets"
FORMS = WIDGETS / "ui"
GENERATOR = ROOT / "tools" / "build" / "scripts" / "ui2py.py"
COMPILER_HEADER = "## Created by: Qt User Interface Compiler version "


def source(path: Path) -> list[str]:
    if not path.is_file():
        return []
    # Compare generated behavior and formatting independently of the version banner.
    return [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith(COMPILER_HEADER)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forms", nargs="*", metavar="FORM", help="Designer form names, e.g. MainWindowGui")
    parser.add_argument("--check", action="store_true", help="Fail if a generated form differs from the source")
    args = parser.parse_args()

    known_forms = {form.stem: form for form in sorted(FORMS.glob("*.ui"))}
    targets = [Path(name).stem for name in args.forms] or list(known_forms)
    if unknown := sorted(set(targets) - known_forms.keys()):
        parser.error(f"unknown form(s): {', '.join(unknown)}")

    compiler = Path(sys.executable).with_name("pyside6-uic.exe" if os.name == "nt" else "pyside6-uic")
    if not compiler.is_file():
        parser.error("pyside6-uic is missing from this Python environment. Run setup_venv.py first.")

    with tempfile.TemporaryDirectory(prefix="labmango-uic-") as temp_dir:
        # Compile into a scratch directory first so a failed conversion cannot overwrite the checked-in forms.
        inputs = [known_forms[name] for name in targets] if args.forms else [FORMS]
        for input_path in inputs:
            command = [
                sys.executable,
                str(GENERATOR),
                str(compiler),
                str(input_path),
                temp_dir,
                "from qt_embedded import resources",
            ]
            result = subprocess.run(command, cwd=ROOT)
            if result.returncode:
                return result.returncode

        generated = [Path(temp_dir) / f"{name}.py" for name in targets]
        changed = [path for path in generated if source(path) != source(WIDGETS / path.name)]
        if args.check and changed:
            print("Regenerate these forms with scripts/compile_ui.py:", file=sys.stderr)
            for path in changed:
                print(f"  {path.name}", file=sys.stderr)
            return 1
        for path in changed:
            shutil.copyfile(path, WIDGETS / path.name)
            print(f"Updated {path.name}")

    if args.check:
        print("Generated Qt forms match the Designer sources.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
