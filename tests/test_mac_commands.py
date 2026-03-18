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
        assert "invalid" in result.output.lower() or "sanitiz" in result.output.lower() or "unsafe" in result.output.lower()
