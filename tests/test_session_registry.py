import pytest
import pytest_asyncio
from pathlib import Path

from src.session.registry import SessionRegistry, Session


@pytest_asyncio.fixture
async def registry(tmp_path):
    db_path = str(tmp_path / "sessions.db")
    reg = SessionRegistry(db_path)
    await reg.initialize()
    yield reg
    await reg.close()


@pytest.mark.asyncio
class TestSessionRegistry:
    async def test_add_and_get_session(self, registry):
        await registry.add_session(
            session_id="abc123",
            origin="telegram",
            working_dir="/tmp/project",
            last_prompt="hello",
        )
        session = await registry.get_session("abc123")
        assert session is not None
        assert session.session_id == "abc123"
        assert session.origin == "telegram"
        assert session.status == "idle"

    async def test_list_sessions(self, registry):
        await registry.add_session("s1", "telegram", "/tmp/a", "prompt1")
        await registry.add_session("s2", "mac", "/tmp/b", "prompt2")
        sessions = await registry.list_sessions()
        assert len(sessions) == 2

    async def test_update_status(self, registry):
        await registry.add_session("s1", "telegram", "/tmp/a", "test")
        await registry.update_status("s1", "running")
        session = await registry.get_session("s1")
        assert session.status == "running"

    async def test_upsert_existing_session(self, registry):
        await registry.add_session("s1", "mac", "/tmp/a", "first")
        await registry.add_session("s1", "mac", "/tmp/a", "second")
        sessions = await registry.list_sessions()
        assert len(sessions) == 1
        session = await registry.get_session("s1")
        assert session.last_prompt == "second"

    async def test_get_nonexistent_returns_none(self, registry):
        session = await registry.get_session("nonexistent")
        assert session is None
