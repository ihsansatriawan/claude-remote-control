from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import aiosqlite


@dataclass
class Session:
    session_id: str
    origin: str  # "telegram" | "mac"
    working_dir: str
    status: str  # "running" | "idle" | "finished"
    last_prompt: str
    started_at: str


class SessionRegistry:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                origin TEXT NOT NULL,
                working_dir TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'idle',
                last_prompt TEXT NOT NULL DEFAULT '',
                started_at TEXT NOT NULL
            )
        """)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    async def add_session(
        self,
        session_id: str,
        origin: str,
        working_dir: str,
        last_prompt: str,
    ) -> None:
        now = datetime.now().isoformat()
        await self._db.execute(
            """
            INSERT INTO sessions (session_id, origin, working_dir, status, last_prompt, started_at)
            VALUES (?, ?, ?, 'idle', ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                last_prompt = excluded.last_prompt,
                status = excluded.status
            """,
            (session_id, origin, working_dir, last_prompt, now),
        )
        await self._db.commit()

    async def get_session(self, session_id: str) -> Session | None:
        async with self._db.execute(
            "SELECT session_id, origin, working_dir, status, last_prompt, started_at FROM sessions WHERE session_id = ?",
            (session_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return Session(*row)

    async def list_sessions(self) -> list[Session]:
        async with self._db.execute(
            "SELECT session_id, origin, working_dir, status, last_prompt, started_at FROM sessions ORDER BY started_at DESC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [Session(*row) for row in rows]

    async def update_status(self, session_id: str, status: str) -> None:
        await self._db.execute(
            "UPDATE sessions SET status = ? WHERE session_id = ?",
            (status, session_id),
        )
        await self._db.commit()
