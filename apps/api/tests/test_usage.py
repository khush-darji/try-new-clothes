"""TNC-42: per-user rate limits and usage tracking for try-on and suggestions."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.conftest import sql


def _garment(client: TestClient) -> str:
    return client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]


@pytest.fixture
def tiny_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "try_on_per_hour", 2)
    monkeypatch.setattr(s, "suggestions_per_hour", 1)


def test_usage_starts_empty_with_limits(client: TestClient) -> None:
    u = client.get("/me/usage").json()
    assert u["tryOn"] == {
        "usedLastHour": 0, "limitPerHour": 30, "callsToday": 0, "failuresToday": 0, "avgLatencyMs": 0, "costTodayUsd": 0.0,
    }
    assert u["suggestions"]["limitPerHour"] == 60


def test_try_on_is_rate_limited_per_user(client: TestClient, tiny_limits: None) -> None:
    gid = _garment(client)
    body = {"personPhotoId": "p", "garmentIds": [gid]}
    assert client.post("/try-on", json=body).status_code == 200
    assert client.post("/try-on", json=body).status_code == 200
    r = client.post("/try-on", json=body)
    assert r.status_code == 429
    assert "limit of 2 try-ons per hour" in r.json()["detail"]
    assert int(r.headers["retry-after"]) > 0
    u = client.get("/me/usage").json()["tryOn"]
    assert u["usedLastHour"] == 2 and u["callsToday"] == 2 and u["failuresToday"] == 0  # blocked calls aren't counted


def test_suggestions_have_their_own_limit(client: TestClient, tiny_limits: None) -> None:
    gid = _garment(client)
    assert client.post("/suggestions", json={"garmentId": gid}).status_code == 200
    r = client.post("/suggestions", json={"garmentId": gid})
    assert r.status_code == 429 and "suggestion requests" in r.json()["detail"]
    assert client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).status_code == 200


def test_try_from_suggestion_counts_as_try_on_and_checks_first(client: TestClient, tiny_limits: None) -> None:
    gid = _garment(client)
    body = {"personPhotoId": "p", "garmentIds": [gid]}
    client.post("/try-on", json=body)
    client.post("/try-on", json=body)
    before = len(client.get("/garments").json())
    suggestion = {"kind": "bottom", "title": "Jeans", "reason": "Neutral.", "season": "all", "colors": ["blue"], "links": []}
    r = client.post("/suggestions/try-on", json={"garmentIds": [gid], "suggestion": suggestion})
    assert r.status_code == 429
    assert len(client.get("/garments").json()) == before  # nothing stored when blocked


def test_failed_render_is_recorded_as_error(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import tryon

    async def low(*_a: object, **_k: object) -> float:
        return 0.1

    monkeypatch.setattr(tryon, "identity_score", low)
    gid = _garment(client)
    assert client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).status_code == 409
    assert sql("SELECT kind, status FROM usage_events") == [("try_on", "error")]
    u = client.get("/me/usage").json()["tryOn"]
    assert u["callsToday"] == 1 and u["failuresToday"] == 1


def test_usage_is_per_user_and_deleted_with_account(client: TestClient) -> None:
    gid = _garment(client)
    client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]})
    assert sql("SELECT count(*) FROM usage_events") == [(1,)]
    assert client.delete("/me").status_code == 204
    assert sql("SELECT count(*) FROM usage_events") == [(0,)]
    assert TestClient(app).get("/me/usage").json()["tryOn"]["callsToday"] == 0
