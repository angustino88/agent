#!/usr/bin/env bash
set -euo pipefail

BIN="/opt/labmango-agent/{{BINARY_NAME}}"
AGENT_HOME="/var/lib/labmango/agent"

mkdir -p "$AGENT_HOME"
chmod 0755 "$BIN"

# Re-register / refresh the systemd service unit if systemd is active on the host.
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  if systemctl is-active --quiet labmango-agent 2>/dev/null; then
    "$BIN" --home "$AGENT_HOME" service install
    systemctl restart labmango-agent || true
  elif [[ -f /etc/systemd/system/labmango-agent.service ]]; then
    "$BIN" --home "$AGENT_HOME" service install
  fi
fi
