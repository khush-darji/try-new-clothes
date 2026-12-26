"""TNC-94: liveness and readiness endpoints."""

import pytest
from fastapi.testclient import TestClient

from app import main


def test_liveness_has_no_dependencies(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ready_when_the_database_answers(client: TestClient) -> None:
    res = client.get("/health/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ready", "database": "ok"}


def test_not_ready_when_the_database_fails(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken:
        def connect(self) -> None:
            raise ConnectionRefusedError("postgres://tnc:s3cret@db:5432 refused")

    monkeypatch.setattr(main.db_session, "get_engine", lambda: Broken())
    res = client.get("/health/ready")
    assert res.status_code == 503
    assert res.json() == {"status": "not ready", "database": "unavailable"}
    assert "s3cret" not in res.text and "refused" not in res.text


def test_not_ready_when_the_database_hangs(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    class Slow:
        def connect(self) -> "Slow":
            return self

        async def __aenter__(self) -> "Slow":
            await asyncio.sleep(5)
            return self

        async def __aexit__(self, *exc: object) -> None:
            return None

    monkeypatch.setattr(main, "READY_TIMEOUT_S", 0.05)
    monkeypatch.setattr(main.db_session, "get_engine", lambda: Slow())
    assert client.get("/health/ready").status_code == 503
