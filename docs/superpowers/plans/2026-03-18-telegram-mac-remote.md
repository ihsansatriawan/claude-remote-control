# Telegram Mac Remote — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python Telegram bot that remotely controls a Mac Mini — executing predefined Mac commands, interacting with Claude Code CLI, and interpreting free-form natural language instructions.

**Architecture:** Monolith Python bot using `python-telegram-bot` (async). Three command modes: predefined Mac commands (YAML-driven), Claude Code CLI wrapper (subprocess), and free-form NL executor. SQLite session registry for two-way session management. Deployed as macOS LaunchAgent.

**Tech Stack:** Python 3.11+, python-telegram-bot, aiosqlite, PyYAML, asyncio.subprocess

**Spec:** `docs/superpowers/specs/2026-03-18-telegram-mac-remote-design.md`

---

## File Structure

```
telegram-mac-remote/
├── config/
│   ├── settings.yaml          # Secrets + runtime config (gitignored)
│   └── commands.yaml          # Predefined Mac commands registry
├── config.example.yaml        # Template without secrets
├── src/
│   ├── __init__.py
│   ├── main.py                # Entry point — build Application, register handlers, run
│   ├── config.py              # Load & validate YAML config
│   ├── auth.py                # Auth guard — user ID check, rate limiting, PIN validation
│   ├── router.py              # Command router — register all handlers with Application
│   ├── handlers/
│   │   ├── __init__.py
│   │   ├── mac_commands.py    # Execute predefined Mac commands from commands.yaml
│   │   ├── claude_executor.py # Claude Code CLI subprocess wrapper + streaming
│   │   └── freeform.py        # Free-form NL → Claude Code with confirmation flow
│   ├── session/
│   │   ├── __init__.py
│   │   ├── registry.py        # SQLite session CRUD (aiosqlite)
│   │   └── scanner.py         # Background task scanning ~/.claude/projects/
│   └── utils/
│       ├── __init__.py
│       ├── messaging.py       # Message splitting, formatting, streaming helper
│       └── safety.py          # Blocklist check, confirm pattern matching, input sanitization
├── tests/
│   ├── __init__.py
│   ├── test_config.py
│   ├── test_auth.py
│   ├── test_safety.py
│   ├── test_messaging.py
│   ├── test_mac_commands.py
│   ├── test_claude_executor.py
│   ├── test_freeform.py
│   ├── test_session_registry.py
│   ├── test_scanner.py
│   └── test_router.py
├── requirements.txt
├── setup_launchagent.sh       # Install LaunchAgent plist
├── .gitignore
└── README.md
```

---

### Task 1: Project Scaffolding & Configuration

**Files:**
- Create: `telegram-mac-remote/requirements.txt`
- Create: `telegram-mac-remote/.gitignore`
- Create: `telegram-mac-remote/config.example.yaml`
- Create: `telegram-mac-remote/config/commands.yaml`
- Create: `telegram-mac-remote/src/__init__.py`
- Create: `telegram-mac-remote/src/config.py`
- Create: `telegram-mac-remote/tests/__init__.py`
- Create: `telegram-mac-remote/tests/test_config.py`

- [ ] **Step 1: Create project directory and requirements.txt**

```
telegram-mac-remote/requirements.txt
```

```text
python-telegram-bot==21.10
aiosqlite==0.20.0
PyYAML==6.0.2
pytest==8.3.4
pytest-asyncio==0.25.3
```

- [ ] **Step 2: Create .gitignore**

```
telegram-mac-remote/.gitignore
```

```text
__pycache__/
*.pyc
.venv/
config/settings.yaml
*.db
.DS_Store
```

- [ ] **Step 3: Create config.example.yaml**

```
telegram-mac-remote/config.example.yaml
```

```yaml
telegram:
  bot_token: "YOUR_BOT_TOKEN"
  allowed_user_ids: [123456789]
  unlock_pin: "1234"

claude:
  default_working_dir: "~/Projects"
  timeout_seconds: 300

safety:
  blocked_commands: ["rm -rf /", "mkfs", "diskutil erase"]
  confirm_patterns: ["rm -rf", "shutdown", "reboot", "kill -9"]
  dry_run: false

messaging:
  max_chunk_size: 4096
  stream_interval_seconds: 5
```

- [ ] **Step 4: Create config/commands.yaml**

```
telegram-mac-remote/config/commands.yaml
```

```yaml
commands:
  lock:
    description: "Lock screen"
    type: "shell"
    command: ["osascript", "-e", "tell application \"System Events\" to keystroke \"q\" using {command down, control down}"]
  screenshot:
    description: "Take screenshot"
    type: "shell"
    command: ["screencapture", "/tmp/screenshot.png"]
    send_file: "/tmp/screenshot.png"
  open:
    description: "Open URL in browser"
    type: "shell"
    command: ["open", "{arg}"]
    arg_required: true
    arg_name: "url"
  app:
    description: "Open/focus application"
    type: "shell"
    command: ["open", "-a", "{arg}"]
    arg_required: true
    arg_name: "name"
  kill:
    description: "Force quit application"
    type: "shell"
    command: ["pkill", "-f", "{arg}"]
    arg_required: true
    arg_name: "name"
    confirm: true
  volume:
    description: "Set volume (0-100)"
    type: "shell"
    command: ["osascript", "-e", "set volume output volume {arg}"]
    arg_required: true
    arg_name: "level"
  battery:
    description: "Battery & power status"
    type: "shell"
    command: ["pmset", "-g", "batt"]
  ip:
    description: "Show IP address"
    type: "shell"
    command: ["ipconfig", "getifaddr", "en0"]
  uptime:
    description: "System uptime"
    type: "shell"
    command: ["uptime"]
  disk:
    description: "Disk usage"
    type: "shell"
    command: ["df", "-h", "/"]
  sleep:
    description: "Sleep Mac"
    type: "shell"
    command: ["pmset", "sleepnow"]
    confirm: true
  say:
    description: "Text-to-speech"
    type: "shell"
    command: ["say", "{arg}"]
    arg_required: true
    arg_name: "text"
  notify:
    description: "Show macOS notification"
    type: "osascript"
    command: ["osascript", "-e", "display notification \"{arg}\" with title \"Telegram Remote\""]
    arg_required: true
    arg_name: "text"
  brightness:
    description: "Set brightness (0-100)"
    type: "shell"
    command: ["brightness", "{arg}"]
    arg_required: true
    arg_name: "level"
  wake:
    description: "Wake Mac (requires pmset schedule)"
    type: "shell"
    command: ["caffeinate", "-u", "-t", "1"]
```

> **Note:** `/unlock` is handled as a special builtin command (not in commands.yaml) because it requires PIN validation via AuthGuard. `/wake` only works if the Mac is not fully asleep — for deep sleep, a pre-configured `pmset repeat wake` schedule is required (see spec Limitations).

- [ ] **Step 5: Write the failing test for config loading**

```
telegram-mac-remote/tests/test_config.py
```

```python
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
```

- [ ] **Step 6: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.config'`

- [ ] **Step 7: Implement config.py**

```
telegram-mac-remote/src/__init__.py
```
```python
```

```
telegram-mac-remote/tests/__init__.py
```
```python
```

```
telegram-mac-remote/src/config.py
```

