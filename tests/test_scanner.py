import pytest
import pytest_asyncio
import json
from pathlib import Path
from unittest.mock import patch

from src.session.scanner import SessionScanner
from src.session.registry import SessionRegistry


@pytest_asyncio.fixture
async def registry(tmp_path):
    db_path = str(tmp_path / "sessions.db")
    reg = SessionRegistry(db_path)
    await reg.initialize()
    yield reg
    await reg.close()


@pytest.mark.asyncio
class TestSessionScanner:
    async def test_scan_discovers_json_sessions(self, registry, tmp_path):
        # Create fake claude projects dir
        projects_dir = tmp_path / ".claude" / "projects" / "my-project"
        projects_dir.mkdir(parents=True)
        session_file = projects_dir / "session1.json"
        session_file.write_text(json.dumps({
            "sessionId": "abc123",
            "workingDirectory": "/tmp/my-project",
            "lastPrompt": "hello world",
        }))

        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()

        sessions = await registry.list_sessions()
        assert len(sessions) == 1
        assert sessions[0].session_id == "abc123"
        assert sessions[0].origin == "mac"

    async def test_scan_skips_invalid_json(self, registry, tmp_path):
        projects_dir = tmp_path / ".claude" / "projects" / "bad-project"
        projects_dir.mkdir(parents=True)
        (projects_dir / "bad.json").write_text("not valid json")

        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()

        sessions = await registry.list_sessions()
        assert len(sessions) == 0

    async def test_scan_handles_missing_dir(self, registry, tmp_path):
        scanner = SessionScanner(registry)
        with patch.object(Path, "home", return_value=tmp_path):
            await scanner._scan()  # Should not raise

        sessions = await registry.list_sessions()
        assert len(sessions) == 0
