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
