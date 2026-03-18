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
