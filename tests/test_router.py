import pytest

from src.router import classify_message


class TestClassifyMessage:
    def test_predefined_command(self):
        assert classify_message("/lock", known_commands={"lock", "screenshot"}) == ("predefined", "lock", "")

    def test_predefined_command_with_arg(self):
        assert classify_message("/open https://x.com", known_commands={"open"}) == ("predefined", "open", "https://x.com")

    def test_claude_command(self):
        assert classify_message("/claude build a REST API", known_commands=set()) == ("claude", "claude", "build a REST API")

    def test_claude_subcommand(self):
        assert classify_message("/claude_stop", known_commands=set()) == ("claude", "claude_stop", "")

    def test_freeform_text(self):
        assert classify_message("check disk usage", known_commands={"lock"}) == ("freeform", "", "check disk usage")

    def test_help_command(self):
        assert classify_message("/help", known_commands={"lock"}) == ("builtin", "help", "")

    def test_sessions_command(self):
        assert classify_message("/sessions", known_commands=set()) == ("builtin", "sessions", "")
