import sys
from pathlib import Path

import pytest
import pytest_asyncio

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from helpdesk.agent import HelpdeskAgent  # noqa: E402
from helpdesk.config import load_settings  # noqa: E402


@pytest.fixture(autouse=True)
def clean_env(tmp_path, monkeypatch):
    """Every test gets its own database and no API keys, so the offline path is
    the one under test unless a test says otherwise."""
    monkeypatch.setenv("HELPDESK_SQLITE_PATH", str(tmp_path / "helpdesk.sqlite3"))
    for name in ("HELPDESK_DB_URL", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest_asyncio.fixture
async def agent():
    async with HelpdeskAgent(load_settings()) as instance:
        yield instance
