import pytest

from src.utils.safety import SafetyChecker


class TestSafetyChecker:
    def setup_method(self):
        self.checker = SafetyChecker(
            blocked_commands=["rm -rf /", "mkfs", "diskutil erase"],
            confirm_patterns=["rm -rf", "shutdown", "reboot", "kill -9"],
        )

    def test_blocks_blocked_command(self):
        assert self.checker.is_blocked("rm -rf /") is True

    def test_blocks_command_containing_blocked(self):
        assert self.checker.is_blocked("sudo rm -rf /") is True

    def test_allows_safe_command(self):
        assert self.checker.is_blocked("ls -la") is False

    def test_requires_confirm_for_pattern(self):
        assert self.checker.needs_confirmation("rm -rf ~/old") is True

    def test_no_confirm_for_safe_command(self):
        assert self.checker.needs_confirmation("ps aux") is False

    def test_sanitize_url_valid(self):
        assert SafetyChecker.sanitize_url("https://example.com") == "https://example.com"

    def test_sanitize_url_rejects_shell_injection(self):
        assert SafetyChecker.sanitize_url("https://x.com; rm -rf /") is None

    def test_sanitize_url_rejects_no_scheme(self):
        assert SafetyChecker.sanitize_url("not-a-url") is None

    def test_sanitize_arg_strips_shell_chars(self):
        assert SafetyChecker.sanitize_arg("hello; rm -rf /") is None

    def test_sanitize_arg_allows_clean_input(self):
        assert SafetyChecker.sanitize_arg("Google Chrome") == "Google Chrome"
