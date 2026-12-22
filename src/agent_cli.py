"""Lab Mango agent command line (docs/agent-platform/agent-cli.md in lab-mango).

    labmango-agent enroll --url <server-url> --agent-uid <uuid> [--grant <grant>] [--unattended]
    labmango-agent run [--once] [--json-logs] [--log-level INFO]
    labmango-agent service install [--start] | start | stop | restart | status [--json] | uninstall
    labmango-agent service connect-app   (Windows)
    labmango-agent status [--json]
    labmango-agent doctor [--json] [--offline]
    labmango-agent unenroll [--yes]
    labmango-agent version [--json]

Exit codes for ``enroll``: 0 enrolled, 2 invalid or expired grant, 3 key proof rejected,
4 conflict or enrolled as another agent, 5 backend unreachable, 6 already enrolled as this agent,
7 the service is enrolled but the desktop app is not connected yet, 1 anything else.
``status`` exits 0 only when a heartbeat to the backend succeeds right now.
``doctor`` exits 0 when no checks fail (warnings are allowed).

Windows: the service has its own state folder that no user can write (``src/core/winsys.py``). ``enroll`` run as
administrator enrolls the service and gives the desktop app a key of its own; ``status``, ``doctor`` and
``unenroll`` run as administrator look at the service. ``--home`` always means that one folder.

Runs without Qt. The packaged app forwards these sub-commands here from ``main.py``.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import platform
import sys
from dataclasses import replace
from pathlib import Path
from typing import Optional, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.agent_api import (  # noqa: E402
    AgentApiClient,
    AlreadyEnrolled,
    AgentKey,
    DesktopIdentityStore,
    IdentityStore,
    SessionLogOutbox,
    default_agent_home,
    enroll,
    errors,
    load_credentials,
)
from src.core.agent_api.desktop_identity import clear_managed, load_managed, save_managed  # noqa: E402
from src.core.agent_api.identity import atomic_write, service_identity_store  # noqa: E402
from src.core.program_folder import ProgramFolderError, check_program_folder, prepare_program_folder  # noqa: E402
from src.core.runtime import (  # noqa: E402
    AgentRunner,
    AlreadyRunningError,
    ProcessLock,
    RunnerConfig,
    RuntimeStateStore,
    ServiceError,
    configure_agent_logging,
    get_service_backend,
    inspect_lock,
    is_pid_alive,
    run_diagnostics,
)
from src.core.winsys import is_elevated, service_home  # noqa: E402

COMMANDS = ("enroll", "run", "service", "status", "doctor", "unenroll", "version")
GRANT_ENV = "LABMANGO_AGENT_GRANT"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_GRANT = 2
EXIT_PROOF = 3
EXIT_CONFLICT = 4
EXIT_UNREACHABLE = 5
EXIT_ALREADY_ENROLLED = 6  # as the very agent that was asked for, and the backend accepts its key
EXIT_APP_NOT_CONNECTED = 7  # the service is enrolled, the desktop app got no key: service connect-app

CA_BUNDLE_FILE = "ca-bundle.pem"


def _agent_version() -> str:
    try:
        from prj.config.version.version_config import VersionConfig

        return str(VersionConfig.APP_VERSION)
    except Exception:
        return "0.0.0"


def _fingerprint() -> str:
    try:
        from src.utils.fingerprint import get_hardware_fingerprint

        return get_hardware_fingerprint()
    except Exception:
        return ""


def _tls_verify(args: argparse.Namespace) -> bool | str:
    if getattr(args, "insecure", False):
        return False
    return args.ca_bundle or True


def _store(args: argparse.Namespace) -> IdentityStore:
    """The desktop app's store, or the one folder named by ``--home``."""
    if args.home or os.environ.get("LABMANGO_AGENT_HOME"):
        return IdentityStore(args.home or default_agent_home())
    return DesktopIdentityStore(default_agent_home())


def _is_windows() -> bool:
    return sys.platform == "win32"


