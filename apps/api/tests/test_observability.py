"""TNC-42: Sentry scrubbing and the operator usage dashboard."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.observability import init_sentry, scrub_event

DEV_USER = "00000000-0000-4000-8000-000000000001"


def test_sentry_is_off_without_dsn() -> None:
    assert init_sentry(Settings(sentry_dsn=None)) is False


def test_scrub_event_removes_images_urls_and_tokens() -> None:
    event = {
        "message": "failed https://b.example/x.png?X-Goog-Signature=abc123&a=1",
        "request": {
            "data": {"photo": "data:image/png;base64,AAAA"},
            "cookies": {"s": "1"},
            "headers": {"Authorization": "Bearer sekret", "Accept": "*/*"},
        },
        "user": {"email": "a@b.c", "ip_address": "1.2.3.4"},
        "exception": {"values": [{"value": "Bearer abc.def.ghi rejected"}]},
    }
    out = scrub_event(event)
    text = str(out)
    for leaked in ("abc123", "AAAA", "sekret", "a@b.c", "abc.def.ghi"):
        assert leaked not in text
    assert out["request"]["headers"]["Accept"] == "*/*"
    assert "data" not in out["request"] and "user" not in out


def test_admin_usage_is_forbidden_for_normal_users(client: TestClient) -> None:
    assert client.get("/admin/usage").status_code == 403


@pytest.fixture
def as_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "admin_user_ids", [DEV_USER])


def test_admin_usage_reports_calls_per_day(client: TestClient, as_admin: None) -> None:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    assert client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).status_code == 200
    report = client.get("/admin/usage?days=7").json()["days"]
    row = next(r for r in report if r["kind"] == "try_on")
    assert row["calls"] >= 1 and row["failures"] == 0 and row["failureRate"] == 0.0
    assert client.get("/admin/usage?days=0").status_code == 422
