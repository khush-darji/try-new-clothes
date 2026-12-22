"""TNC-88: request IDs on every response and log record."""

import logging
import re

import pytest
from fastapi.testclient import TestClient

from app.request_id import request_id_var, resolve


def test_a_request_id_is_generated(client: TestClient) -> None:
    rid = client.get("/health").headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", rid)
    assert client.get("/health").headers["X-Request-ID"] != rid  # one per request


def test_a_safe_incoming_id_is_echoed(client: TestClient) -> None:
    res = client.get("/health", headers={"X-Request-ID": "web-1f2e3d4c.5b6a"})
    assert res.headers["X-Request-ID"] == "web-1f2e3d4c.5b6a"


@pytest.mark.parametrize("bad", ["short", "x" * 65, "has spaces in it", "evil\"quote1234", "line\\nbreak123"])
def test_unsafe_incoming_ids_are_replaced(client: TestClient, bad: str) -> None:
    rid = client.get("/health", headers={"X-Request-ID": bad}).headers["X-Request-ID"]
    assert rid != bad and re.fullmatch(r"[0-9a-f]{32}", rid)


def test_error_responses_carry_the_id(client: TestClient) -> None:
    not_found = client.get("/looks/00000000-0000-4000-8000-00000000dead")
    assert not_found.status_code == 404 and not_found.headers["X-Request-ID"]
    invalid = client.get("/garments?sort=sideways")
    assert invalid.status_code == 422 and invalid.headers["X-Request-ID"]


def test_cors_exposes_the_header(client: TestClient) -> None:
    res = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert "x-request-id" in res.headers.get("access-control-expose-headers", "").lower()


def test_log_records_get_the_request_id(caplog: pytest.LogCaptureFixture) -> None:
    from app.request_id import RequestIdFilter

    caplog.handler.addFilter(RequestIdFilter())
    logger = logging.getLogger("tnc.test.rid")
    token = request_id_var.set("req-12345678")
    try:
        with caplog.at_level(logging.INFO, logger="tnc.test.rid"):
            logger.info("inside a request")
    finally:
        request_id_var.reset(token)
    with caplog.at_level(logging.INFO, logger="tnc.test.rid"):
        logger.info("outside")
    assert [r.request_id for r in caplog.records] == ["req-12345678", "-"]  # type: ignore[attr-defined]


def test_resolve() -> None:
    assert resolve("abc-DEF_123.x") == "abc-DEF_123.x"
    assert resolve(None) != resolve(None)
