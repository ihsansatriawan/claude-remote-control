from __future__ import annotations

import hmac
import time


class AuthGuard:
    def __init__(
        self,
        allowed_user_ids: list[int],
        unlock_pin: str,
        idle_timeout_seconds: int = 1800,
        max_failures: int = 5,
        lockout_seconds: int = 600,
    ):
        self._allowed_ids = set(allowed_user_ids)
        self._unlock_pin = unlock_pin
        self._idle_timeout = idle_timeout_seconds
        self._max_failures = max_failures
        self._lockout_seconds = lockout_seconds

        self._failure_count = 0
        self._first_failure_time: float = 0
        self._lockout_until: float = 0
        self._last_activity: float = 0

    def check_user(self, user_id: int) -> bool:
        if user_id in self._allowed_ids:
            return True
        self._record_failure()
        return False

    def _record_failure(self) -> None:
        now = time.monotonic()
        if now - self._first_failure_time > 60:
            self._failure_count = 0
            self._first_failure_time = now
        self._failure_count += 1
        if self._failure_count >= self._max_failures:
            self._lockout_until = now + self._lockout_seconds

    def is_rate_limited(self) -> bool:
        return time.monotonic() < self._lockout_until

    def validate_pin(self, pin: str) -> bool:
        return hmac.compare_digest(pin, self._unlock_pin)

    def record_activity(self) -> None:
        self._last_activity = time.monotonic()

    def needs_reauth_for_destructive(self) -> bool:
        if self._last_activity == 0:
            return True
        return (time.monotonic() - self._last_activity) > self._idle_timeout
