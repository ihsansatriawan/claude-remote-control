from __future__ import annotations

import asyncio
import logging
import re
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
        if arg.startswith("/"):
            await _send_reply(update, format_output(f"Unknown command: {arg.split()[0]}", OutputType.ERROR))
        else:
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
        lines.append("  /claude\\_attach <id> — Attach to Mac session")
        lines.append("  /sessions — List sessions")
        lines.append("\n*Other:*")
        lines.append("  /unlock <pin> — Unlock for destructive commands")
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

    elif command == "unlock":
        if not arg:
            await _send_reply(update, format_output("Usage: /unlock <pin>", OutputType.ERROR))
            return
        if auth.validate_pin(arg):
            auth.record_activity()
            await _send_reply(update, format_output("PIN accepted. Destructive commands unlocked.", OutputType.SUCCESS))
        else:
            await _send_reply(update, format_output("Invalid PIN.", OutputType.ERROR))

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
