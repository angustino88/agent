# PkgMan (Package Manager)

This module provides package management utilities for the Lab Mango application, including installation, updating, scanning, and version management of application packages.

---

## 📦 Structure & Purpose

- **installer.py**   — Handles installation of packages and dependencies.
- **updater.py**     — Manages package updates and version checks.
- **scanner.py**     — Scans for available packages and their metadata.
- **package.py**     — Core package object and logic for handling package files.
- **version.py**     — Version comparison and semantic versioning helpers.
- **logprint.py**    — Logging and print utilities for package operations.

---

## 🛠️ Usage Example

```python
from pkgman import Package, PackageInstaller, PackageUpdater, UpdateChecker, Version

# 1. Parse the backend's update-check response (no network I/O in the checker)
result = UpdateChecker.parse(response_json, current_version="1.4.2")

# 2. Download (SHA-256 verified when the package carries a checksum), stage, back up and apply
package = Package(name="MyTool", version="1.5.0", path=result.download_url, checksum=result.checksum)
updater = PackageUpdater(PackageInstaller(staging_dir="C:/ProgramData/MyTool/staging"))
updater.update(package, app_name="MyTool", app_dir="C:/Program Files/MyTool",
               update_progress=lambda pct, stage: print(pct, stage))

assert Version("1.5.0") > Version("1.5.0-rc1")
```

Outside this repository the package is importable as `pkgman` (it is an installable workspace
member); inside it, as `src.pkgman`.

---

## 👥 For Maintainers

- All package management logic should be placed in this folder for clarity and maintainability.
- When adding new features, provide clear docstrings and usage examples if possible.
- Keep code modular and avoid unnecessary dependencies between modules.
- Update this README if you add or change major components.

---

## 📄 Contribution & Code Quality

- Contributions are welcome! Please ensure your code is well-documented and tested.
- Follow PEP8 and project coding standards.
- Add docstrings and comments for maintainability.
- For any changes to the package management framework, update this README and notify the team.
