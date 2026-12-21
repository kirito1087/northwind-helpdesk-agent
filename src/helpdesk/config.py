"""Runtime configuration. Everything here has a working default, so the project
runs with no environment variables, no API key and no database."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = REPO_ROOT / "docs" / "policies"

DEFAULT_USER = "arjun.mehta@northwind.example"


@dataclass(frozen=True)
class Settings:
    """Resolved settings for one agent process."""

    user_email: str = DEFAULT_USER
    policy_dir: Path = POLICY_DIR
    # None means: no Postgres configured, the MCP server uses its SQLite fallback.
    db_url: str | None = None
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    top_k: int = 4
    model_timeout_s: float = 30.0
    extras: dict = field(default_factory=dict)

    @property
    def llm_mode(self) -> str:
        if self.openai_api_key:
            return "openai"
        if self.gemini_api_key:
            return "gemini"
        return "offline"

    @property
    def db_mode(self) -> str:
        return "postgres" if self.db_url else "sqlite-fallback"


def load_settings(**overrides) -> Settings:
    """Build settings from the environment, then apply explicit overrides."""
    env = os.environ
    values = dict(
        user_email=env.get("HELPDESK_USER") or DEFAULT_USER,
        db_url=env.get("HELPDESK_DB_URL") or None,
        openai_api_key=env.get("OPENAI_API_KEY") or None,
        gemini_api_key=env.get("GEMINI_API_KEY") or env.get("GOOGLE_API_KEY") or None,
    )
    values.update({k: v for k, v in overrides.items() if v is not None})
    return Settings(**values)
