"""Test setup: isolated SQLite DB + checkpoint DB in a temp dir, all integrations mocked, no LLM keys."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="collections-test-"))
os.environ.update({
    "ENVIRONMENT": "test",
    # set TEST_DATABASE_URL=postgresql+psycopg://... to run the suite against Postgres + pgvector (CI does)
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP / 'test.db'}"),
    "CHECKPOINT_DB_PATH": str(_TMP / "checkpoints.db"),
    "GROQ_API_KEY": "",
    "GOOGLE_API_KEY": "",
    "LANGSMITH_TRACING": "false",
    "ZOHO_MODE": "mock",
    "WHATSAPP_MODE": "mock",
    "EMAIL_MODE": "mock",
    "MCP_TRANSPORT": "inprocess",
    "EMBEDDINGS_PROVIDER": "hash",
    "API_KEY": "test-key",
    "MIN_DAYS_BETWEEN_CONTACTS": "0",
})

import pytest  # noqa: E402


@pytest.fixture(scope="module")
def seeded_db():
    from app.db.seed import seed

    seed(reset=True)
    yield


@pytest.fixture
def fresh_db():
    from app.db.seed import seed

    seed(reset=True)
    yield
