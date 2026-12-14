from datetime import datetime
from PySide6.QtCore import Signal
from src.mvc.base_thread import BaseThread, EHandle


def _is_task_healthy(info: dict, now: datetime) -> tuple[str, bool]:
    """Evaluate a scheduled task against its actual schedule instead of a hardcoded 120s cutoff."""
    last_success = info.get("last_success")
    last_error = info.get("last_error")
    next_run = info.get("next_run")

    if last_success is None:
        if last_error:
            return ("ERROR", False)
        return ("PENDING", True)

    if next_run is not None:
        # Consider overdue only if well past next_run (2 minutes grace)
        overdue_s = (now - next_run).total_seconds()
        if overdue_s > 120:
            return ("OVERDUE", False)
        return ("OK", True)

    age_s = (now - last_success).total_seconds()
    return ("OK", True) if age_s < 300 else ("STALE", False)


class HealthCheckThread(BaseThread):
    health_info = Signal(str)
    summary_ready = Signal(bool, str)

    def __init__(
        self,
        backend_model,
        gateway_model,
        model_runner,
        view_runner,
        controller_runner,
        *,
        licenses=None,
        license_checks=None,
    ):
        super().__init__(loop=False, e_handle=EHandle.ONLY_E_CHANGE)
        self._backend_model = backend_model
        self._gateway_model = gateway_model
        self._licenses = list(licenses or [])
        self._license_checks = list(license_checks or [])
        self.runners = {
            "Background Services": model_runner,
            "UI Tasks": view_runner,
            "Agent Tasks": controller_runner,
        }

    def run_user(self):
        try:
            now = datetime.now()
            self.health_info.emit(f"Lab Mango Diagnostics  •  {now:%Y-%m-%d %H:%M:%S}")
            self.health_info.emit("=" * 64)
            all_ok = True
            all_ok &= self.check_enrollment()
            all_ok &= self.check_services()
            if self.isInterruptionRequested():
                return
            self.check_licenses()
            all_ok &= self.check_runners()
            self.health_info.emit("=" * 64)
            summary = "All systems healthy" if all_ok else "Attention needed — review details below"
            self.summary_ready.emit(all_ok, summary)
        except Exception as e:
            self.exception.emit(e)
            self.summary_ready.emit(False, f"Check failed: {e}")

    def check_enrollment(self) -> bool:
        identity = self._backend_model.identity
        enrolled = self._backend_model.is_enrolled
        self.health_info.emit("[Enrollment]")
        self.health_info.emit(f"  Status      : {'Enrolled' if enrolled else 'NOT ENROLLED'}")
        if identity is not None:
            self.health_info.emit(f"  Agent UID   : {identity.agent_uid}")
            self.health_info.emit(f"  Backend Key : {identity.backend_key}")
            self.health_info.emit(f"  Key Storage : {identity.key_storage}")
        else:
            self.health_info.emit("  Hint        : Run `LabMango enroll --url <url> --agent-uid <uuid>`")
        self.health_info.emit("")
        return enrolled

    def check_services(self) -> bool:
        """Check web app, backend, and service gateway availability."""
        self.health_info.emit("[Services]")
        services = [
            ("Web App", self._backend_model.frontend_url or "(not configured)", self._backend_model.check_frontend_alive),
            ("Backend API", self._backend_model.backend_url or "(not enrolled)", self._backend_model.check_alive),
            ("Service Gateway", self._gateway_model.url or "(not configured)", self._gateway_model.check_alive),
        ]
        services_ok = True
        for name, url, alive_func in services:
            if self.isInterruptionRequested():
                return False
            try:
                alive = bool(alive_func())
            except Exception:
                alive = False
            services_ok &= alive
            badge = "[OK]  " if alive else "[FAIL]"
            self.health_info.emit(f"  {badge} {name:<16} {url}")
        self.health_info.emit("")
        return services_ok

    def check_licenses(self) -> None:
        self.health_info.emit("[License Monitoring]")
        if not self._license_checks:
            self.health_info.emit("  No license checks loaded yet.")
            self.health_info.emit("")
            return
        for state in self._license_checks:
            last = state.last_result
            status = last.status if last else "pending"
            count = len(state.last_licenses)
            detail = f" ({last.error_code})" if last and last.error_code else ""
            self.health_info.emit(
                f"  {state.check.name:<28} source={state.source:<7} status={status}{detail} licenses={count}"
            )
        if self._licenses:
            self.health_info.emit(f"  Total active licenses tracked: {len(self._licenses)}")
        self.health_info.emit("")

    def check_runners(self) -> bool:
        """Check all scheduled background tasks."""
        now = datetime.now()
        runners_ok = True
        for runner_name, runner in self.runners.items():
            if runner is None:
                continue
            task_health = runner.check_task_health()
            if not task_health:
                continue
            self.health_info.emit(f"[{runner_name}]")
            for task_name, info in task_health.items():
                label, healthy = _is_task_healthy(info, now)
                runners_ok &= healthy
                last_run = info.get("last_run")
                last_success = info.get("last_success")
                next_run = info.get("next_run")
                last_error = info.get("last_error")

                last_run_str = last_run.strftime("%H:%M:%S") if last_run else "-"
                last_ok_str = last_success.strftime("%H:%M:%S") if last_success else "-"
                next_run_str = next_run.strftime("%H:%M:%S") if next_run else "-"
                err_str = f"  err={last_error}" if last_error else ""
                self.health_info.emit(
                    f"  [{label:<7}] {task_name:<26} last={last_run_str}  ok={last_ok_str}  next={next_run_str}{err_str}"
                )
            self.health_info.emit("")
        return runners_ok
