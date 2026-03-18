from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any


async def _iter_lines(stream: Any) -> AsyncGenerator[bytes, None]:
    """Iterate lines from a stream that may be a sync or async iterator."""
    it = stream.__aiter__()
    anext = getattr(it, "__anext__", None)
    if anext is not None:
        # True async iterator
        try:
            while True:
                line = await anext()
                yield line
        except StopAsyncIteration:
            return
    else:
        # Sync iterator (used in tests)
        for line in it:
            yield line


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

            try:
                async for line in _iter_lines(self._process.stdout):
                    yield line.decode("utf-8", errors="replace")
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

            async for line in _iter_lines(self._process.stdout):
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
