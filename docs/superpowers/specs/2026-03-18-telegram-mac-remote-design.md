# Telegram Mac Remote — Design Spec

## Overview

A Python Telegram bot running on an always-on Mac Mini that enables remote control of the Mac and Claude Code sessions via Telegram. Single-user, monolith architecture, deployed as a macOS LaunchAgent.

## Goals

1. Remote control Mac Mini operations (lock, unlock, screenshot, open apps/URLs, etc.) via Telegram
2. Interact with Claude Code CLI from Telegram — send prompts, receive output
3. Two-way session continuity — resume Claude Code sessions started on Mac from Telegram, and vice versa
4. Free-form natural language commands interpreted by Claude Code and executed on Mac
5. Safe, extensible, auto-starting

## Non-Goals

- Multi-user support
- Web UI or other interfaces beyond Telegram
- Running on non-macOS systems
- MCP/Agent SDK integration (future consideration)

## Architecture

```
┌─────────────┐     ┌──────────────────────────────────────────┐
│  Telegram    │     │           Mac Mini (Python Bot)          │
│  (user)      │◄───►│                                          │
│              │     │  ┌─────────────┐  ┌──────────────────┐   │
└─────────────┘     │  │ Telegram     │  │ Command Router   │   │
                    │  │ Handler      │──►│                  │   │
                    │  └─────────────┘  │ ┌──────────────┐ │   │
                    │                   │ │ Mac Commands │ │   │
                    │  ┌─────────────┐  │ │ (predefined) │ │   │
                    │  │ Auth Guard  │  │ └──────────────┘ │   │
                    │  │ (user ID)   │  │ ┌──────────────┐ │   │
                    │  └─────────────┘  │ │ Claude Code  │ │   │
                    │                   │ │ CLI Executor │ │   │
                    │                   │ └──────────────┘ │   │
                    │                   │ ┌──────────────┐ │   │
                    │                   │ │ Free-form    │ │   │
                    │                   │ │ NL Executor  │ │   │
                    │                   │ └──────────────┘ │   │
                    │                   └──────────────────┘   │
                    └──────────────────────────────────────────┘
```

### Modules

1. **Telegram Handler** (`src/main.py`, `src/router.py`) — Receive messages, route to correct handler, send responses (with smart splitting)
2. **Auth Guard** (`src/auth.py`) — Check Telegram user ID on every request, reject unauthorized users
3. **Command Router** (`src/router.py`) — Classify messages as: predefined command, Claude Code command, or free-form natural language
4. **Mac Commands** (`src/handlers/mac_commands.py`) — Execute predefined macOS commands
5. **Claude Code Executor** (`src/handlers/claude_executor.py`) — Claude Code CLI wrapper, subprocess management
6. **Free-form Executor** (`src/handlers/freeform.py`) — Natural language to shell command via Claude Code
7. **Session Registry** (`src/session/registry.py`, `src/session/scanner.py`) — SQLite-based session tracking + scanning existing Mac sessions
8. **Messaging Utils** (`src/utils/messaging.py`) — Message splitting, formatting, streaming
9. **Safety Utils** (`src/utils/safety.py`) — Dangerous command detection, blocklist, confirmation flow

## Predefined Mac Commands

Executed directly without Claude Code — fast and predictable.

| Command | Function | Implementation |
|---|---|---|
| `/lock` | Lock screen | `osascript` — activate screen saver |
| `/unlock <pin>` | Unlock screen (bot-level PIN, not macOS password) | Validate PIN locally → `osascript` keystroke simulation |
| `/screenshot` | Take screenshot, send to Telegram | `screencapture` → send as photo |
| `/open <url>` | Open URL in browser | URL validated & sanitized → `subprocess.run(["open", url])` (no shell interpolation) |
| `/app <name>` | Open/focus application | `open -a <name>` |
| `/kill <name>` | Force quit application | `pkill` / `osascript` |
| `/volume <0-100>` | Set volume | `osascript` set volume |
| `/brightness <0-100>` | Set brightness | `brightness` CLI |
| `/battery` | Battery & power status | `pmset -g batt` |
| `/ip` | Show IP address | `ifconfig` parse |
| `/uptime` | System uptime | `uptime` |
| `/disk` | Disk usage | `df -h` |
| `/sleep` | Sleep Mac | `pmset sleepnow` |
| `/wake` | Wake from sleep | Requires pre-configured `pmset repeat wake` schedule or external Wake-on-LAN device — see Limitations section |
| `/say <text>` | Text-to-speech | `say` command |
| `/notify <text>` | Show macOS notification | `osascript` display notification |

Commands are defined in `config/commands.yaml` — new commands can be added without code changes.

### Security Notes

- **`/unlock` uses a bot-level PIN** — NOT the macOS password. A separate unlock PIN is configured in `settings.yaml` and stored only on the Mac. The bot receives the PIN, validates it locally, then triggers unlock via `osascript`. The macOS password is never sent over Telegram.
- Destructive commands (`/kill`, `/sleep`) require confirmation: "Are you sure? Reply /confirm"

## Claude Code Integration

### Commands

