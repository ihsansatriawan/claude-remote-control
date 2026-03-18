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
