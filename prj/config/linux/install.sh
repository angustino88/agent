#!/usr/bin/env bash
# ============================================================================
# {{APP_DISPLAY_NAME}} — Linux Installer & Uninstaller (v{{VERSION}})
#
# Usage:
#   sudo ./install.sh [install|uninstall] [options]
#
# Options:
#   --prefix <dir>      Install directory (default: /opt/labmango-agent)
#   --mode <mode>       Startup mode: desktop | service (default) | both | none
#   --start             Start the systemd service immediately after install
#   --user              Install user-scope systemd unit & ~/.config/autostart
#   --enroll-url <url>  Optional unattended enrollment server URL
#   --agent-uid <uuid>  Optional unattended enrollment agent UID
#                       (reads one-time grant from LABMANGO_AGENT_GRANT env var)
#   --ca-bundle <path>  Optional CA bundle for enrollment
#   --insecure          Allow http:// / skip TLS verification during enrollment
#   --purge-state       (uninstall) Also remove /var/lib/labmango/agent
#   --quiet             Minimal output
#   -h, --help          Show this help
# ============================================================================
set -euo pipefail

APP_NAME="{{APP_NAME}}"
APP_DISPLAY_NAME="{{APP_DISPLAY_NAME}}"
APP_VERSION="{{VERSION}}"
BINARY_NAME="{{BINARY_NAME}}"
SERVICE_NAME="labmango-agent"

ACTION="install"
PREFIX="/opt/labmango-agent"
MODE="service"
START_AFTER=0
USER_SCOPE=0
ENROLL_URL=""
AGENT_UID=""
CA_BUNDLE=""
INSECURE=0
PURGE_STATE=0
QUIET=0

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() {
  if [[ "$QUIET" -eq 0 ]]; then
    echo "$*"
  fi
}

usage() {
  cat <<EOF
${APP_DISPLAY_NAME} Linux Setup (v${APP_VERSION})

Usage:
  sudo ./install.sh [install|uninstall] [options]

Options:
  --prefix <dir>      Install directory (default: /opt/labmango-agent)
  --mode <mode>       Startup mode: service (default) | desktop | both | none
  --start             Start systemd service immediately after install
  --user              User-scope install (~/.local/opt/labmango-agent, systemd --user)
  --enroll-url <url>  Optional unattended enrollment URL (uses LABMANGO_AGENT_GRANT)
  --agent-uid <uuid>  Optional unattended enrollment agent UID
  --ca-bundle <path>  Optional CA bundle path for enrollment
  --insecure          Allow http:// and skip TLS check during enrollment
  --purge-state       On uninstall, also remove enrolled identity & outbox
  --quiet             Suppress informational logs
  -h, --help          Show this message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    install|uninstall) ACTION="$1"; shift ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    --mode) MODE="$2"; shift 2 ;;
    --start) START_AFTER=1; shift ;;
    --user) USER_SCOPE=1; PREFIX="${HOME}/.local/opt/labmango-agent"; shift ;;
    --enroll-url) ENROLL_URL="$2"; shift 2 ;;
    --agent-uid) AGENT_UID="$2"; shift 2 ;;
    --ca-bundle) CA_BUNDLE="$2"; shift 2 ;;
    --insecure) INSECURE=1; shift ;;
    --purge-state) PURGE_STATE=1; shift ;;
    --quiet) QUIET=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "[ERROR] Unknown argument: $1" >&2; exit 2 ;;
  esac
done

case "$MODE" in
  service|desktop|both|none) ;;
  *) echo "[ERROR] Invalid --mode '$MODE'. Expected: service, desktop, both, or none." >&2; exit 2 ;;
esac

if [[ "$USER_SCOPE" -eq 0 ]]; then
  BIN_LINK="/usr/local/bin/labmango-agent"
  DESKTOP_APP_FILE="/usr/share/applications/labmango.desktop"
  AUTOSTART_FILE="/etc/xdg/autostart/labmango.desktop"
  AGENT_HOME="${LABMANGO_AGENT_HOME:-/var/lib/labmango/agent}"
  MANIFEST_FILE="/var/lib/labmango/install_manifest.json"
else
  BIN_LINK="${HOME}/.local/bin/labmango-agent"
  DESKTOP_APP_FILE="${HOME}/.local/share/applications/labmango.desktop"
  AUTOSTART_FILE="${HOME}/.config/autostart/labmango.desktop"
  AGENT_HOME="${LABMANGO_AGENT_HOME:-${HOME}/.labmango/agent}"
  MANIFEST_FILE="${HOME}/.local/share/labmango/install_manifest.json"
fi

if [[ "$USER_SCOPE" -eq 0 && "$(id -u)" -ne 0 ]]; then
  echo "[ERROR] System-wide ${ACTION} requires root privileges (use sudo, or pass --user)." >&2
  exit 1
fi

stop_running_service() {
  if [[ "$USER_SCOPE" -eq 1 ]]; then
    systemctl --user stop "$SERVICE_NAME" 2>/dev/null || true
  else
    systemctl stop "$SERVICE_NAME" 2>/dev/null || true
  fi
}

