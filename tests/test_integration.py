"""
Smoke test: verify all modules import correctly and wire together.
Does not require a real Telegram bot token or Claude Code CLI.
"""
import pytest
from pathlib import Path
from unittest.mock import patch, AsyncMock

from src.config import load_config
from src.auth import AuthGuard
from src.handlers.mac_commands import MacCommandHandler
from src.handlers.claude_executor import ClaudeExecutor
from src.handlers.freeform import FreeformHandler
from src.router import classify_message
from src.utils.messaging import split_message, format_output, OutputType
from src.utils.safety import SafetyChecker


class TestModuleWiring:
    def test_config_loads_example(self, tmp_path):
        """Verify config loading works with valid YAML."""
        settings = tmp_path / "settings.yaml"
        settings.write_text("""
telegram:
  bot_token: "TEST"
  allowed_user_ids: [1]
  unlock_pin: "0000"
claude:
  default_working_dir: "~/Projects"
  timeout_seconds: 300
safety:
  blocked_commands: []
  confirm_patterns: []
  dry_run: false
messaging:
  max_chunk_size: 4096
  stream_interval_seconds: 5
""")
        commands = tmp_path / "commands.yaml"
        commands.write_text("""
commands:
  uptime:
    description: "Uptime"
    type: "shell"
    command: ["uptime"]
""")
        cfg = load_config(str(settings), str(commands))
        assert cfg.telegram.bot_token == "TEST"
        assert "uptime" in cfg.commands

    def test_full_routing_pipeline(self):
        """Verify routing classifies all message types correctly."""
        known = {"lock", "screenshot", "open"}

        assert classify_message("/lock", known)[0] == "predefined"
        assert classify_message("/claude hello", known)[0] == "claude"
        assert classify_message("/help", known)[0] == "builtin"
        assert classify_message("check disk", known)[0] == "freeform"

    def test_message_split_roundtrip(self):
        """Verify split messages reconstruct the original."""
        original = "x" * 10000
        chunks = split_message(original, max_size=4096)
        reconstructed = "".join(chunks)
        assert reconstructed == original

    def test_safety_and_auth_together(self):
        """Verify auth + safety work together."""
        guard = AuthGuard(allowed_user_ids=[1], unlock_pin="1234")
        checker = SafetyChecker(blocked_commands=["rm -rf /"], confirm_patterns=["rm -rf"])

        assert guard.check_user(1) is True
        assert guard.check_user(999) is False
        assert checker.is_blocked("rm -rf /") is True
        assert checker.is_blocked("ls") is False

    def test_executor_initial_state(self):
        """Verify executor starts in clean state."""
        executor = ClaudeExecutor(default_working_dir="~/Projects", timeout_seconds=300)
        assert executor.is_running is False
        assert executor.working_dir == "~/Projects"

    def test_freeform_handler_initial_state(self):
        """Verify freeform handler starts with confirmation required."""
        handler = FreeformHandler(
            blocked_commands=["rm -rf /"],
            confirm_patterns=["rm -rf"],
            default_confirm=True,
        )
        assert handler.requires_confirmation is True