```python
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(Exception):
    pass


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
    if not tg.get("unlock_pin"):
        raise ConfigError("telegram.unlock_pin is required")

    claude = settings.get("claude", {})
    safety = settings.get("safety", {})
    messaging = settings.get("messaging", {})

    # Parse commands
    cmds = {}
    for name, defn in (commands_raw.get("commands") or {}).items():
        cmds[name] = CommandDef(
            description=defn.get("description", ""),
            type=defn.get("type", "shell"),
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
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd telegram-mac-remote && python -m pytest tests/test_config.py -v`
Expected: 3 tests PASS

- [ ] **Step 9: Commit**

```bash
git add telegram-mac-remote/
git commit -m "feat: project scaffolding with config loading and validation"
```

---

### Task 2: Auth Guard & Safety Utils

**Files:**
- Create: `telegram-mac-remote/src/auth.py`
- Create: `telegram-mac-remote/src/utils/__init__.py`
- Create: `telegram-mac-remote/src/utils/safety.py`
- Create: `telegram-mac-remote/tests/test_auth.py`
- Create: `telegram-mac-remote/tests/test_safety.py`

- [ ] **Step 1: Write the failing test for auth**

```
telegram-mac-remote/tests/test_auth.py
```

```python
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
        # 6th attempt should be rate-limited (returns False even for valid user)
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_auth.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.auth'`

- [ ] **Step 3: Implement auth.py**

```
telegram-mac-remote/src/auth.py
```

```python
from __future__ import annotations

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
            self._failure_count = 0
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
        return pin == self._unlock_pin

    def record_activity(self) -> None:
        self._last_activity = time.monotonic()

    def needs_reauth_for_destructive(self) -> bool:
        if self._last_activity == 0:
            return True
        return (time.monotonic() - self._last_activity) > self._idle_timeout
```

- [ ] **Step 4: Run auth tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_auth.py -v`
Expected: 7 tests PASS

- [ ] **Step 5: Write the failing test for safety utils**

```
telegram-mac-remote/tests/test_safety.py
```

```python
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
```

- [ ] **Step 6: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_safety.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 7: Implement safety.py**

```
telegram-mac-remote/src/utils/__init__.py
```
```python
```

```
telegram-mac-remote/src/utils/safety.py
```

```python
from __future__ import annotations

import re
from urllib.parse import urlparse


# Characters that could be used for shell injection
_DANGEROUS_CHARS = re.compile(r'[;&|`$(){}\\<>!\n]')


class SafetyChecker:
    def __init__(
        self,
        blocked_commands: list[str],
        confirm_patterns: list[str],
    ):
        self._blocked = blocked_commands
        self._confirm_patterns = confirm_patterns

    def is_blocked(self, command: str) -> bool:
        cmd_lower = command.lower()
        return any(b.lower() in cmd_lower for b in self._blocked)

    def needs_confirmation(self, command: str) -> bool:
        cmd_lower = command.lower()
        return any(p.lower() in cmd_lower for p in self._confirm_patterns)

    @staticmethod
    def sanitize_url(url: str) -> str | None:
        if _DANGEROUS_CHARS.search(url):
            return None
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return None
        return url

    @staticmethod
    def sanitize_arg(arg: str) -> str | None:
        if _DANGEROUS_CHARS.search(arg):
            return None
        return arg
```

- [ ] **Step 8: Run safety tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_safety.py -v`
Expected: 10 tests PASS

- [ ] **Step 9: Commit**

```bash
git add telegram-mac-remote/src/auth.py telegram-mac-remote/src/utils/ telegram-mac-remote/tests/test_auth.py telegram-mac-remote/tests/test_safety.py
git commit -m "feat: auth guard with rate limiting and safety checker with input sanitization"
```

---

### Task 3: Message Splitting & Formatting Utils

**Files:**
- Create: `telegram-mac-remote/src/utils/messaging.py`
- Create: `telegram-mac-remote/tests/test_messaging.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_messaging.py
```

```python
import pytest

from src.utils.messaging import split_message, format_output, OutputType


class TestSplitMessage:
    def test_short_message_no_split(self):
        chunks = split_message("hello world", max_size=4096)
        assert chunks == ["hello world"]

    def test_splits_at_newline(self):
        msg = "line1\n" * 1000  # ~6000 chars
        chunks = split_message(msg, max_size=100)
        for chunk in chunks:
            assert len(chunk) <= 100
        assert "".join(c.rstrip() for c in chunks).replace("\n", "") == "line1" * 1000

    def test_splits_at_space_when_no_newline(self):
        msg = "word " * 1000  # ~5000 chars
        chunks = split_message(msg, max_size=100)
        for chunk in chunks:
            assert len(chunk) <= 100

    def test_hard_cut_when_no_boundary(self):
        msg = "a" * 200
        chunks = split_message(msg, max_size=100)
        assert len(chunks) == 2
        assert chunks[0] == "a" * 100
        assert chunks[1] == "a" * 100

    def test_labels_chunks(self):
        msg = "line\n" * 2000
        chunks = split_message(msg, max_size=100, label=True)
        assert chunks[0].startswith("[1/")
        assert chunks[-1].startswith(f"[{len(chunks)}/")


class TestFormatOutput:
    def test_format_success(self):
        result = format_output("done", OutputType.SUCCESS)
        assert result.startswith("\u2705")

    def test_format_error(self):
        result = format_output("fail", OutputType.ERROR)
        assert result.startswith("\u274c")

    def test_format_code_wraps_in_block(self):
        result = format_output("print(1)", OutputType.CODE)
        assert "```" in result
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_messaging.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement messaging.py**

```
telegram-mac-remote/src/utils/messaging.py
```

