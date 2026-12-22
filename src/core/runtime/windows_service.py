"""Windows Service Control Manager (SCM) host for :class:`AgentRunner`.

Imported lazily only when ``labmango-agent service run-windows-service`` is invoked by Windows
SCM. Keeps ``pywin32`` out of Qt-free cross-platform imports so Linux/macOS and unit tests run
cleanly without Windows packages.
"""

from __future__ import annotations

import os
from typing import Optional

from ..agent_api.identity import service_identity_store
from ..winsys import service_home
from .logging_utils import configure_agent_logging
from .runner import AgentRunner, RunnerConfig
from .service import DEFAULT_DESCRIPTION, DEFAULT_DISPLAY_NAME, DEFAULT_WINDOWS_SERVICE_NAME


def run_windows_service(*, agent_version: str = "0.0.0") -> int:
    """Dispatch the current process to the Windows Service Control Manager.

    The service always uses its own home (``winsys.service_home``), whatever ``--home`` an older installation
    registered: a folder a user can write must not decide what SYSTEM does.
    """
    if os.name != "nt":
        raise RuntimeError("Windows Service host can only run on Windows.")

    import servicemanager  # type: ignore[import-not-found]
    import win32event  # type: ignore[import-not-found]
    import win32service  # type: ignore[import-not-found]
    import win32serviceutil  # type: ignore[import-not-found]

    home = service_home()

    class LabMangoWindowsService(win32serviceutil.ServiceFramework):
        _svc_name_ = DEFAULT_WINDOWS_SERVICE_NAME
        _svc_display_name_ = DEFAULT_DISPLAY_NAME
        _svc_description_ = DEFAULT_DESCRIPTION

        def __init__(self, args):
            super().__init__(args)
            self._stop_event = win32event.CreateEvent(None, 0, 0, None)
            self._runner: Optional[AgentRunner] = None

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            if self._runner is not None:
                self._runner.request_stop("SCM SvcStop")
            win32event.SetEvent(self._stop_event)

        def SvcDoRun(self):
            servicemanager.LogMsg(
                servicemanager.EVENTLOG_INFORMATION_TYPE,
                servicemanager.PYS_SERVICE_STARTED,
                (self._svc_name_, ""),
            )
            logger, log_file = configure_agent_logging(home / "logs", console=False)
            store = service_identity_store()
            self._runner = AgentRunner(
                store,
                config=RunnerConfig(
                    mode="daemon",
                    agent_version=agent_version,
                    log_file=str(log_file) if log_file else None,
                    is_service=True,
                    # Only the desktop app sees who uses the computer; "free" from here would overwrite it.
                    enable_activity_reporting=False,
                ),
                logger=logger,
            )
            try:
                self.ReportServiceStatus(win32service.SERVICE_RUNNING)
                self._runner.run_forever(install_signals=False)
            except Exception as error:
                logger.exception("[WindowsService] Fatal error: %s", error)
                servicemanager.LogErrorMsg(f"LabMangoAgent fatal error: {error}")
                raise
            finally:
                servicemanager.LogMsg(
                    servicemanager.EVENTLOG_INFORMATION_TYPE,
                    servicemanager.PYS_SERVICE_STOPPED,
                    (self._svc_name_, ""),
                )

    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(LabMangoWindowsService)
    servicemanager.StartServiceCtrlDispatcher()
    return 0