def _manages_service(args: argparse.Namespace) -> bool:
    """An administrator on Windows who named no folder works on the service."""
    return _is_windows() and not args.home and not os.environ.get("LABMANGO_AGENT_HOME") and is_elevated()


def _inspected_store(args: argparse.Namespace) -> IdentityStore:
    """What ``status``, ``doctor`` and ``unenroll`` look at: the service once it is enrolled, else the shared one."""
    if _manages_service(args):
        store = service_identity_store()
        if store.load() is not None:
            return store
    return _store(args)


def _cli_logger() -> logging.Logger:
    """Warnings of an interactive command, on stderr."""
    logger = logging.getLogger("labmango.cli")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.WARNING)
        logger.propagate = False
    return logger


def _connect_desktop_app(service_store: IdentityStore) -> bool:
    """Give the desktop app a key of its own, registered by the service's key.

    The app runs as whoever is signed in, so every user of this computer can read its key; only administrators can
    change it (``desktop_identity``). The backend refuses that key on the command routes. The service's key is never
    copied, and nothing is written to or deleted from a folder that users can write.
    """
    identity, key = load_credentials(service_store)
    if identity is None or key is None:
        print("The service is not enrolled; run enroll as administrator.", file=sys.stderr)
        return False
    try:
        # One at a time: else the backend could keep the key of one run and this computer that of the other.
        with ProcessLock(service_store.directory / "app-key.lock", mode="connect-app"):
            app_key = AgentKey.generate()
            verify = identity.extra.get("tls_verify", True)
            ca_bundle = Path(verify).read_bytes().decode("latin-1") if isinstance(verify, str) else ""
            with AgentApiClient(identity.backend_url, identity=identity, key=key, verify=verify, timeout=10) as client:
                client.set_app_key(app_key.public_key_b64url)
            save_managed(
                replace(
                    identity,
                    key_storage="software",
                    public_key_sha256=app_key.public_key_sha256,
                    extra={"tls_verify": True if ca_bundle else verify},
                ),
                app_key,
                ca_bundle=ca_bundle,
            )
    except (errors.AgentApiError, AlreadyRunningError, OSError, ValueError) as error:
        print(
            f"Warning: the desktop app is not connected: {error}. Run service connect-app as administrator later.",
            file=sys.stderr,
        )
        return False
    print("The desktop app has its own key.")
    return True


def _is_app_connected(service_store: IdentityStore) -> bool:
    """Whether the app's identity is the service's agent and the backend does not refuse its key."""
    service, managed = service_store.load(), load_managed()
    if service is None or managed is None:
        return False
    identity, key = managed
    if (identity.agent_uid, identity.backend_url) != (service.agent_uid, service.backend_url):
        return False
    verify = service.extra.get("tls_verify", True)
    with AgentApiClient(identity.backend_url, identity=identity, key=key, verify=verify, timeout=10) as client:
        try:
            client.heartbeat(agent_version=_agent_version())
        except errors.Unauthenticated:
            return False
        except errors.AgentApiError:
            pass  # says nothing about the key
    return True


def _read_grant(args: argparse.Namespace) -> Optional[str]:
    grant = args.grant or os.environ.get(GRANT_ENV)
    if grant:
        return grant.strip()
    if args.unattended or sys.stdin is None or not sys.stdin.isatty():
        return None
    return getpass.getpass("Enrollment grant: ").strip() or None


