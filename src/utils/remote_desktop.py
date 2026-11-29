"""Remote Desktop (RDP) session utilities for Windows."""
from __future__ import annotations

import ipaddress
import re
import socket
import subprocess

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _extract_ip(endpoint: str) -> str | None:
    """Extract a valid IPv4 or IPv6 address from a ``netstat -n`` host:port token."""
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


class RemoteDesktop:
    @staticmethod
    def get_client_hostname() -> str | None:
        """
        Get the FQDN (fully qualified domain name) of the remote desktop client computer.
        """
        ip = RemoteDesktop.get_client_ip()
        if not ip:
            return None  # socket.getfqdn(None) would return this computer's own name
        try:
            return socket.getfqdn(ip)
        except Exception:
            return None

    @staticmethod
    def get_host_hostnames() -> list[str]:
        """
        Get a list of FQDNs for all host computers with active RDP sessions.
        """
        return [socket.getfqdn(ip) for ip in RemoteDesktop.get_host_ips()]

    @staticmethod
    def get_client_ip() -> str | None:
        """
        Get the IP address of the remote desktop client.
        Returns None if not found.
        """
        for resp in _netstat_rdp_lines():
            parts = re.sub(r"\s+", ";", resp.strip()).split(";")
            if len(parts) == 4 and ":3389" in parts[1] and parts[3] == "ESTABLISHED":
                ip = _extract_ip(parts[2])
                if ip:
                    return ip
        return None

    @staticmethod
    def get_host_ips() -> list[str]:
        """
        Get a list of IP addresses for all hosts with active RDP sessions.
        """
        ips = []
        for resp in _netstat_rdp_lines():
            parts = re.sub(r"\s+", ";", resp.strip()).split(";")
            if len(parts) == 4 and ":3389" in parts[2] and parts[3] == "ESTABLISHED":
                ip = _extract_ip(parts[2])
                if ip:
                    ips.append(ip)
        return ips

    @staticmethod
    def is_connected() -> bool:
        """
        Check if there is an active RDP session.
        Returns True if connected, False otherwise.
        """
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

    @staticmethod
    def disconnect() -> None:
        """
        Disconnect the current RDP session.
        """
        try:
            subprocess.run(
                ["tsdiscon"],
                timeout=5,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
