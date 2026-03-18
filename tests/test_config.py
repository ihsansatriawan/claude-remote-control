import pytest
import tempfile
import os
from pathlib import Path

from src.config import load_config, ConfigError


def _write_yaml(tmp_path: Path, filename: str, content: str) -> Path:
    p = tmp_path / filename
    p.write_text(content)
    return p


class TestLoadConfig:
    def test_loads_valid_settings(self, tmp_path):
        settings = _write_yaml(tmp_path, "settings.yaml", """
telegram:
  bot_token: "TEST_TOKEN"
  allowed_user_ids: [111]
  unlock_pin: "9999"
claude:
  default_working_dir: "~/Projects"
  timeout_seconds: 300
safety:
  blocked_commands: ["rm -rf /"]
  confirm_patterns: ["rm -rf"]
  dry_run: false
messaging:
  max_chunk_size: 4096
  stream_interval_seconds: 5
""")
        commands = _write_yaml(tmp_path, "commands.yaml", """
commands:
  lock:
    description: "Lock screen"
    type: "shell"
    command: ["osascript", "-e", "lock"]
""")
        cfg = load_config(str(settings), str(commands))
        assert cfg.telegram.bot_token == "TEST_TOKEN"
        assert cfg.telegram.allowed_user_ids == [111]
        assert cfg.telegram.unlock_pin == "9999"
        assert cfg.claude.timeout_seconds == 300
        assert "rm -rf /" in cfg.safety.blocked_commands
        assert cfg.commands["lock"].description == "Lock screen"

    def test_rejects_missing_bot_token(self, tmp_path):
        settings = _write_yaml(tmp_path, "settings.yaml", """
telegram:
  allowed_user_ids: [111]
  unlock_pin: "9999"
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
        commands = _write_yaml(tmp_path, "commands.yaml", "commands: {}")
        with pytest.raises(ConfigError, match="bot_token"):
            load_config(str(settings), str(commands))

    def test_rejects_missing_file(self):
        with pytest.raises(ConfigError):
            load_config("/nonexistent/settings.yaml", "/nonexistent/commands.yaml")