```python
from __future__ import annotations

from enum import Enum


class OutputType(Enum):
    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    PROGRESS = "progress"
    CODE = "code"
    PLAIN = "plain"


_PREFIXES = {
    OutputType.SUCCESS: "\u2705 ",
    OutputType.ERROR: "\u274c ",
    OutputType.WARNING: "\u26a0\ufe0f ",
    OutputType.PROGRESS: "\u23f3 ",
    OutputType.CODE: "",
    OutputType.PLAIN: "",
}


def format_output(text: str, output_type: OutputType = OutputType.PLAIN) -> str:
    prefix = _PREFIXES[output_type]
    if output_type == OutputType.CODE:
        return f"```\n{text}\n```"
    return f"{prefix}{text}"


def split_message(
    text: str, max_size: int = 4096, label: bool = False
) -> list[str]:
    if len(text) <= max_size:
        return [text]

    chunks: list[str] = []
    remaining = text

    while remaining:
        if len(remaining) <= max_size:
            chunks.append(remaining)
            break

        # Reserve space for label if needed
        effective_max = max_size

        # Try to split at newline
        cut = remaining[:effective_max].rfind("\n")
        if cut > 0:
            chunks.append(remaining[: cut + 1])
            remaining = remaining[cut + 1 :]
            continue

        # Try to split at space
        cut = remaining[:effective_max].rfind(" ")
        if cut > 0:
            chunks.append(remaining[: cut + 1])
            remaining = remaining[cut + 1 :]
            continue

        # Hard cut
        chunks.append(remaining[:effective_max])
        remaining = remaining[effective_max:]

    if label and len(chunks) > 1:
        total = len(chunks)
        chunks = [f"[{i + 1}/{total}] {chunk}" for i, chunk in enumerate(chunks)]

    return chunks
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_messaging.py -v`
Expected: 7 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/utils/messaging.py telegram-mac-remote/tests/test_messaging.py
git commit -m "feat: message splitting with natural boundary detection and output formatting"
```

---

### Task 4: Predefined Mac Commands Handler

**Files:**
- Create: `telegram-mac-remote/src/handlers/__init__.py`
- Create: `telegram-mac-remote/src/handlers/mac_commands.py`
- Create: `telegram-mac-remote/tests/test_mac_commands.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_mac_commands.py
```

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from src.handlers.mac_commands import MacCommandHandler
from src.config import CommandDef, SafetyConfig


class TestMacCommandHandler:
    def setup_method(self):
        self.commands = {
            "uptime": CommandDef(
                description="System uptime",
                type="shell",
                command=["uptime"],
            ),
            "open": CommandDef(
                description="Open URL",
                type="shell",
                command=["open", "{arg}"],
                arg_required=True,
                arg_name="url",
            ),
            "kill": CommandDef(
                description="Kill app",
                type="shell",
                command=["pkill", "-f", "{arg}"],
                arg_required=True,
                arg_name="name",
                confirm=True,
            ),
            "screenshot": CommandDef(
                description="Screenshot",
                type="shell",
                command=["screencapture", "/tmp/screenshot.png"],
                send_file="/tmp/screenshot.png",
            ),
        }
        self.safety = SafetyConfig(
            blocked_commands=["rm -rf /"],
            confirm_patterns=["rm -rf"],
        )
        self.handler = MacCommandHandler(self.commands, self.safety)

    def test_build_args_no_arg(self):
        args = self.handler._build_command_args("uptime", "")
        assert args == ["uptime"]

    def test_build_args_with_arg(self):
        args = self.handler._build_command_args("open", "https://example.com")
        assert args == ["open", "https://example.com"]

    def test_build_args_missing_required_arg(self):
        with pytest.raises(ValueError, match="requires"):
            self.handler._build_command_args("open", "")

    def test_needs_confirmation(self):
        assert self.handler.needs_confirmation("kill") is True
        assert self.handler.needs_confirmation("uptime") is False

    def test_has_file_response(self):
        assert self.handler.has_file_response("screenshot") is True
        assert self.handler.has_file_response("uptime") is False

    @pytest.mark.asyncio
    async def test_execute_command(self):
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as mock_proc:
            mock_proc.return_value.communicate = AsyncMock(return_value=(b"up 5 days", b""))
            mock_proc.return_value.returncode = 0
            result = await self.handler.execute("uptime", "")
            assert "5 days" in result.output

    @pytest.mark.asyncio
    async def test_execute_rejects_dangerous_arg(self):
        result = await self.handler.execute("open", "https://x.com; rm -rf /")
        assert result.success is False
        assert "invalid" in result.output.lower() or "sanitiz" in result.output.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_mac_commands.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement mac_commands.py**

```
telegram-mac-remote/src/handlers/__init__.py
```
```python
```

```
telegram-mac-remote/src/handlers/mac_commands.py
```

```python
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from src.config import CommandDef, SafetyConfig
from src.utils.safety import SafetyChecker


@dataclass
class CommandResult:
    success: bool
    output: str
    send_file: str = ""


class MacCommandHandler:
    def __init__(self, commands: dict[str, CommandDef], safety: SafetyConfig):
        self._commands = commands
        self._checker = SafetyChecker(
            blocked_commands=safety.blocked_commands,
            confirm_patterns=safety.confirm_patterns,
        )

    def get_command(self, name: str) -> CommandDef | None:
        return self._commands.get(name)

    def list_commands(self) -> dict[str, CommandDef]:
        return self._commands

    def needs_confirmation(self, name: str) -> bool:
        cmd = self._commands.get(name)
        return cmd.confirm if cmd else False

    def has_file_response(self, name: str) -> bool:
        cmd = self._commands.get(name)
        return bool(cmd and cmd.send_file)

    def get_file_path(self, name: str) -> str:
        cmd = self._commands.get(name)
        return cmd.send_file if cmd else ""

    def _build_command_args(self, name: str, arg: str) -> list[str]:
        cmd = self._commands[name]
        if cmd.arg_required and not arg.strip():
            raise ValueError(f"/{name} requires <{cmd.arg_name}>")

        result = []
        for part in cmd.command:
            if "{arg}" in part:
                result.append(part.replace("{arg}", arg))
            else:
                result.append(part)
        return result

    async def execute(self, name: str, arg: str) -> CommandResult:
        cmd = self._commands.get(name)
        if not cmd:
            return CommandResult(success=False, output=f"Unknown command: /{name}")

        # Sanitize argument
        if arg:
            if cmd.arg_name == "url":
                sanitized = SafetyChecker.sanitize_url(arg)
            else:
                sanitized = SafetyChecker.sanitize_arg(arg)
            if sanitized is None:
                return CommandResult(
                    success=False,
                    output=f"Invalid or unsafe {cmd.arg_name}: {arg}",
                )
            arg = sanitized

        try:
            args = self._build_command_args(name, arg)
        except ValueError as e:
            return CommandResult(success=False, output=str(e))

        # Check blocklist
        cmd_str = " ".join(args)
        if self._checker.is_blocked(cmd_str):
            return CommandResult(success=False, output="Command is blocked for safety.")

        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
        except asyncio.TimeoutError:
            return CommandResult(success=False, output="Command timed out after 30s")
        except FileNotFoundError:
            return CommandResult(success=False, output=f"Command not found: {args[0]}")

        output = stdout.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            err = stderr.decode("utf-8", errors="replace").strip()
            return CommandResult(success=False, output=err or output or "Command failed")

        return CommandResult(
            success=True,
            output=output or "Done.",
            send_file=cmd.send_file,
        )
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_mac_commands.py -v`
Expected: 7 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/handlers/ telegram-mac-remote/tests/test_mac_commands.py
git commit -m "feat: predefined Mac commands handler with arg sanitization and subprocess execution"
```

---

### Task 5: Claude Code CLI Executor with Streaming

**Files:**
- Create: `telegram-mac-remote/src/handlers/claude_executor.py`
- Create: `telegram-mac-remote/tests/test_claude_executor.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_claude_executor.py
```

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from src.handlers.claude_executor import ClaudeExecutor