def cmd_enroll(args: argparse.Namespace) -> int:
    grant = _read_grant(args)
    if not grant:
        print(f"No grant given: use --grant, {GRANT_ENV} or run interactively.", file=sys.stderr)
        return EXIT_GRANT
    if args.url.startswith("http://") and not args.insecure:
        print("Refusing a plain-HTTP backend URL; use HTTPS (or --insecure for local testing).", file=sys.stderr)
        return EXIT_ERROR
    for_service = _manages_service(args)
    store = service_identity_store() if for_service else _store(args)
    if not for_service and isinstance(store, DesktopIdentityStore) and store.is_managed:
        print("An administrator enrolled this computer; run enroll as administrator.", file=sys.stderr)
        return EXIT_ERROR
    verify = stored_verify = _tls_verify(args)
    bundle: Optional[bytes] = None
    if for_service and isinstance(verify, str):
        try:
            bundle = Path(verify).read_bytes()
        except OSError as error:
            print(f"Cannot read the CA bundle (one PEM file): {error}", file=sys.stderr)
            return EXIT_ERROR
        stored_verify = str(store.directory / CA_BUNDLE_FILE)
    try:
        identity = enroll(
            store,
            backend_url=args.url,
            agent_uid=args.agent_uid,
            grant=grant,
            agent_version=_agent_version(),
            fingerprint="" if args.no_fingerprint else _fingerprint(),
            verify=verify,
            extra={"tls_verify": stored_verify},
            before_save=None if bundle is None else lambda: _save_ca_bundle(store, bundle),
            logger=_cli_logger(),
        )
    except ValueError as error:
        print(f"Enrollment failed: {error}", file=sys.stderr)
        return EXIT_ERROR
    except AlreadyEnrolled as error:
        print(f"Enrollment failed: {error.args[0]}", file=sys.stderr)
        if error.code != "already_enrolled":
            return EXIT_CONFLICT
        current = store.load()
        if bundle is not None and current is not None:  # the backend just answered with this bundle
            _save_ca_bundle(store, bundle)
            store.save(replace(current, extra={**current.extra, "tls_verify": stored_verify}))
        if for_service and not _is_app_connected(store) and not _connect_desktop_app(store):
            return EXIT_APP_NOT_CONNECTED
        return EXIT_ALREADY_ENROLLED
    except errors.EnrollmentRejected as error:
        if error.code == "invalid_proof" or (not error.code and "proof" in str(error).lower()):
            print(f"Enrollment rejected (key proof invalid): {error}", file=sys.stderr)
            return EXIT_PROOF
        if error.code == "invalid_request":
            print(f"Enrollment rejected (invalid request): {error}", file=sys.stderr)
            return EXIT_ERROR
        print(f"Enrollment rejected (grant invalid, expired or used): {error}", file=sys.stderr)
        return EXIT_GRANT
    except errors.EnrollmentConflict as error:
        print(f"Enrollment conflict: {error}", file=sys.stderr)
        return EXIT_CONFLICT
    except errors.BackendUnreachable as error:
        print(f"Backend unreachable: {error}", file=sys.stderr)
        return EXIT_UNREACHABLE
    except errors.AgentApiError as error:
        print(f"Enrollment failed: {error}", file=sys.stderr)
        return EXIT_ERROR
    finally:
        grant = None  # best effort: drop the grant reference

    print(f"Enrolled agent {identity.agent_uid} with backend {identity.backend_key} ({identity.key_storage} key).")
    if for_service:
        return EXIT_OK if _connect_desktop_app(store) else EXIT_APP_NOT_CONNECTED
    if _is_windows() and not args.home:
        print("Only the desktop app is enrolled. Run enroll as administrator to enroll the Windows service.")
    return EXIT_OK


def _save_ca_bundle(store: IdentityStore, bundle: bytes) -> None:
    """The service keeps its own copy: users may be able to change or remove the original."""
    store.directory.mkdir(parents=True, exist_ok=True)
    atomic_write(store.directory / CA_BUNDLE_FILE, bundle)


