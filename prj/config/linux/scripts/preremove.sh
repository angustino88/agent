#!/usr/bin/env bash
set -euo pipefail

# On Debian `prerm` receives "remove" vs "upgrade"; on RPM `$1 == 0` is final removal.
ACTION="${1:-remove}"
if [[ "$ACTION" == "upgrade" || "$ACTION" == "1" ]]; then
  if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
    systemctl stop labmango-agent 2>/dev/null || true
  fi
  exit 0
fi

BIN="/opt/labmango-agent/{{BINARY_NAME}}"
if [[ -x "$BIN" ]] && command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  "$BIN" --home /var/lib/labmango/agent service uninstall 2>/dev/null || true
fi