class TestClaudeExecutor:
    def setup_method(self):
        self.executor = ClaudeExecutor(
            default_working_dir="~/Projects",
            timeout_seconds=10,
        )

    def test_initial_state(self):
        assert self.executor.is_running is False
        assert self.executor.working_dir == "~/Projects"

    def test_set_working_dir(self):
        self.executor.set_working_dir("/tmp/test")
        assert self.executor.working_dir == "/tmp/test"

    def test_set_timeout(self):
        self.executor.set_timeout(600)
        assert self.executor.timeout_seconds == 600

    @pytest.mark.asyncio
    async def test_execute_returns_output(self):
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as mock_proc:
            process = AsyncMock()
            process.stdout = AsyncMock()
            process.stdout.__aiter__ = MagicMock(
                return_value=iter([b"Hello from Claude\n"])
            )
            process.wait = AsyncMock(return_value=0)
            process.returncode = 0
            mock_proc.return_value = process

            output_chunks = []
            async for chunk in self.executor.execute("say hello"):
                output_chunks.append(chunk)

            assert any("Hello from Claude" in c for c in output_chunks)

    @pytest.mark.asyncio
    async def test_reject_when_already_running(self):
        self.executor._running = True
        with pytest.raises(RuntimeError, match="already running"):
            async for _ in self.executor.execute("test"):
                pass

    @pytest.mark.asyncio
    async def test_stop_kills_process(self):
        mock_proc = AsyncMock()
        mock_proc.terminate = MagicMock()
        mock_proc.wait = AsyncMock()
        self.executor._process = mock_proc
        self.executor._running = True

        await self.executor.stop()
        mock_proc.terminate.assert_called_once()
        assert self.executor._running is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_claude_executor.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement claude_executor.py**

```
telegram-mac-remote/src/handlers/claude_executor.py
```

```python
from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path


class ClaudeExecutor:
    def __init__(self, default_working_dir: str, timeout_seconds: int = 300):
        self._working_dir = default_working_dir
        self._timeout = timeout_seconds
        self._process: asyncio.subprocess.Process | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def working_dir(self) -> str:
        return self._working_dir

    @property
    def timeout_seconds(self) -> int:
        return self._timeout

    def set_working_dir(self, path: str) -> None:
        self._working_dir = path

    def set_timeout(self, seconds: int) -> None:
        self._timeout = seconds

    async def execute(self, prompt: str) -> AsyncGenerator[str, None]:
        if self._running:
            raise RuntimeError("A Claude Code command is already running. Use /claude_stop first.")

        self._running = True
        cwd = str(Path(self._working_dir).expanduser())

        try:
            self._process = await asyncio.create_subprocess_exec(
                "claude", "-p", prompt,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=cwd,
            )

            async def read_with_timeout():
                async for line in self._process.stdout:
                    yield line.decode("utf-8", errors="replace")

            try:
                async for line in read_with_timeout():
                    yield line
                    if not self._running:
                        break

                await asyncio.wait_for(self._process.wait(), timeout=self._timeout)
            except asyncio.TimeoutError:
                self._process.terminate()
                yield f"\n\u274c Command timed out after {self._timeout}s"
        finally:
            self._running = False
            self._process = None

    async def execute_resume(self, session_id: str) -> AsyncGenerator[str, None]:
        if self._running:
            raise RuntimeError("A Claude Code command is already running.")

        self._running = True
        cwd = str(Path(self._working_dir).expanduser())

        try:
            self._process = await asyncio.create_subprocess_exec(
                "claude", "--resume", session_id,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=cwd,
            )

            async for line in self._process.stdout:
                yield line.decode("utf-8", errors="replace")
                if not self._running:
                    break

            await self._process.wait()
        finally:
            self._running = False
            self._process = None

    async def stop(self) -> None:
        if self._process:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except asyncio.TimeoutError:
                self._process.kill()
        self._running = False
        self._process = None
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_claude_executor.py -v`
Expected: 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/handlers/claude_executor.py telegram-mac-remote/tests/test_claude_executor.py
git commit -m "feat: Claude Code CLI executor with async streaming and timeout handling"
```

---

### Task 6: Session Registry (SQLite)

**Files:**
- Create: `telegram-mac-remote/src/session/__init__.py`
- Create: `telegram-mac-remote/src/session/registry.py`
- Create: `telegram-mac-remote/tests/test_session_registry.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_session_registry.py
```

```python
import pytest
import pytest_asyncio
from pathlib import Path

from src.session.registry import SessionRegistry, Session


@pytest_asyncio.fixture
async def registry(tmp_path):
    db_path = str(tmp_path / "sessions.db")
    reg = SessionRegistry(db_path)
    await reg.initialize()
    yield reg
    await reg.close()


@pytest.mark.asyncio
class TestSessionRegistry:
    async def test_add_and_get_session(self, registry):
        await registry.add_session(
            session_id="abc123",
            origin="telegram",
            working_dir="/tmp/project",
            last_prompt="hello",
        )
        session = await registry.get_session("abc123")
        assert session is not None
        assert session.session_id == "abc123"
        assert session.origin == "telegram"
        assert session.status == "idle"

    async def test_list_sessions(self, registry):
        await registry.add_session("s1", "telegram", "/tmp/a", "prompt1")
        await registry.add_session("s2", "mac", "/tmp/b", "prompt2")
        sessions = await registry.list_sessions()
        assert len(sessions) == 2

    async def test_update_status(self, registry):
        await registry.add_session("s1", "telegram", "/tmp/a", "test")
        await registry.update_status("s1", "running")
        session = await registry.get_session("s1")
        assert session.status == "running"

    async def test_upsert_existing_session(self, registry):
        await registry.add_session("s1", "mac", "/tmp/a", "first")
        await registry.add_session("s1", "mac", "/tmp/a", "second")
        sessions = await registry.list_sessions()
        assert len(sessions) == 1
        session = await registry.get_session("s1")
        assert session.last_prompt == "second"

    async def test_get_nonexistent_returns_none(self, registry):
        session = await registry.get_session("nonexistent")
        assert session is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_session_registry.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement registry.py**

```
telegram-mac-remote/src/session/__init__.py
```
```python
```

```
telegram-mac-remote/src/session/registry.py
```

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import aiosqlite


@dataclass
class Session:
    session_id: str
    origin: str  # "telegram" | "mac"
    working_dir: str
    status: str  # "running" | "idle" | "finished"
    last_prompt: str
    started_at: str