do_install() {
  local src_bin="${SCRIPT_DIR}/${BINARY_NAME}"
  if [[ ! -x "$src_bin" ]]; then
    echo "[ERROR] Expected executable not found next to install.sh: ${src_bin}" >&2
    exit 1
  fi

  log "[INFO] Installing ${APP_DISPLAY_NAME} v${APP_VERSION} to ${PREFIX} (mode=${MODE})..."
  stop_running_service

  if [[ "$(realpath "$SCRIPT_DIR")" != "$(realpath -m "$PREFIX")" ]]; then
    mkdir -p "$PREFIX"
    # Replace old binaries cleanly while never touching AGENT_HOME
    rm -rf "${PREFIX:?}/_internal" "${PREFIX:?}/${BINARY_NAME}"
    cp -a "${SCRIPT_DIR}/." "${PREFIX}/"
  fi

  local installed_bin="${PREFIX}/${BINARY_NAME}"
  chmod 0755 "$installed_bin"

  mkdir -p "$(dirname "$BIN_LINK")"
  ln -sfn "$installed_bin" "$BIN_LINK"
  log "[INFO] Linked CLI: ${BIN_LINK} -> ${installed_bin}"

  # Optional unattended enrollment (never logs the grant)
  if [[ -n "$ENROLL_URL" && -n "$AGENT_UID" ]]; then
    if [[ -z "${LABMANGO_AGENT_GRANT:-}" ]]; then
      echo "[ERROR] --enroll-url and --agent-uid given, but LABMANGO_AGENT_GRANT is empty." >&2
      exit 2
    fi
    local enroll_args=(--home "$AGENT_HOME" enroll --url "$ENROLL_URL" --agent-uid "$AGENT_UID" --unattended)
    [[ -n "$CA_BUNDLE" ]] && enroll_args+=(--ca-bundle "$CA_BUNDLE")
    [[ "$INSECURE" -eq 1 ]] && enroll_args+=(--insecure)

    set +e
    "$installed_bin" "${enroll_args[@]}"
    local enroll_rc=$?
    set -e
    if [[ "$enroll_rc" -eq 0 ]]; then
      log "[OK] Enrolled agent ${AGENT_UID}."
    elif [[ "$enroll_rc" -eq 4 ]]; then
      log "[INFO] Agent already enrolled (exit 4); continuing."
    else
      echo "[ERROR] Enrollment failed with exit code ${enroll_rc}." >&2
      exit "$enroll_rc"
    fi
  fi

  # Desktop launcher & XDG autostart
  if [[ "$MODE" == "desktop" || "$MODE" == "both" ]]; then
    if [[ -f "${PREFIX}/labmango.desktop" ]]; then
      mkdir -p "$(dirname "$DESKTOP_APP_FILE")" "$(dirname "$AUTOSTART_FILE")"
      sed -e "s|{{INSTALL_PREFIX}}|${PREFIX}|g" \
          -e "s|{{BINARY_NAME}}|${BINARY_NAME}|g" \
          "${PREFIX}/labmango.desktop" > "$DESKTOP_APP_FILE"
      cp -f "$DESKTOP_APP_FILE" "$AUTOSTART_FILE"
      chmod 0644 "$DESKTOP_APP_FILE" "$AUTOSTART_FILE"
      log "[INFO] Installed XDG desktop entry & autostart."
    fi
  fi

  # systemd service
  if [[ "$MODE" == "service" || "$MODE" == "both" ]]; then
    local svc_args=(--home "$AGENT_HOME" service install)
    [[ "$USER_SCOPE" -eq 1 ]] && svc_args+=(--user)
    [[ "$START_AFTER" -eq 1 ]] && svc_args+=(--start)
    "$installed_bin" "${svc_args[@]}"
  fi

  mkdir -p "$(dirname "$MANIFEST_FILE")"
  cat > "$MANIFEST_FILE" <<JSON
{
  "appName": "${APP_NAME}",
  "version": "${APP_VERSION}",
  "prefix": "${PREFIX}",
  "binary": "${BINARY_NAME}",
  "mode": "${MODE}",
  "userScope": $( [[ "$USER_SCOPE" -eq 1 ]] && echo "true" || echo "false" ),
  "agentHome": "${AGENT_HOME}",
  "installedAtUtc": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
JSON

  log "[INFO] Running offline diagnostics..."
  "$installed_bin" --home "$AGENT_HOME" doctor --offline || true
  log "[OK] ${APP_DISPLAY_NAME} v${APP_VERSION} installed."
}

do_uninstall() {
  log "[INFO] Uninstalling ${APP_DISPLAY_NAME} from ${PREFIX}..."
  local installed_bin="${PREFIX}/${BINARY_NAME}"
  if [[ -x "$installed_bin" ]]; then
    local svc_args=(--home "$AGENT_HOME" service uninstall)
    [[ "$USER_SCOPE" -eq 1 ]] && svc_args+=(--user)
    "$installed_bin" "${svc_args[@]}" 2>/dev/null || true
  else
    stop_running_service
  fi

  rm -f "$BIN_LINK" "$DESKTOP_APP_FILE" "$AUTOSTART_FILE" "$MANIFEST_FILE"
  if [[ -d "$PREFIX" ]]; then
    rm -rf "$PREFIX"
  fi

  if [[ "$PURGE_STATE" -eq 1 && -d "$AGENT_HOME" ]]; then
    log "[INFO] Purging agent state at ${AGENT_HOME} (--purge-state)..."
    rm -rf "$AGENT_HOME"
  elif [[ -d "$AGENT_HOME" ]]; then
    log "[INFO] Preserved agent identity & outbox at ${AGENT_HOME} (pass --purge-state to remove)."
  fi
  log "[OK] ${APP_DISPLAY_NAME} uninstalled."
}

if [[ "$ACTION" == "uninstall" ]]; then
  do_uninstall
else
  do_install
fi