def cmd_run(args: argparse.Namespace) -> int:
    store = _store(args)
    logger, log_file = configure_agent_logging(
        store.directory / "logs",
        level=args.log_level,
        json_logs=args.json_logs,
        console=True,
    )
    config = RunnerConfig(
        log_file=str(log_file) if log_file else None,
        heartbeat_interval_s=max(5.0, float(args.heartbeat_interval)),
        policy_interval_s=max(10.0, float(args.policy_interval)),
        state_interval_s=max(30.0, float(args.state_interval)),
        license_interval_s=max(60.0, float(args.license_interval)),
        enable_license_checks=not args.no_licenses,
        enable_state_reporting=not args.no_state,
        enable_device_observations=not args.no_devices,
        enable_activity_reporting=not args.no_activity,
        use_lock=not args.no_lock,
        mode="daemon",
        agent_version=_agent_version(),
    )
    runner = AgentRunner(store, config=config, logger=logger)
    try:
        if args.once:
            summary = runner.run_once()
            if args.json_logs:
                print(
                    json.dumps(
                        {
                            "enrolled": summary.enrolled,
                            "heartbeat_ok": summary.heartbeat_ok,
                            "session_logs_sent": summary.session_logs_sent,
                            "policy_synced": summary.policy_synced,
                            "state_reported": summary.state_reported,
                            "devices_reported": summary.devices_reported,
                            "activity_reported": summary.activity_reported,
                            "license_checks_run": summary.license_checks_run,
                            "clock_skew_seconds": summary.clock_skew_seconds,
                            "error": summary.error,
                        }
                    )
                )
            return EXIT_OK if summary.heartbeat_ok else EXIT_ERROR
        return runner.run_forever()
    except AlreadyRunningError as error:
        print(f"Runner start failed: {error}", file=sys.stderr)
        return EXIT_CONFLICT


