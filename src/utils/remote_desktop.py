"""Remote desktop / remote session utilities (Windows RDP + Linux logind/SSH/xrdp/VNC)."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import subprocess

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LINUX_REMOTE_PORTS = (":3389", ":5900", ":22")


def _extract_ip(endpoint: str) -> str | None:
    """Extract a valid IPv4 or IPv6 address from a ``host:port`` token."""
    token = (endpoint or "").strip()
    if not token:
        return None
    if token.startswith("["):
        end = token.find("]")
        if end == -1:
            return None
        host = token[1:end]
    else:
        host = token.rsplit(":", 1)[0]
    host = host.split("%", 1)[0].strip()  # strip IPv6 zone index (e.g. %12)
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None


def _valid_ip(value: str | None) -> str | None:
    token = (value or "").strip().split("%", 1)[0]
    if not token:
        return None
    try:
        return str(ipaddress.ip_address(token))
    except ValueError:
        return None


def _netstat_rdp_lines() -> list[str]:
    try:
        completed = subprocess.run(
            ["netstat", "-n"],
            capture_output=True,
            text=True,
            encoding="latin1",
            errors="replace",
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in completed.stdout.splitlines() if ":3389" in line]


def _linux_ss_established_lines() -> list[str]:
    try:
        completed = subprocess.run(
            ["ss", "-tnH", "state", "established"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return completed.stdout.splitlines()


def _linux_loginctl_property(prop: str) -> str:
    session_id = os.environ.get("XDG_SESSION_ID", "").strip()
    if not session_id:
        return ""
    try:
        completed = subprocess.run(
            ["loginctl", "show-session", session_id, "-p", prop, "--value"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return (completed.stdout or "").strip()


class RemoteDesktop:
    @staticmethod
    def get_client_hostname() -> str | None:
        """Get the FQDN (fully qualified domain name) of the remote client computer."""
        ip = RemoteDesktop.get_client_ip()
        if not ip:
            return None  # socket.getfqdn(None) would return this computer's own name
        try:
            return socket.getfqdn(ip)
        except Exception:
            return None

    @staticmethod
    def get_host_hostnames() -> list[str]:
        """Get a list of FQDNs for all host computers with active remote sessions."""
        return [socket.getfqdn(ip) for ip in RemoteDesktop.get_host_ips()]

    @staticmethod
    def get_client_ip() -> str | None:
        """Get the IP address of the remote client, or None when local / not found."""
        # Windows RDP netstat check (also used by cross-platform unit tests mocking _netstat_rdp_lines)
        for resp in _netstat_rdp_lines():
            parts = re.sub(r"\s+", ";", resp.strip()).split(";")
            if len(parts) == 4 and ":3389" in parts[1] and parts[3] == "ESTABLISHED":
                ip = _extract_ip(parts[2])
                if ip:
                    return ip

        if os.name == "nt":
            return None

        # Linux: SSH environment, systemd-logind RemoteHost, or ss (xrdp/VNC/SSH)
        for env_key in ("SSH_CONNECTION", "SSH_CLIENT"):
            raw = os.environ.get(env_key, "").strip()
            if raw:
                ip = _valid_ip(raw.split()[0])
                if ip:
                    return ip

        remote_host = _linux_loginctl_property("RemoteHost")
        if remote_host:
            ip = _valid_ip(remote_host)
            if ip:
                return ip

        for line in _linux_ss_established_lines():
            parts = line.split()
            if len(parts) >= 4:
                local_ep, peer_ep = parts[2], parts[3]
                if any(local_ep.endswith(port) for port in _LINUX_REMOTE_PORTS):
                    ip = _extract_ip(peer_ep)
                    if ip:
                        return ip
        return None

    @staticmethod
    def get_host_ips() -> list[str]:
        """Get a list of IP addresses for outbound remote sessions."""
        ips = []
        for resp in _netstat_rdp_lines():
            parts = re.sub(r"\s+", ";", resp.strip()).split(";")
            if len(parts) == 4 and ":3389" in parts[2] and parts[3] == "ESTABLISHED":
                ip = _extract_ip(parts[2])
                if ip:
                    ips.append(ip)
        if ips or os.name == "nt":
            return ips

        for line in _linux_ss_established_lines():
            parts = line.split()
            if len(parts) >= 4 and (parts[3].endswith(":3389") or parts[3].endswith(":5900")):
                ip = _extract_ip(parts[3])
                if ip:
                    ips.append(ip)
        return ips

    @staticmethod
    def is_connected() -> bool:
        """Return True if an active remote desktop / remote session is connected."""
        if os.name == "nt":
            try:
                output = subprocess.check_output(
                    ["qwinsta"],
                    stderr=subprocess.STDOUT,
                    timeout=5,
                    creationflags=_CREATE_NO_WINDOW,
                ).decode("latin1", errors="replace")
            except (OSError, subprocess.SubprocessError):
                return False
            return any("rdp-tcp#" in line and "Active" in line for line in output.splitlines())

        if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT"):
            return True
        if _linux_loginctl_property("Remote").lower() == "yes":
            return True
        for line in _linux_ss_established_lines():
            parts = line.split()
            if len(parts) >= 4 and (parts[2].endswith(":3389") or parts[2].endswith(":5900")):
                return True
        return False

    @staticmethod
    def disconnect() -> None:
        """Disconnect the current remote session."""
        if os.name == "nt":
            try:
                subprocess.run(
                    ["tsdiscon"],
                    timeout=5,
                    creationflags=_CREATE_NO_WINDOW,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                pass
            return

        session_id = os.environ.get("XDG_SESSION_ID", "").strip()
        if session_id:
            try:
                subprocess.run(["loginctl", "terminate-session", session_id], timeout=5, check=False)
                return
            except (OSError, subprocess.SubprocessError):
                pass
        RemoteDesktop.lock_workstation()

    @staticmethod
    def lock_workstation() -> None:
        """Lock the interactive workstation screen (Windows LockWorkStation / Linux loginctl)."""
        if os.name == "nt":
            import ctypes

            ctypes.windll.user32.LockWorkStation()
            return

        session_id = os.environ.get("XDG_SESSION_ID", "").strip()
        commands = [
            ["loginctl", "lock-session", session_id] if session_id else ["loginctl", "lock-session"],
            ["xdg-screensaver", "lock"],
            ["gnome-screensaver-command", "-l"],
        ]
        for cmd in commands:
            try:
                res = subprocess.run(cmd, capture_output=True, timeout=5, check=False)
                if res.returncode == 0:
                    return
            except (OSError, subprocess.SubprocessError):
                continue