| Command | Function |
|---|---|
| `/claude <prompt>` | Send prompt to Claude Code, receive output |
| `/claude_session` | List active session |
| `/claude_resume <id>` | Resume a previous session |
| `/claude_stop` | Stop currently running Claude Code process |
| `/claude_cd <path>` | Set working directory for subsequent commands |
| `/claude_timeout <duration>` | Set timeout for next command (e.g., `15m`) |

### Execution Flow

1. User sends `/claude buatkan REST API dengan Express`
2. Bot runs `claude -p "buatkan REST API dengan Express"` via subprocess
3. Bot streams output — sends updates to Telegram every 5 seconds when new output is available
4. On completion, sends final output. If long, splits into multiple messages.

### Defaults

- Working directory: `~/Projects/` (configurable in `settings.yaml`)
- Timeout: 5 minutes (overridable per command)

## Two-Way Session Management

### Session Registry (SQLite)

| Field | Description |
|---|---|
| `session_id` | Claude Code session ID |
| `origin` | `telegram` / `mac` |
| `working_dir` | Project directory |
| `status` | `running` / `idle` / `finished` |
| `last_prompt` | Last prompt sent |
| `started_at` | Timestamp |

### Session Discovery

Bot periodically scans `~/.claude/projects/` to detect sessions created directly on Mac terminal.

### Commands

| Command | Function |
|---|---|
| `/sessions` | List all sessions (Telegram + Mac) |
| `/session <id>` | Detail of one session |
| `/claude_resume <id>` | Resume session from Telegram |
| `/claude_attach <id>` | Watch a running Mac session — forward output to Telegram |

### Flow

- Start work on Mac terminal → leave → `/sessions` on Telegram → `/claude_attach <id>` → monitor and continue from phone
- Start work on Telegram → `/sessions` on Mac → resume in terminal

## Free-form Natural Language Executor

Messages that are not predefined commands or `/claude` commands are treated as natural language instructions.

### Flow

1. User sends plain text: "cek apakah ada proses Node yang jalan"
2. Bot detects this is not a predefined command
3. Bot sends to Claude Code with system prompt: "You are a Mac assistant. Translate the user message to an appropriate shell command, execute it, and return the result."
4. Claude Code generates & executes: `ps aux | grep node`
5. Result sent back to Telegram

### Safety Layer

- **Dangerous command detection** — If Claude Code wants to run a destructive command (`rm -rf`, `diskutil erase`, `shutdown`, etc.), bot sends confirmation to Telegram first: "Command: `rm -rf ~/Projects/old`. Continue? /confirm or /cancel"
- **Dry-run mode** — `/dryrun on` → bot only shows the command that would run, user reviews first
- **Blocklist** — Hardcoded list of commands that are never allowed (`rm -rf /`, `mkfs`, etc.)
- **All free-form commands require explicit confirmation by default** — Unlike predefined commands which only confirm for destructive ops, free-form NL commands always show the generated command and wait for `/confirm` before execution. This prevents obfuscated or unexpected commands from running silently. Users can `/dryrun off` to disable this for trusted sessions, but the default is always-confirm.

## Message Handling & Response Splitting

### Splitting Strategy

1. Output ≤ 4096 chars → send as 1 message
2. Output > 4096 chars → split at natural boundaries:
   - Priority 1: Split at nearest newline (`\n`) before limit
   - Priority 2: Split at nearest space
   - Priority 3: Hard cut at 4096
3. Each chunk sent sequentially with 0.3s delay (Telegram rate limit)
4. Chunks labeled: `[1/5]` ... `[5/5]`

### Formatting

- Code output → markdown code blocks
- Error → `❌` prefix
- Success → `✅` prefix
- Warning/confirm → `⚠️` prefix
- Progress/streaming → `⏳` prefix

### Streaming for Long-running Tasks

1. Send `⏳ Processing...` immediately as a single message
2. Every 5 seconds, **edit that same message** with new output appended (using Telegram `editMessageText`), avoiding message spam
3. If accumulated output exceeds 4096 chars, send current message as final and start a new streaming message
4. On completion → send final result with `✅`

## Security Hardening

### Authentication

- **Primary auth**: Telegram user ID check (hardcoded in config) on every incoming message
- **Secondary auth for destructive ops**: Bot-level PIN required for `/unlock`, `/kill`, `/sleep`, and any command matching `confirm_patterns`
- **Rate limiting**: Max 5 failed auth attempts per minute; after that, bot ignores messages for 10 minutes and sends an alert
- **Idle timeout**: After 30 minutes of no commands, destructive operations require re-entering the bot PIN

### Input Sanitization

- All predefined commands use `subprocess.run()` with argument lists — never `shell=True`
- User-provided arguments (URLs, app names, paths) are validated and sanitized before use
- Free-form NL commands always show the generated command for confirmation before execution

### Secrets Management

- `settings.yaml` contains secrets (bot token, PIN) — must be chmod 600
- `config.example.yaml` shipped without secrets
- `.gitignore` includes `config/settings.yaml`

## Concurrency & Command Queuing