class SessionRegistry:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                origin TEXT NOT NULL,
                working_dir TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'idle',
                last_prompt TEXT NOT NULL DEFAULT '',
                started_at TEXT NOT NULL
            )
        """)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    async def add_session(
        self,
        session_id: str,
        origin: str,
        working_dir: str,
        last_prompt: str,
    ) -> None:
        now = datetime.now().isoformat()
        await self._db.execute(
            """
            INSERT INTO sessions (session_id, origin, working_dir, status, last_prompt, started_at)
            VALUES (?, ?, ?, 'idle', ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                last_prompt = excluded.last_prompt,
                status = excluded.status
            """,
            (session_id, origin, working_dir, last_prompt, now),
        )
        await self._db.commit()

    async def get_session(self, session_id: str) -> Session | None:
        async with self._db.execute(
            "SELECT session_id, origin, working_dir, status, last_prompt, started_at FROM sessions WHERE session_id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return Session(*row)

    async def list_sessions(self) -> list[Session]:
        async with self._db.execute(
            "SELECT session_id, origin, working_dir, status, last_prompt, started_at FROM sessions ORDER BY started_at DESC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [Session(*row) for row in rows]

    async def update_status(self, session_id: str, status: str) -> None:
        await self._db.execute(
            "UPDATE sessions SET status = ? WHERE session_id = ?",
            (status, session_id),
        )
        await self._db.commit()
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_session_registry.py -v`
Expected: 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/session/ telegram-mac-remote/tests/test_session_registry.py
git commit -m "feat: SQLite session registry with CRUD operations and upsert support"
```

---

### Task 7: Session Scanner (Background Task)

**Files:**
- Create: `telegram-mac-remote/src/session/scanner.py`
- Create: `telegram-mac-remote/tests/test_scanner.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_scanner.py
```

```python
import pytest
import pytest_asyncio
import json
from pathlib import Path
from unittest.mock import patch

from src.session.scanner import SessionScanner
from src.session.registry import SessionRegistry


@pytest_asyncio.fixture
async def registry(tmp_path):
    db_path = str(tmp_path / "sessions.db")
    reg = SessionRegistry(db_path)
    await reg.initialize()
    yield reg
    await reg.close()


@pytest.mark.asyncio
class TestSessionScanner:
    async def test_scan_discovers_json_sessions(self, registry, tmp_path):
        # Create fake claude projects dir
        projects_dir = tmp_path / ".claude" / "projects" / "my-project"
        projects_dir.mkdir(parents=True)
        session_file = projects_dir / "session1.json"
        session_file.write_text(json.dumps({
            "sessionId": "abc123",
            "workingDirectory": "/tmp/my-project",
            "lastPrompt": "hello world",
        }))

        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()

        sessions = await registry.list_sessions()
        assert len(sessions) == 1
        assert sessions[0].session_id == "abc123"
        assert sessions[0].origin == "mac"

    async def test_scan_skips_invalid_json(self, registry, tmp_path):
        projects_dir = tmp_path / ".claude" / "projects" / "bad-project"
        projects_dir.mkdir(parents=True)
        (projects_dir / "bad.json").write_text("not valid json")

        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()

        sessions = await registry.list_sessions()
        assert len(sessions) == 0

    async def test_scan_handles_missing_dir(self, registry, tmp_path):
        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()  # Should not raise

        sessions = await registry.list_sessions()
        assert len(sessions) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_scanner.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement scanner.py**

This module scans `~/.claude/projects/` to discover sessions started from the Mac terminal. Since the exact Claude Code internal file format may vary, the scanner uses a best-effort approach.

```
telegram-mac-remote/src/session/scanner.py
```

```python
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from src.session.registry import SessionRegistry

logger = logging.getLogger(__name__)


class SessionScanner:
    def __init__(self, registry: SessionRegistry, scan_interval: int = 60):
        self._registry = registry
        self._scan_interval = scan_interval
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._scan_loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _scan_loop(self) -> None:
        while True:
            try:
                await self._scan()
            except Exception:
                logger.exception("Session scan failed")
            await asyncio.sleep(self._scan_interval)

    async def _scan(self) -> None:
        claude_dir = Path.home() / ".claude" / "projects"
        if not claude_dir.exists():
            return

        for project_dir in claude_dir.iterdir():
            if not project_dir.is_dir():
                continue
            # Look for session state files
            for state_file in project_dir.glob("*.json"):
                try:
                    data = json.loads(state_file.read_text())
                    session_id = data.get("sessionId") or data.get("session_id") or state_file.stem
                    working_dir = data.get("workingDirectory") or data.get("cwd") or str(project_dir)
                    last_prompt = data.get("lastPrompt") or data.get("last_prompt") or ""

                    await self._registry.add_session(
                        session_id=str(session_id),
                        origin="mac",
                        working_dir=str(working_dir),
                        last_prompt=str(last_prompt),
                    )
                except (json.JSONDecodeError, KeyError):
                    continue
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_scanner.py -v`
Expected: 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/session/scanner.py telegram-mac-remote/tests/test_scanner.py
git commit -m "feat: background session scanner for discovering Mac terminal Claude sessions"
```

---

### Task 8: Free-form Natural Language Handler

**Files:**
- Create: `telegram-mac-remote/src/handlers/freeform.py`
- Create: `telegram-mac-remote/tests/test_freeform.py`

- [ ] **Step 1: Write the failing test**

```
telegram-mac-remote/tests/test_freeform.py
```

```python
import pytest
from unittest.mock import AsyncMock, patch

from src.handlers.freeform import FreeformHandler


class TestFreeformHandler:
    def setup_method(self):
        self.handler = FreeformHandler(
            blocked_commands=["rm -rf /"],
            confirm_patterns=["rm -rf"],
            default_confirm=True,
        )

    def test_default_requires_confirmation(self):
        assert self.handler.requires_confirmation is True

    def test_can_disable_confirmation(self):
        self.handler.set_confirm(False)
        assert self.handler.requires_confirmation is False

    @pytest.mark.asyncio
    async def test_generate_command(self):
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as mock_proc:
            process = AsyncMock()
            process.communicate = AsyncMock(return_value=(b"ls -la /tmp", b""))
            process.returncode = 0
            mock_proc.return_value = process

            cmd = await self.handler.generate_command("list files in tmp")
            assert cmd is not None

    @pytest.mark.asyncio
    async def test_execute_blocked_command(self):
        result = await self.handler.execute_command("rm -rf /")
        assert result.success is False
        assert "blocked" in result.output.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_freeform.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement freeform.py**

```
telegram-mac-remote/src/handlers/freeform.py
```

```python
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from src.utils.safety import SafetyChecker


@dataclass
class FreeformResult:
    success: bool
    output: str


class FreeformHandler:
    SYSTEM_PROMPT = (
        "You are a Mac assistant. Given the user's request, output ONLY the exact shell command "
        "to execute. No explanation, no markdown, just the command. If the request is unclear "
        "or cannot be done via shell, output: ERROR: <reason>"
    )

    def __init__(
        self,
        blocked_commands: list[str],
        confirm_patterns: list[str],
        default_confirm: bool = True,
    ):
        self._checker = SafetyChecker(
            blocked_commands=blocked_commands,
            confirm_patterns=confirm_patterns,
        )
        self._confirm = default_confirm

    @property
    def requires_confirmation(self) -> bool:
        return self._confirm

    def set_confirm(self, value: bool) -> None:
        self._confirm = value

    async def generate_command(self, user_message: str) -> str | None:
        """Use Claude Code to translate natural language to a shell command."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "claude", "-p", f"{self.SYSTEM_PROMPT}\n\nUser request: {user_message}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=30)
            result = stdout.decode("utf-8", errors="replace").strip()

            if result.startswith("ERROR:"):
                return None
            return result
        except (asyncio.TimeoutError, FileNotFoundError):
            return None

    async def execute_command(self, command: str) -> FreeformResult:
        """Execute a shell command after safety checks."""
        if self._checker.is_blocked(command):
            return FreeformResult(success=False, output="Command is blocked for safety.")

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
        except asyncio.TimeoutError:
            return FreeformResult(success=False, output="Command timed out after 60s")

        output = stdout.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            err = stderr.decode("utf-8", errors="replace").strip()
            return FreeformResult(success=False, output=err or output or "Command failed")

        return FreeformResult(success=True, output=output or "Done.")

    def check_needs_confirmation(self, command: str) -> bool:
        """Check if a generated command needs user confirmation."""
        if self._confirm:
            return True
        return self._checker.needs_confirmation(command)
