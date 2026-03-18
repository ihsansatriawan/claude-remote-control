import pytest
import time

from src.auth import AuthGuard


class TestAuthGuard:
    def test_allows_authorized_user(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234")
        assert guard.check_user(111) is True

    def test_rejects_unauthorized_user(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234")
        assert guard.check_user(999) is False

    def test_rate_limits_after_5_failures(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234")
        for _ in range(5):
            guard.check_user(999)
        # 6th attempt should be rate-limited
        assert guard.is_rate_limited() is True

    def test_validate_pin_correct(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234")
        assert guard.validate_pin("1234") is True

    def test_validate_pin_incorrect(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234")
        assert guard.validate_pin("0000") is False

    def test_requires_reauth_after_idle(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234", idle_timeout_seconds=0)
        guard.record_activity()
        # With 0 timeout, should immediately require reauth
        assert guard.needs_reauth_for_destructive() is True

    def test_no_reauth_within_idle_window(self):
        guard = AuthGuard(allowed_user_ids=[111], unlock_pin="1234", idle_timeout_seconds=1800)
        guard.record_activity()
        assert guard.needs_reauth_for_destructive() is False