- **One Claude Code command at a time** — if a `/claude` command is running and user sends another, bot replies: "A command is already running. `/claude_stop` to cancel, or wait."
- **Predefined Mac commands can run in parallel** with Claude Code commands (they're fast and independent)
- **Free-form NL commands** are queued behind any running Claude Code command (they use the same CLI)

## Error Handling

| Scenario | Behavior |
|---|---|
| Claude Code CLI crashes/hangs beyond timeout | Kill subprocess, send `❌ Command timed out after Xm` to Telegram |
| Network disconnection mid-stream | Buffer output locally, retry sending when reconnected |
| SQLite database corruption | Log error, recreate database (session history is best-effort, not critical) |
| Invalid YAML config | Refuse to start, log clear error message with line number |
| Telegram API rate limit (429) | Exponential backoff with max 3 retries per message |

## Session Discovery — Detail

### Scan Mechanism

- Scanner runs every **60 seconds** via asyncio background task
- Scans `~/.claude/projects/` directory structure for session metadata
- Uses Claude Code CLI `claude sessions list` (if available) or parses `.claude/` project state files
- New sessions found are inserted into SQLite registry with `origin: mac`

### `/claude_attach <id>` Implementation

- Resumes the session using `claude --resume <session_id>` in the session's working directory
- Subprocess stdout/stderr are streamed to Telegram via the same streaming mechanism
- User can send follow-up messages that are piped as input to the resumed session
- `/claude_detach` stops forwarding but keeps the session alive

## Logging & Observability

- Logs written to `~/Library/Logs/telegram-mac-remote/bot.log`
- Log rotation: 10MB max per file, keep 5 rotated files
- Log levels: INFO for commands executed, WARNING for auth failures, ERROR for crashes
- `/logs [n]` command: show last n lines of bot log (default 20)

## Limitations

- **`/wake`**: Cannot be triggered via bot when Mac is asleep (bot process is also suspended). Requires pre-configured `pmset repeat wake` schedule or an external device sending Wake-on-LAN packets. The setup script will offer to configure a `pmset` wake schedule.
- **`/unlock`**: Relies on `osascript` keystroke simulation which requires Accessibility permissions. Setup script will guide granting these permissions.
- **`confirm_patterns` matching is substring-based**: May miss obfuscated variations. This is acceptable because free-form commands always require confirmation by default, and predefined commands are pre-vetted.

## Project Structure

```
telegram-mac-remote/
├── config/
│   ├── settings.yaml          # Telegram token, user ID, defaults
│   └── commands.yaml          # Predefined commands registry (extensible)
├── src/
│   ├── __init__.py
│   ├── main.py                # Entry point, bot startup
│   ├── auth.py                # Auth guard (user ID check)
│   ├── router.py              # Command router
│   ├── handlers/
│   │   ├── __init__.py
│   │   ├── mac_commands.py    # Predefined Mac commands executor
│   │   ├── claude_executor.py # Claude Code CLI wrapper & session mgmt
│   │   └── freeform.py        # Natural language → command executor
│   ├── session/
│   │   ├── __init__.py
│   │   ├── registry.py        # SQLite session registry
│   │   └── scanner.py         # Scan existing Mac Claude sessions
│   └── utils/
│       ├── __init__.py
│       ├── messaging.py       # Message splitting & formatting
│       └── safety.py          # Dangerous command detection, blocklist
├── config.example.yaml        # Template config (no secrets)
├── requirements.txt
├── setup_launchagent.sh       # Script to install LaunchAgent
└── README.md
```

## Configuration

### `settings.yaml`

```yaml
telegram:
  bot_token: "YOUR_BOT_TOKEN"
  allowed_user_ids: [123456789]
  unlock_pin: "YOUR_PIN"  # Bot-level PIN for unlock & destructive ops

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

### `commands.yaml`

```yaml
commands:
  lock:
    description: "Lock screen"
    command: "osascript -e 'tell application \"System Events\" to keystroke \"q\" using {command down, control down}'"
  screenshot:
    description: "Take screenshot"
    command: "screencapture /tmp/screenshot.png"
    send_file: "/tmp/screenshot.png"
  kill:
    description: "Force quit application"
    command: "pkill -f '{name}'"
    confirm: true  # Requires confirmation before execution
  sleep:
    description: "Sleep Mac"
    command: "pmset sleepnow"
    confirm: true
  # Add new commands here without code changes
  # Set confirm: true for destructive commands
```

## Deployment

### LaunchAgent

- Installed via `setup_launchagent.sh` to `~/Library/LaunchAgents/`
- `RunAtLoad: true` — starts when user logs in
- `KeepAlive: true` — auto-restarts on crash
- Runs in user session (required for GUI access: screen lock, browser, etc.)

## Tech Stack

- **Python 3.11+**
- **python-telegram-bot** — async Telegram bot framework
- **aiosqlite** — async SQLite for session registry
- **PyYAML** — config parsing
- **subprocess/asyncio.subprocess** — shell command & Claude Code CLI execution

## Future Considerations

- Multi-user support with role-based permissions
- Web dashboard for session monitoring
- MCP/Agent SDK integration for deeper Claude Code integration
- File transfer (send/receive files via Telegram)
- Scheduled commands (cron-like)