```

- [ ] **Step 4: Run tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_freeform.py -v`
Expected: 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add telegram-mac-remote/src/handlers/freeform.py telegram-mac-remote/tests/test_freeform.py
git commit -m "feat: free-form NL handler with Claude Code command generation and safety checks"
```

---

### Task 9: Telegram Bot Router & Main Entry Point

**Files:**
- Create: `telegram-mac-remote/src/router.py`
- Create: `telegram-mac-remote/src/main.py`
- Create: `telegram-mac-remote/tests/test_router.py`

- [ ] **Step 1: Write the failing test for router**

```
telegram-mac-remote/tests/test_router.py
```

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd telegram-mac-remote && python -m pytest tests/test_router.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement router.py**

```
telegram-mac-remote/src/router.py
```

```python
from __future__ import annotations

BUILTIN_COMMANDS = {"help", "start", "sessions", "session", "logs", "dryrun", "confirm", "cancel", "unlock"}
CLAUDE_PREFIXES = {"claude", "claude_session", "claude_resume", "claude_stop", "claude_cd", "claude_timeout", "claude_attach", "claude_detach"}


def classify_message(
    text: str,
    known_commands: set[str],
) -> tuple[str, str, str]:
    """Classify a message into (type, command, arg).

    Types: "predefined", "claude", "builtin", "freeform"
    """
    text = text.strip()

    if not text.startswith("/"):
        return ("freeform", "", text)

    # Parse /command arg
    parts = text[1:].split(None, 1)
    command = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""

    if command in BUILTIN_COMMANDS:
        return ("builtin", command, arg)
    if command in CLAUDE_PREFIXES:
        return ("claude", command, arg)
    if command in known_commands:
        return ("predefined", command, arg)

    # Unknown /command — treat as freeform
    return ("freeform", "", text)
```

- [ ] **Step 4: Run router tests**

Run: `cd telegram-mac-remote && python -m pytest tests/test_router.py -v`
Expected: 7 tests PASS

- [ ] **Step 5: Implement main.py — the full Telegram bot wiring**

```
telegram-mac-remote/src/main.py
```

```python
from __future__ import annotations

import asyncio
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from src.auth import AuthGuard
from src.config import load_config, AppConfig
from src.handlers.claude_executor import ClaudeExecutor
from src.handlers.freeform import FreeformHandler
from src.handlers.mac_commands import MacCommandHandler
from src.router import classify_message, CLAUDE_PREFIXES, BUILTIN_COMMANDS
from src.session.registry import SessionRegistry
from src.session.scanner import SessionScanner
from src.utils.messaging import split_message, format_output, OutputType

logger = logging.getLogger(__name__)

# Global state — initialized in main()
config: AppConfig
auth: AuthGuard
mac_handler: MacCommandHandler
claude_executor: ClaudeExecutor
freeform_handler: FreeformHandler
session_registry: SessionRegistry
session_scanner: SessionScanner

# Pending confirmations: user_id -> (type, data)
pending_confirms: dict[int, tuple[str, str]] = {}


def _setup_logging() -> None:
    log_dir = Path.home() / "Library" / "Logs" / "telegram-mac-remote"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "bot.log", maxBytes=10 * 1024 * 1024, backupCount=5
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


async def _send_reply(update: Update, text: str, label: bool = False) -> None:
    """Send a reply, splitting into multiple messages if needed."""
    chunks = split_message(text, max_size=config.messaging.max_chunk_size, label=label)
    for chunk in chunks:
        await update.message.reply_text(chunk, parse_mode="Markdown")
        if len(chunks) > 1:
            await asyncio.sleep(0.3)


