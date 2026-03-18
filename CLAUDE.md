# CLAUDE.md

## Project Overview

Telegram bot for remote control of a Mac Mini. Single-user, monolith Python bot deployed as a macOS LaunchAgent.

Three command modes:
1. **Predefined Mac commands** — defined in `config/commands.yaml`, no code changes needed to add new ones
2. **Claude Code CLI** — subprocess wrapper with async streaming
3. **Free-form natural language** — Claude Code generates a shell command, user confirms before execution

## Architecture

```
src/
├── main.py           # Entry point, Telegram Application setup, all message handlers
├── router.py         # classify_message() — routes text to predefined/claude/builtin/freeform
├── auth.py           # AuthGuard — user ID allowlist, rate limiting, PIN validation
├── config.py         # load_config() — loads settings.yaml + commands.yaml into dataclasses
├── handlers/
│   ├── mac_commands.py    # MacCommandHandler — executes commands from commands.yaml
│   ├── claude_executor.py # ClaudeExecutor — async streaming subprocess wrapper for claude CLI
│   └── freeform.py        # FreeformHandler — NL → shell command via Claude Code
├── session/
│   ├── registry.py   # SessionRegistry — aiosqlite CRUD
│   └── scanner.py    # SessionScanner — background task scanning ~/.claude/projects/
└── utils/
    ├── messaging.py  # split_message(), format_output(), OutputType
    └── safety.py     # SafetyChecker — blocklist, confirm patterns, URL/arg sanitization
```

## Config Files

- `config/settings.yaml` — secrets (gitignored). Copy from `config.example.yaml` to start.
- `config/commands.yaml` — predefined Mac commands. Add new commands here without touching code.

## Running

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config/settings.yaml  # then fill in values
chmod 600 config/settings.yaml
python -m src.main
```

## Testing

```bash
pytest tests/ -v
```

All tests are unit/integration tests — no real Telegram token or Claude CLI needed. Async tests use `pytest-asyncio`. Mock subprocesses with `unittest.mock.AsyncMock`.

## Key Conventions

- **Never `shell=True`** for predefined commands — always `asyncio.create_subprocess_exec` with argument lists. `freeform.py` uses `create_subprocess_shell` intentionally (free-form commands are arbitrary shell strings; user confirms before execution).
- **Config is validated at load time** — `ConfigError` is raised on startup for invalid YAML, missing required fields, or unknown command types. Do not add silent fallbacks.
- **Adding a new predefined command**: edit `config/commands.yaml` only. No code changes required.
- **Auth check on every message** — `_check_auth()` is called at the top of `handle_message()`. Do not add handlers that bypass this.
- **Destructive operations require PIN** — commands with `confirm: true` in commands.yaml or matching `confirm_patterns` in settings must check `auth.needs_reauth_for_destructive()` before executing.
- **Free-form commands always confirm** — `default_confirm=True` in `FreeformHandler`. Do not change this default.

## Deployment

```bash
chmod +x setup_launchagent.sh
./setup_launchagent.sh
```

Installs a LaunchAgent (`~/Library/LaunchAgents/com.telegram-mac-remote.bot.plist`) with `RunAtLoad` and `KeepAlive`. Logs at `~/Library/Logs/telegram-mac-remote/`.

## Security Notes

- Telegram user ID is the primary auth gate — set `allowed_user_ids` in `settings.yaml`
- `/unlock <pin>` uses a bot-level PIN, never the macOS password
- PIN comparison uses `hmac.compare_digest` (constant-time) — keep it that way
- `settings.yaml` must be `chmod 600`
