from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(Exception):
    pass


VALID_COMMAND_TYPES = {"shell", "osascript"}


@dataclass
class TelegramConfig:
    bot_token: str
    allowed_user_ids: list[int]
    unlock_pin: str


@dataclass
class ClaudeConfig:
    default_working_dir: str
    timeout_seconds: int = 300


@dataclass
class SafetyConfig:
    blocked_commands: list[str] = field(default_factory=list)
    confirm_patterns: list[str] = field(default_factory=list)
    dry_run: bool = False


@dataclass
class MessagingConfig:
    max_chunk_size: int = 4096
    stream_interval_seconds: int = 5


@dataclass
class CommandDef:
    description: str
    type: str
    command: list[str]
    arg_required: bool = False
    arg_name: str = ""
    confirm: bool = False
    send_file: str = ""


@dataclass
class AppConfig:
    telegram: TelegramConfig
    claude: ClaudeConfig
    safety: SafetyConfig
    messaging: MessagingConfig
    commands: dict[str, CommandDef] = field(default_factory=dict)


def load_config(settings_path: str, commands_path: str) -> AppConfig:
    """Load and validate settings.yaml and commands.yaml."""
    try:
        with open(settings_path) as f:
            settings = yaml.safe_load(f)
    except FileNotFoundError:
        raise ConfigError(f"Settings file not found: {settings_path}")
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in settings: {e}")

    try:
        with open(commands_path) as f:
            commands_raw = yaml.safe_load(f)
    except FileNotFoundError:
        raise ConfigError(f"Commands file not found: {commands_path}")
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in commands: {e}")

    # Validate required fields
    tg = settings.get("telegram", {})
    if not tg.get("bot_token"):
        raise ConfigError("telegram.bot_token is required")
    if not tg.get("allowed_user_ids"):
        raise ConfigError("telegram.allowed_user_ids is required")
    if not isinstance(tg.get("allowed_user_ids"), list):
        raise ConfigError("telegram.allowed_user_ids must be a list")
    if not tg.get("unlock_pin"):
        raise ConfigError("telegram.unlock_pin is required")

    claude = settings.get("claude", {})
    safety = settings.get("safety", {})
    messaging = settings.get("messaging", {})

    # Parse commands
    cmds = {}
    for name, defn in (commands_raw.get("commands") or {}).items():
        cmd_type = defn.get("type", "shell")
        if cmd_type not in VALID_COMMAND_TYPES:
            raise ConfigError(f"Command '{name}' has unknown type: {cmd_type!r}")
        cmds[name] = CommandDef(
            description=defn.get("description", ""),
            type=cmd_type,
            command=defn.get("command", []),
            arg_required=defn.get("arg_required", False),
            arg_name=defn.get("arg_name", ""),
            confirm=defn.get("confirm", False),
            send_file=defn.get("send_file", ""),
        )

    return AppConfig(
        telegram=TelegramConfig(
            bot_token=tg["bot_token"],
            allowed_user_ids=tg["allowed_user_ids"],
            unlock_pin=tg["unlock_pin"],
        ),
        claude=ClaudeConfig(
            default_working_dir=claude.get("default_working_dir", "~/Projects"),
            timeout_seconds=claude.get("timeout_seconds", 300),
        ),
        safety=SafetyConfig(
            blocked_commands=safety.get("blocked_commands", []),
            confirm_patterns=safety.get("confirm_patterns", []),
            dry_run=safety.get("dry_run", False),
        ),
        messaging=MessagingConfig(
            max_chunk_size=messaging.get("max_chunk_size", 4096),
            stream_interval_seconds=messaging.get("stream_interval_seconds", 5),
        ),
        commands=cmds,
    )