def _check_auth(update: Update) -> bool:
    user_id = update.effective_user.id
    if auth.is_rate_limited():
        return False
    if not auth.check_user(user_id):
        logger.warning("Unauthorized access attempt from user %s", user_id)
        return False
    auth.record_activity()
    return True


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Main message handler — routes all messages."""
    if not _check_auth(update):
        return

    text = update.message.text or ""
    known_cmds = set(mac_handler.list_commands().keys())
    msg_type, command, arg = classify_message(text, known_cmds)

    if msg_type == "predefined":
        await _handle_predefined(update, command, arg)
    elif msg_type == "claude":
        await _handle_claude(update, command, arg)
    elif msg_type == "builtin":
        await _handle_builtin(update, command, arg)
    elif msg_type == "freeform":
        await _handle_freeform(update, arg)


async def _handle_predefined(update: Update, command: str, arg: str) -> None:
    if mac_handler.needs_confirmation(command):
        if auth.needs_reauth_for_destructive():
            await _send_reply(update, format_output(
                f"PIN required for /{command}. Reply: /unlock <pin>", OutputType.WARNING
            ))
            return
        pending_confirms[update.effective_user.id] = ("predefined", f"{command}|{arg}")
        cmd_def = mac_handler.get_command(command)
        await _send_reply(update, format_output(
            f"Execute /{command} ({cmd_def.description})? Reply /confirm or /cancel",
            OutputType.WARNING,
        ))
        return

    result = await mac_handler.execute(command, arg)
    output_type = OutputType.SUCCESS if result.success else OutputType.ERROR
    await _send_reply(update, format_output(result.output, output_type), label=True)

    if result.send_file and result.success:
        file_path = Path(result.send_file)
        if file_path.exists():
            with open(file_path, "rb") as f:
                await update.message.reply_photo(photo=f)


async def _handle_claude(update: Update, command: str, arg: str) -> None:
    if command == "claude":
        if not arg:
            await _send_reply(update, format_output("Usage: /claude <prompt>", OutputType.ERROR))
            return
        msg = await update.message.reply_text(format_output("Processing...", OutputType.PROGRESS))
        buffer = ""
        try:
            async for chunk in claude_executor.execute(arg):
                buffer += chunk
                # Edit message with latest output (up to 4096 chars)
                if len(buffer) > config.messaging.max_chunk_size:
                    await msg.edit_text(buffer[:config.messaging.max_chunk_size])
                    await _send_reply(update, buffer[config.messaging.max_chunk_size:], label=True)
                    buffer = ""
                else:
                    await msg.edit_text(format_output(buffer, OutputType.PROGRESS))
        except RuntimeError as e:
            await _send_reply(update, format_output(str(e), OutputType.ERROR))
            return

        final = buffer or "Done."
        await msg.edit_text(format_output(final, OutputType.SUCCESS))

    elif command == "claude_stop":
        await claude_executor.stop()
        await _send_reply(update, format_output("Claude Code stopped.", OutputType.SUCCESS))

    elif command == "claude_cd":
        if not arg:
            await _send_reply(update, f"Current directory: `{claude_executor.working_dir}`")
            return
        claude_executor.set_working_dir(arg)
        await _send_reply(update, format_output(f"Working directory set to: {arg}", OutputType.SUCCESS))

    elif command == "claude_timeout":
        try:
            import re
            match = re.match(r"^(\d+)(m|s)?$", arg.strip())
            if not match:
                raise ValueError("bad format")
            value = int(match.group(1))
            unit = match.group(2)
            seconds = value * 60 if unit == "m" else value
            claude_executor.set_timeout(seconds)
            await _send_reply(update, format_output(f"Timeout set to {seconds}s", OutputType.SUCCESS))
        except ValueError:
            await _send_reply(update, format_output("Usage: /claude_timeout <seconds or Nm>", OutputType.ERROR))

    elif command == "claude_resume":
        if not arg:
            await _send_reply(update, format_output("Usage: /claude_resume <session_id>", OutputType.ERROR))
            return
        msg = await update.message.reply_text(format_output("Resuming session...", OutputType.PROGRESS))
        buffer = ""
        try:
            async for chunk in claude_executor.execute_resume(arg):
                buffer += chunk
                await msg.edit_text(format_output(buffer[-config.messaging.max_chunk_size:], OutputType.PROGRESS))
        except RuntimeError as e:
            await _send_reply(update, format_output(str(e), OutputType.ERROR))
            return
        await msg.edit_text(format_output(buffer or "Session ended.", OutputType.SUCCESS))

    elif command == "claude_attach":
        if not arg:
            await _send_reply(update, format_output("Usage: /claude_attach <session_id>", OutputType.ERROR))
            return
        session = await session_registry.get_session(arg)
        if not session:
            await _send_reply(update, format_output(f"Session not found: {arg}", OutputType.ERROR))
            return
        claude_executor.set_working_dir(session.working_dir)
        msg = await update.message.reply_text(format_output(f"Attaching to session {arg[:8]}...", OutputType.PROGRESS))
        buffer = ""
        try:
            async for chunk in claude_executor.execute_resume(arg):
                buffer += chunk
                await msg.edit_text(format_output(buffer[-config.messaging.max_chunk_size:], OutputType.PROGRESS))
        except RuntimeError as e:
            await _send_reply(update, format_output(str(e), OutputType.ERROR))
            return
        await msg.edit_text(format_output(buffer or "Session ended.", OutputType.SUCCESS))

    elif command == "claude_detach":
        if claude_executor.is_running:
            await claude_executor.stop()
            await _send_reply(update, format_output("Detached from session. Session continues in background.", OutputType.SUCCESS))
        else:
            await _send_reply(update, "No session attached.")

    elif command == "claude_session":
        sessions = await session_registry.list_sessions()
        if not sessions:
            await _send_reply(update, "No sessions found.")
            return
        lines = []
        for s in sessions:
            lines.append(f"`{s.session_id[:8]}` [{s.origin}] {s.status} — {s.working_dir}")
        await _send_reply(update, "\n".join(lines))


async def _handle_builtin(update: Update, command: str, arg: str) -> None:
    if command in ("help", "start"):
        cmds = mac_handler.list_commands()
        lines = ["*Telegram Mac Remote*\n", "*Mac Commands:*"]
        for name, defn in cmds.items():
            lines.append(f"  /{name} — {defn.description}")
        lines.append("\n*Claude Code:*")
        lines.append("  /claude <prompt> — Send prompt")
        lines.append("  /claude\\_stop — Stop running command")
        lines.append("  /claude\\_cd <path> — Set working dir")
        lines.append("  /claude\\_resume <id> — Resume session")
        lines.append("  /sessions — List sessions")
        lines.append("\n*Other:*")
        lines.append("  /dryrun on|off — Toggle dry-run mode")
        lines.append("  /logs [n] — Show recent logs")
        lines.append("\n_Or send any text for free-form commands._")
        await _send_reply(update, "\n".join(lines))

    elif command == "sessions":
        sessions = await session_registry.list_sessions()
        if not sessions:
            await _send_reply(update, "No sessions found.")
            return
        lines = []
        for s in sessions:
            lines.append(f"`{s.session_id[:8]}` [{s.origin}] {s.status} — {s.working_dir}")
        await _send_reply(update, "\n".join(lines))

    elif command == "confirm":
        user_id = update.effective_user.id
        pending = pending_confirms.pop(user_id, None)
        if not pending:
            await _send_reply(update, "Nothing to confirm.")
            return
        ptype, pdata = pending
        if ptype == "predefined":
            cmd, cmd_arg = pdata.split("|", 1)
            result = await mac_handler.execute(cmd, cmd_arg)
            output_type = OutputType.SUCCESS if result.success else OutputType.ERROR
            await _send_reply(update, format_output(result.output, output_type))
        elif ptype == "freeform":
            result = await freeform_handler.execute_command(pdata)
            output_type = OutputType.SUCCESS if result.success else OutputType.ERROR
            await _send_reply(update, format_output(result.output, output_type))

    elif command == "cancel":
        user_id = update.effective_user.id
        pending_confirms.pop(user_id, None)
        await _send_reply(update, "Cancelled.")

    elif command == "dryrun":
        if arg.lower() == "on":
            freeform_handler.set_confirm(True)
            await _send_reply(update, format_output("Dry-run mode ON — all free-form commands need confirmation", OutputType.SUCCESS))
        elif arg.lower() == "off":
            freeform_handler.set_confirm(False)
            await _send_reply(update, format_output("Dry-run mode OFF — free-form commands execute immediately", OutputType.WARNING))
        else:
            status = "ON" if freeform_handler.requires_confirmation else "OFF"
            await _send_reply(update, f"Dry-run mode is {status}")

    elif command == "unlock":
        if not arg:
            await _send_reply(update, format_output("Usage: /unlock <pin>", OutputType.ERROR))
            return
        if auth.validate_pin(arg):
            auth.record_activity()
            await _send_reply(update, format_output("PIN accepted. Destructive commands unlocked.", OutputType.SUCCESS))
        else:
            await _send_reply(update, format_output("Invalid PIN.", OutputType.ERROR))

    elif command == "session":
        if not arg:
            await _send_reply(update, format_output("Usage: /session <session_id>", OutputType.ERROR))
            return
        session = await session_registry.get_session(arg)
        if not session:
            await _send_reply(update, format_output(f"Session not found: {arg}", OutputType.ERROR))
            return
        lines = [
            f"*Session:* `{session.session_id}`",
            f"*Origin:* {session.origin}",
            f"*Status:* {session.status}",
            f"*Directory:* `{session.working_dir}`",
            f"*Last prompt:* {session.last_prompt or '(none)'}",
            f"*Started:* {session.started_at}",
        ]
        await _send_reply(update, "\n".join(lines))

    elif command == "logs":
        n = int(arg) if arg.isdigit() else 20
        log_path = Path.home() / "Library" / "Logs" / "telegram-mac-remote" / "bot.log"
        if not log_path.exists():
            await _send_reply(update, "No logs yet.")
            return
        lines = log_path.read_text().splitlines()[-n:]
        await _send_reply(update, format_output("\n".join(lines), OutputType.CODE), label=True)


async def _handle_freeform(update: Update, text: str) -> None:
    await update.message.reply_text(format_output("Generating command...", OutputType.PROGRESS))

    command = await freeform_handler.generate_command(text)
    if command is None:
        await _send_reply(update, format_output("Could not generate a command for that request.", OutputType.ERROR))
        return

    if freeform_handler.check_needs_confirmation(command):
        pending_confirms[update.effective_user.id] = ("freeform", command)
        await _send_reply(update, format_output(
            f"Generated command:\n`{command}`\n\nReply /confirm to execute or /cancel",
            OutputType.WARNING,
        ))
        return

    result = await freeform_handler.execute_command(command)
    output_type = OutputType.SUCCESS if result.success else OutputType.ERROR
    await _send_reply(update, format_output(result.output, output_type), label=True)


async def post_init(application: Application) -> None:
    """Initialize async resources after bot starts."""
    global session_registry, session_scanner
    db_path = str(Path.home() / ".telegram-mac-remote" / "sessions.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    session_registry = SessionRegistry(db_path)
    await session_registry.initialize()
    session_scanner = SessionScanner(session_registry)
    session_scanner.start()
    logger.info("Bot started successfully")


def main() -> None:
    global config, auth, mac_handler, claude_executor, freeform_handler

    _setup_logging()

    # Resolve config paths
    base_dir = Path(__file__).parent.parent
    settings_path = str(base_dir / "config" / "settings.yaml")
    commands_path = str(base_dir / "config" / "commands.yaml")

    config = load_config(settings_path, commands_path)

    auth = AuthGuard(
        allowed_user_ids=config.telegram.allowed_user_ids,
        unlock_pin=config.telegram.unlock_pin,
    )
    mac_handler = MacCommandHandler(config.commands, config.safety)
    claude_executor = ClaudeExecutor(
        default_working_dir=config.claude.default_working_dir,
        timeout_seconds=config.claude.timeout_seconds,
    )
    freeform_handler = FreeformHandler(
        blocked_commands=config.safety.blocked_commands,
        confirm_patterns=config.safety.confirm_patterns,
        default_confirm=True,  # Free-form commands always require confirmation by default
    )

    # Build Telegram application
    application = Application.builder().token(config.telegram.bot_token).post_init(post_init).build()

    # Single handler that routes everything
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    # Register all known commands through the same handler
    all_commands = (
        set(config.commands.keys())
        | CLAUDE_PREFIXES
        | BUILTIN_COMMANDS
    )
    for cmd in all_commands:
        application.add_handler(CommandHandler(cmd, handle_message))

    logger.info("Starting Telegram Mac Remote bot...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
```

- [ ] **Step 6: Run all tests**

Run: `cd telegram-mac-remote && python -m pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 7: Commit**

```bash
git add telegram-mac-remote/src/router.py telegram-mac-remote/src/main.py telegram-mac-remote/tests/test_router.py
git commit -m "feat: Telegram bot router and main entry point with full command wiring"
```

---

### Task 10: LaunchAgent Setup & README

**Files:**
- Create: `telegram-mac-remote/setup_launchagent.sh`
- Create: `telegram-mac-remote/README.md`

- [ ] **Step 1: Create setup_launchagent.sh**

```
telegram-mac-remote/setup_launchagent.sh
```

```bash
#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_NAME="com.telegram-mac-remote.bot"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
PYTHON_PATH="$(which python3)"
VENV_PYTHON="$SCRIPT_DIR/.venv/bin/python"

# Use venv python if available
if [ -f "$VENV_PYTHON" ]; then
    PYTHON_PATH="$VENV_PYTHON"
fi

echo "Setting up Telegram Mac Remote as LaunchAgent..."
echo "  Script dir: $SCRIPT_DIR"
echo "  Python: $PYTHON_PATH"

# Create plist
cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_PATH</string>
        <string>-m</string>
        <string>src.main</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$HOME/Library/Logs/telegram-mac-remote/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/Library/Logs/telegram-mac-remote/stderr.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin</string>
    </dict>
</dict>
</plist>
EOF

echo "  Plist written to: $PLIST_PATH"

# Load the agent
launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo ""
echo "LaunchAgent installed and started!"
echo ""
echo "Useful commands:"
echo "  launchctl start $PLIST_NAME     # Start manually"
echo "  launchctl stop $PLIST_NAME      # Stop"
echo "  launchctl unload $PLIST_PATH    # Disable auto-start"
echo ""
echo "IMPORTANT: Make sure to:"
echo "  1. Copy config.example.yaml to config/settings.yaml and fill in your values"
echo "  2. chmod 600 config/settings.yaml"
echo "  3. Grant Accessibility permissions to Terminal/Python in System Settings > Privacy & Security"
```

- [ ] **Step 2: Create README.md**

```
telegram-mac-remote/README.md
```

```markdown
# Telegram Mac Remote

Control your Mac Mini remotely via Telegram. Predefined Mac commands, Claude Code integration, and free-form natural language execution.

## Quick Start

1. **Create a Telegram bot** via [@BotFather](https://t.me/BotFather) and get the token
2. **Get your Telegram user ID** via [@userinfobot](https://t.me/userinfobot)
3. **Setup:**

\`\`\`bash
cd telegram-mac-remote
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp config.example.yaml config/settings.yaml
# Edit config/settings.yaml with your bot token, user ID, and PIN
chmod 600 config/settings.yaml
\`\`\`

4. **Run:**

\`\`\`bash
python -m src.main
\`\`\`

5. **Auto-start (LaunchAgent):**

\`\`\`bash
chmod +x setup_launchagent.sh
./setup_launchagent.sh
\`\`\`

## Commands

### Mac Commands
- \`/lock\` — Lock screen
- \`/screenshot\` — Take screenshot
- \`/open <url>\` — Open URL
- \`/app <name>\` — Open app
- \`/kill <name>\` — Kill app (requires confirm)
- \`/volume <0-100>\` — Set volume
- \`/battery\` — Battery status
- \`/ip\` — IP address
- \`/uptime\` — System uptime
- \`/disk\` — Disk usage
- \`/sleep\` — Sleep Mac (requires confirm)
- \`/say <text>\` — Text-to-speech
- \`/notify <text>\` — macOS notification

### Claude Code
- \`/claude <prompt>\` — Send prompt to Claude Code
- \`/claude_stop\` — Stop running command
- \`/claude_cd <path>\` — Set working directory
- \`/claude_resume <id>\` — Resume session
- \`/sessions\` — List all sessions

### Other
- \`/dryrun on|off\` — Toggle confirmation for free-form commands
- \`/logs [n]\` — Show recent bot logs
- Send any text — Free-form natural language command
\`\`\`
```

- [ ] **Step 3: Make setup script executable and commit**

```bash
chmod +x telegram-mac-remote/setup_launchagent.sh
git add telegram-mac-remote/setup_launchagent.sh telegram-mac-remote/README.md
git commit -m "feat: LaunchAgent setup script and README with quick start guide"
```

---

### Task 11: Integration Test — End-to-End Smoke Test

**Files:**
- Create: `telegram-mac-remote/tests/test_integration.py`

- [ ] **Step 1: Write integration test**

```
telegram-mac-remote/tests/test_integration.py
```

```python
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
```

- [ ] **Step 2: Run all tests**

Run: `cd telegram-mac-remote && python -m pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add telegram-mac-remote/tests/test_integration.py
git commit -m "test: integration smoke test verifying module wiring and routing pipeline"
```

---

### Task 12: Final Verification & Cleanup

- [ ] **Step 1: Run full test suite**

Run: `cd telegram-mac-remote && python -m pytest tests/ -v --tb=short`
Expected: All tests PASS

- [ ] **Step 2: Verify project structure**

Run: `find telegram-mac-remote -type f | sort`
Expected: All files from the file structure above are present

- [ ] **Step 3: Verify config.example.yaml can be used as template**

Run: `cd telegram-mac-remote && cp config.example.yaml config/settings.yaml && python -c "from src.config import load_config; load_config('config/settings.yaml', 'config/commands.yaml')"`
Expected: Loads successfully (with placeholder values)

- [ ] **Step 4: Clean up and final commit**

```bash
rm -f telegram-mac-remote/config/settings.yaml  # Remove test copy
git add -A telegram-mac-remote/
git commit -m "chore: final project cleanup and verification"
```
