# Telegram Mac Remote

Control your Mac Mini remotely via Telegram. Send predefined Mac commands, interact with Claude Code, and execute free-form natural language instructions.

## Quick Start

1. **Create a Telegram bot** via [@BotFather](https://t.me/BotFather) and get the token
2. **Get your Telegram user ID** via [@userinfobot](https://t.me/userinfobot)
3. **Setup:**

```bash
cd telegram-mac-remote
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp config.example.yaml config/settings.yaml
# Edit config/settings.yaml with your bot token, user ID, and PIN
chmod 600 config/settings.yaml
```

4. **Run:**

```bash
python -m src.main
```

5. **Auto-start (LaunchAgent):**

```bash
chmod +x setup_launchagent.sh
./setup_launchagent.sh
```

## Commands

### Mac Commands
- `/lock` — Lock screen
- `/screenshot` — Take screenshot and send to Telegram
- `/open <url>` — Open URL in browser
- `/app <name>` — Open/focus application
- `/kill <name>` — Force quit application (requires confirm)
- `/volume <0-100>` — Set volume
- `/battery` — Battery & power status
- `/ip` — IP address
- `/uptime` — System uptime
- `/disk` — Disk usage
- `/sleep` — Sleep Mac (requires confirm)
- `/say <text>` — Text-to-speech
- `/notify <text>` — Show macOS notification
- `/brightness <0-100>` — Set brightness
- `/wake` — Wake Mac from screensaver

### Claude Code
- `/claude <prompt>` — Send prompt to Claude Code (streams output)
- `/claude_stop` — Stop running command
- `/claude_cd <path>` — Set working directory
- `/claude_timeout <Nm|seconds>` — Set timeout (e.g. `15m` or `300`)
- `/claude_resume <id>` — Resume session by ID
- `/claude_attach <id>` — Attach to a Mac terminal session and stream output
- `/claude_detach` — Stop forwarding (session continues)
- `/claude_session` — Show current session

### Session Management
- `/sessions` — List all sessions (Telegram + Mac terminal)
- `/session <id>` — Show session details

### Safety & Control
- `/unlock <pin>` — Unlock destructive commands (valid for 30 minutes)
- `/confirm` — Confirm a pending command
- `/cancel` — Cancel a pending command
- `/dryrun on|off` — Toggle confirmation requirement for free-form commands
- `/logs [n]` — Show last n lines of bot log (default 20)

### Free-form Commands
Send any plain text message and the bot will interpret it as a natural language command, generate the shell command, and ask for confirmation before executing.

Example: `check if port 8080 is in use`

## Security

- Only your Telegram user ID can control the bot
- Destructive commands require `/unlock <pin>` first
- Free-form commands always show the generated shell command before executing
- Blocked commands (e.g., `rm -rf /`) are never executed
- `/unlock` uses a bot-level PIN — your macOS password is never sent over Telegram

## Configuration

Edit `config/settings.yaml`:

```yaml
telegram:
  bot_token: "YOUR_BOT_TOKEN"
  allowed_user_ids: [YOUR_TELEGRAM_USER_ID]
  unlock_pin: "YOUR_PIN"

claude:
  default_working_dir: "~/Projects"
  timeout_seconds: 300

safety:
  blocked_commands: ["rm -rf /", "mkfs", "diskutil erase"]
  confirm_patterns: ["rm -rf", "shutdown", "reboot", "kill -9"]
  dry_run: false
```

Add custom commands in `config/commands.yaml` without code changes.

## Permissions Required

- **Accessibility** — Required for `/unlock` (keystroke simulation)
  - System Settings → Privacy & Security → Accessibility → Add Terminal or Python

## Logs

Bot logs are written to `~/Library/Logs/telegram-mac-remote/bot.log` with automatic rotation (10 MB max, 5 files).
