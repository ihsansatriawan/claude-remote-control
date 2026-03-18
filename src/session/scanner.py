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
