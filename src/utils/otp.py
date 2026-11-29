"""One-Time Password (OTP) generation and validation."""
from __future__ import annotations

import hmac
import secrets
import threading
import time


class OTPService:
    """Thread-safe in-memory OTP generation, storage and validation."""

    def __init__(self, length: int = 6, validity_seconds: int = 300, max_attempts: int = 5):
        self.length = length
        self.validity_seconds = validity_seconds
        self.max_attempts = max(1, int(max_attempts))
        self._lock = threading.Lock()
        self._store: dict[str, dict[str, str | float | int]] = {}

    def generate_otp(self, username: str) -> str:
        """Generate and store a new OTP for *username*."""
        otp = "".join(str(secrets.randbelow(10)) for _ in range(self.length))
        expires_at = time.time() + self.validity_seconds
        with self._lock:
            self._store[username] = {"otp": otp, "expires": expires_at, "attempts": 0}
        return otp

    def validate_otp(self, username: str, otp: str) -> bool:
        """Validate OTP for *username*. Removes it on success or after *max_attempts* failures."""
        with self._lock:
            entry = self._store.get(username)
            if not entry:
                return False
            if time.time() > float(entry["expires"]):
                del self._store[username]
                return False
            if not hmac.compare_digest(str(entry["otp"]), str(otp)):
                attempts = int(entry.get("attempts", 0)) + 1
                if attempts >= self.max_attempts:
                    del self._store[username]
                else:
                    entry["attempts"] = attempts
                return False
            del self._store[username]
            return True

    def revoke(self, username: str) -> bool:
        """Manually revoke an OTP for *username*. Returns ``True`` if it existed."""
        with self._lock:
            return self._store.pop(username, None) is not None

    def cleanup_expired(self) -> int:
        """Remove expired OTPs from storage. Returns the number removed."""
        now = time.time()
        with self._lock:
            expired = [u for u, v in self._store.items() if float(v["expires"]) < now]
            for u in expired:
                del self._store[u]
            return len(expired)