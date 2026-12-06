"""Run the API tests against a real Postgres test database (docker compose up -d db)."""

import asyncio
import os
from collections.abc import Iterator
from pathlib import Path

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+asyncpg://tnc:tnc@localhost:5432/tnc_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["DATABASE_POOL"] = "null"
os.environ["ANTHROPIC_API_KEY"] = ""  # never call the real stylist from tests
os.environ["TRYON_PROVIDER"] = "mock"
os.environ["AUTH_MODE"] = "dev"
os.environ.setdefault("INGEST_ALLOW_PRIVATE_HOSTS", "true")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app import deps
from app.db.tables import Base
from app.main import app

API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> None:
    """Apply the real Alembic migrations, so tests also prove the migrations work."""
    command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")


def _truncate() -> None:
    async def run() -> None:
        engine = create_async_engine(os.environ["DATABASE_URL"])
        names = ", ".join(t.name for t in Base.metadata.sorted_tables)
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {names} CASCADE"))
        await engine.dispose()

    asyncio.run(run())
    deps._dev_user_ready.clear()
    deps._subject_to_user.clear()


@pytest.fixture(autouse=True)
def no_image_downloads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garment enrichment downloads images for colour detection; never hit the network in tests."""
    from app.services import ingest

    async def none(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(ingest, "fetch_image", none)


@pytest.fixture(autouse=True)
def clean_db() -> Iterator[None]:
    _truncate()
    yield


@pytest.fixture
def client() -> TestClient:
    """Dev-mode client whose user has accepted photo processing (most tests try on)."""
    c = TestClient(app)
    assert c.post("/me/photo-consent").status_code == 200
    return c


def sql(query: str) -> list[tuple]:
    """Run a raw query against the test database (for asserting persisted state)."""

    async def run() -> list[tuple]:
        engine = create_async_engine(os.environ["DATABASE_URL"])
        async with engine.begin() as conn:
            result = await conn.execute(text(query))
            rows = [tuple(r) for r in result.all()] if result.returns_rows else []
        await engine.dispose()
        return rows

    return asyncio.run(run())