def cmd_connect_app(args: argparse.Namespace) -> int:
    if not _manages_service(args):
        print("Run this as administrator on Windows, without --home.", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK if _connect_desktop_app(service_identity_store()) else EXIT_ERROR


def _is_program_safe() -> bool:
    """Whether no user can change the program the service runs as SYSTEM; says why not."""
    if not getattr(sys, "frozen", False):
        print(
            "Refusing to install the service from source: it runs as SYSTEM, and users could change the code. For "
            "development pass --allow-unsafe-folder.",
            file=sys.stderr,
        )
        return False
    try:
        check_program_folder(Path(sys.executable).parent)
        return True
    except (ProgramFolderError, OSError) as error:
        print(
            f"Not set up: this program runs with full rights, and its folder is not safe. {error} Install the package "
            "(choco install), which protects the folder first, or unpack below Program Files.",
            file=sys.stderr,
        )
        return False


def cmd_program_folder(args: argparse.Namespace) -> int:
    if not _is_windows():
        print("Only for Windows.", file=sys.stderr)
        return EXIT_ERROR
    if args.service_action == "check-folder":
        return EXIT_OK if _is_program_safe() else EXIT_ERROR
    try:
        for change in prepare_program_folder(args.path, program=Path(sys.executable).name):
            print(change)
        print(f"Only administrators can change {args.path}.")
        return EXIT_OK
    except (ProgramFolderError, OSError) as error:
        print(f"Not installed. {error}", file=sys.stderr)
        return EXIT_ERROR


def cmd_service(args: argparse.Namespace) -> int:
    # The Windows service has one fixed home, whatever --home says.
    home = service_home() if _is_windows() else _store(args).directory
    action = args.service_action
    if action == "run-windows-service":
        from src.core.runtime.windows_service import run_windows_service

        try:
            return run_windows_service(agent_version=_agent_version())
        except Exception as error:
            print(f"Windows service host failed: {error}", file=sys.stderr)
            return EXIT_ERROR

    backend = get_service_backend(
        agent_home=home,
        service_name=getattr(args, "service_name", None),
        user_scope=bool(getattr(args, "user", False)),
        run_as_user=getattr(args, "run_as_user", None),
    )
    try:
        if action == "install":
            if _is_windows() and not args.allow_unsafe_folder and not _is_program_safe():
                return EXIT_ERROR
            svc_status = backend.install(start=bool(args.start))
            verb = "Installed and started" if args.start else "Installed"
            print(f"{verb} service {svc_status.service_name} ({svc_status.platform}, state={svc_status.state}).")
            if _is_windows() and service_identity_store().load() is None:
                print(
                    "Warning: the service is not enrolled. Run enroll as administrator with a new grant, also on a "
                    "computer that an earlier version enrolled.",
                    file=sys.stderr,
                )
            return EXIT_OK
        if action == "start":
            svc_status = backend.start()
            print(f"Started service {svc_status.service_name} (state={svc_status.state}).")
            return EXIT_OK
        if action == "stop":
            svc_status = backend.stop()
            print(f"Stopped service {svc_status.service_name} (state={svc_status.state}).")
            return EXIT_OK
        if action == "restart":
            svc_status = backend.restart()
            print(f"Restarted service {svc_status.service_name} (state={svc_status.state}).")
            return EXIT_OK
        if action == "uninstall":
            svc_status = backend.uninstall()
            print(f"Uninstalled service {svc_status.service_name} (state={svc_status.state}).")
            return EXIT_OK
        if action == "status":
            svc_status = backend.status()
            if getattr(args, "json", False):
                print(json.dumps(svc_status.to_dict(), indent=2))
            else:
                for name, value in svc_status.to_dict().items():
                    print(f"{name:14} {value}")
            return EXIT_OK if svc_status.running else EXIT_ERROR
    except ServiceError as error:
        print(f"Service {action} failed: {error}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_ERROR


def cmd_status(args: argparse.Namespace) -> int:
    store = _inspected_store(args)
    identity, key = load_credentials(store)
    locked, lock_meta = inspect_lock(store.directory / "runner.lock")
    runtime_state = RuntimeStateStore(store.directory).load()
    outbox_pending = SessionLogOutbox(store.directory / "session_log_outbox.json").count()
    try:
        svc_status = get_service_backend(agent_home=store.directory).status().to_dict()
    except Exception:
        svc_status = {"installed": False, "running": False, "state": "unknown"}

    runner_active = locked or (lock_meta is not None and is_pid_alive(lock_meta.pid))
    report: dict = {
        "version": _agent_version(),
        "enrolled": bool(identity and identity.is_enrolled),
        "state": identity.state if identity else "not_enrolled",
        "agent_uid": identity.agent_uid if identity else None,
        "backend_url": identity.backend_url if identity else None,
        "backend_key": identity.backend_key if identity else None,
        "key_storage": identity.key_storage if identity else None,
        "key_available": key is not None,
        "agent_home": str(store.directory),
        "outbox_pending": outbox_pending,
        "service": svc_status,
        "runner": {
            "active": runner_active,
            "pid": lock_meta.pid if lock_meta and runner_active else None,
            "state": runtime_state.state if runtime_state else None,
            "last_heartbeat_at": runtime_state.last_heartbeat_at if runtime_state else None,
        },
        "heartbeat": None,
    }
    exit_code = EXIT_ERROR
    if identity and identity.is_enrolled and key is not None:
        verify = identity.extra.get("tls_verify", True)
        with AgentApiClient(identity.backend_url, identity=identity, key=key, verify=verify, timeout=10) as client:
            try:
                beat = client.heartbeat(agent_version=_agent_version())
                report["heartbeat"] = {
                    "ok": True,
                    "status": beat.status,
                    "last_seen_at": beat.last_seen_at.isoformat() if beat.last_seen_at else None,
                }
                exit_code = EXIT_OK
            except errors.AgentApiError as error:
                report["heartbeat"] = {"ok": False, "error": str(error)}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for name, value in report.items():
            print(f"{name:14} {value}")
    return exit_code


def cmd_doctor(args: argparse.Namespace) -> int:
    store = _inspected_store(args)
    report = run_diagnostics(
        store,
        agent_version=_agent_version(),
        offline=bool(args.offline),
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"Lab Mango Agent Doctor  (v{report.agent_version})")
        print(f"Agent home: {report.agent_home}")
        print("-" * 72)
        for check in report.checks:
            badge = check.status.upper().ljust(4)
            print(f"  [{badge}] {check.name:<14} {check.summary}")
            if check.remediation:
                print(f"         -> {check.remediation}")
        print("-" * 72)
        print(f"Overall: {report.overall.upper()}")
    return EXIT_OK if report.ok else EXIT_ERROR


def cmd_unenroll(args: argparse.Namespace) -> int:
    store = _inspected_store(args)
    is_service = _manages_service(args) and not isinstance(store, DesktopIdentityStore)
    identity = store.load()
    if identity is None:
        print("Not enrolled.")
        return EXIT_OK
    if isinstance(store, DesktopIdentityStore):
        if store.is_managed and not _manages_service(args):
            print("An administrator enrolled this computer; run unenroll as administrator.", file=sys.stderr)
            return EXIT_ERROR
        if _manages_service(args) and not store.is_managed:
            # An administrator deletes nothing in a folder where users can put links to other places.
            print("Only the desktop app is enrolled; run unenroll as the user who enrolled it.", file=sys.stderr)
            return EXIT_ERROR
    locked, lock_meta = inspect_lock(store.directory / "runner.lock")
    if locked:
        pid_note = f" (pid={lock_meta.pid})" if lock_meta else ""
        print(
            f"Warning: an agent runner is currently running{pid_note}; stop or uninstall the service afterwards.",
            file=sys.stderr,
        )
    if not args.yes:
        if sys.stdin is None or not sys.stdin.isatty():
            print("Refusing to unenroll without --yes in a non-interactive session.", file=sys.stderr)
            return EXIT_ERROR
        answer = input(f"Delete the local identity and key of agent {identity.agent_uid}? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            return EXIT_ERROR
    if is_service:
        store.clear()
    if _manages_service(args):
        clear_managed()
    else:
        store.clear()
    print(
        f"Removed local identity {identity.agent_uid}. Ask an operator to revoke or decommission it "
        "in Lab Mango; the backend still lists it until then."
    )
    return EXIT_OK


def cmd_version(args: argparse.Namespace) -> int:
    info = {
        "version": _agent_version(),
        "python": platform.python_version(),
        "platform": sys.platform,
        "arch": platform.machine(),
        "agent_home": str(args.home or default_agent_home()),
    }
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        print(f"labmango-agent {info['version']} ({info['platform']}/{info['arch']}, Python {info['python']})")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="labmango-agent",
        description="Lab Mango agent enrollment, background runner, service control, and diagnostics",
    )
    parser.add_argument("--home", help="agent state folder (default: machine-wide, or LABMANGO_AGENT_HOME)")
    sub = parser.add_subparsers(dest="command", required=True)

    # enroll
    p_enroll = sub.add_parser("enroll", help="enroll this computer with a one-time grant")
    p_enroll.add_argument(
        "--url",
        required=True,
        help="server URL from the web app's setup dialog (production: Nginx/Router; development: backend)",
    )
    p_enroll.add_argument("--agent-uid", required=True, help="the pending agent created by the operator")
    p_enroll.add_argument("--grant", help=f"one-time grant (eg_...); also read from {GRANT_ENV}")
    p_enroll.add_argument("--unattended", action="store_true", help="never prompt; fail if no grant is given")
    p_enroll.add_argument("--ca-bundle", help="CA bundle used to verify the backend's TLS certificate")
    p_enroll.add_argument(
        "--insecure", action="store_true", help="allow http:// and skip TLS verification (testing only)"
    )
    p_enroll.add_argument("--no-fingerprint", action="store_true", help="do not send the hardware fingerprint")
    p_enroll.set_defaults(func=cmd_enroll)

    # run
    p_run = sub.add_parser("run", help="run the headless agent daemon in the foreground")
    p_run.add_argument("--once", action="store_true", help="run a single sync cycle and exit")
    p_run.add_argument("--heartbeat-interval", type=float, default=60.0, help="heartbeat interval in seconds")
    p_run.add_argument("--policy-interval", type=float, default=120.0, help="monitoring policy sync interval (s)")
    p_run.add_argument("--state-interval", type=float, default=300.0, help="equipment state sync interval (s)")
    p_run.add_argument("--license-interval", type=float, default=900.0, help="license check sync interval (s)")
    p_run.add_argument("--no-licenses", action="store_true", help="disable license check execution")
    p_run.add_argument("--no-state", action="store_true", help="disable equipment state reporting")
    p_run.add_argument("--no-devices", action="store_true", help="disable PnP/USB device observation reporting")
    p_run.add_argument("--no-activity", action="store_true", help="disable headless activity reporting")
    p_run.add_argument("--json-logs", action="store_true", help="emit structured JSON log lines")
    p_run.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="log verbosity (default: INFO)",
    )
    p_run.add_argument("--no-lock", action="store_true", help="do not acquire the single-instance lockfile")
    p_run.set_defaults(func=cmd_run)

    # service
    p_service = sub.add_parser("service", help="install and control the background OS service")
    svc_sub = p_service.add_subparsers(dest="service_action", required=True)

    p_svc_install = svc_sub.add_parser("install", help="register the agent as an OS service")
    p_svc_install.add_argument("--start", action="store_true", help="start the service immediately after installing")
    p_svc_install.add_argument(
        "--user", action="store_true", help="install in user scope (systemd --user / LaunchAgent)"
    )
    p_svc_install.add_argument("--run-as-user", help="Linux systemd User= account for system-wide installs")
    p_svc_install.add_argument("--service-name", help="override the default OS service name")
    p_svc_install.add_argument(
        "--allow-unsafe-folder",
        action="store_true",
        help="Windows, development only: run the service from a folder users may be able to change",
    )
    p_svc_install.set_defaults(func=cmd_service)

    for action, help_text in (
        ("start", "start the installed service"),
        ("stop", "stop the running service"),
        ("restart", "restart the installed service"),
        ("uninstall", "stop and remove the installed service"),
    ):
        p_act = svc_sub.add_parser(action, help=help_text)
        p_act.add_argument("--user", action="store_true", help="target user-scope service")
        p_act.add_argument("--service-name", help="override the default OS service name")
        p_act.set_defaults(func=cmd_service)

    p_svc_status = svc_sub.add_parser("status", help="show OS service status")
    p_svc_status.add_argument("--json", action="store_true")
    p_svc_status.add_argument("--user", action="store_true", help="target user-scope service")
    p_svc_status.add_argument("--service-name", help="override the default OS service name")
    p_svc_status.set_defaults(func=cmd_service)

    p_svc_app = svc_sub.add_parser(
        "connect-app", help="Windows: give the desktop app a new key of its own (enroll does this already)"
    )
    p_svc_app.set_defaults(func=cmd_connect_app)

    # For the installer: before it copies the program, and before setup registers it.
    p_svc_prepare = svc_sub.add_parser("prepare-folder", help=argparse.SUPPRESS)
    p_svc_prepare.add_argument("path")
    p_svc_prepare.set_defaults(func=cmd_program_folder)
    svc_sub.add_parser("check-folder", help=argparse.SUPPRESS).set_defaults(func=cmd_program_folder)

    p_svc_win = svc_sub.add_parser("run-windows-service", help=argparse.SUPPRESS)
    p_svc_win.set_defaults(func=cmd_service)

    # status
    p_status = sub.add_parser("status", help="show identity, service state, and send a live heartbeat")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    # doctor
    p_doctor = sub.add_parser("doctor", help="run preflight and runtime diagnostics")
    p_doctor.add_argument("--json", action="store_true")
    p_doctor.add_argument("--offline", action="store_true", help="skip network checks against the backend")
    p_doctor.set_defaults(func=cmd_doctor)

    # unenroll
    p_unenroll = sub.add_parser("unenroll", help="delete the local identity and key")
    p_unenroll.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    p_unenroll.set_defaults(func=cmd_unenroll)

    # version
    p_version = sub.add_parser("version", help="print agent version and runtime platform")
    p_version.add_argument("--json", action="store_true")
    p_version.set_defaults(func=cmd_version)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
