"""TNC-59: baseline security headers on API responses."""

from fastapi.testclient import TestClient

from app.main import app


def test_api_sends_security_headers() -> None:
    res = TestClient(app).get("/health")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["referrer-policy"] == "no-referrer"
    assert res.headers["content-security-policy"] == "frame-ancestors 'none'"
