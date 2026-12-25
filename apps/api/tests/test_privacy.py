"""TNC-14: account deletion, photo-processing consent and log scrubbing."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.log_scrub import ScrubFilter, install, scrub
from app.main import app
from tests.conftest import sql
from tests.test_uploads import png


def test_try_on_requires_photo_consent() -> None:
    c = TestClient(app)  # no consent yet
    gid = c.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    body = {"personPhotoId": "p", "garmentIds": [gid]}
    r = c.post("/try-on", json=body)
    assert r.status_code == 403 and "accept how your photos are processed" in r.json()["detail"]
    assert c.get("/me").json()["photoConsentAt"] is None

    assert c.post("/me/photo-consent").json()["photoConsentAt"] is not None
    assert c.post("/try-on", json=body).status_code == 200

    assert c.delete("/me/photo-consent").json()["photoConsentAt"] is None  # withdraw
    assert c.post("/try-on", json=body).status_code == 403


def test_delete_my_account_removes_everything(client: TestClient) -> None:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    tid = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).json()["id"]
    lid = client.post("/looks", json={"name": "L", "garmentIds": [gid], "tryOnResultIds": [tid]}).json()["id"]
    token = client.post(f"/looks/{lid}/share").json()["token"]
    client.put("/me/body-profile", json={"heightCm": 170})
    client.post("/uploads", content=png(), headers={"content-type": "image/png"})
    client.post("/photos", content=png(size=(300, 400)), headers={"content-type": "image/png"})
    sql("INSERT INTO render_images (user_id, content_type, data) SELECT id, 'image/png', '\\x00'::bytea FROM users")
    sql("INSERT INTO look_exports (saved_look_id, version, status) SELECT id, 1, 'ready' FROM saved_looks")

    assert client.delete("/me").status_code == 204
    for table in ("users", "garments", "try_on_results", "saved_looks", "look_exports", "body_profiles",
                  "person_photos", "uploads", "render_images", "saved_look_garments", "try_on_result_garments"):
        assert sql(f"SELECT count(*) FROM {table}") == [(0,)], table

    assert client.get(f"/shared/{token}").status_code == 404  # TNC-36: the private link dies with the account

    # The next request starts a fresh, empty account (no consent carried over).
    assert client.get("/me").json()["photoConsentAt"] is None
    assert client.get("/garments").json() == []


@pytest.mark.parametrize(
    ("raw", "leak"),
    [
        ("render data:image/png;base64," + "iVBORw0KGgo" * 30, "iVBORw0KGgo"),
        ('{"bytesBase64Encoded": "' + "QUJD" * 10 + '"}', "QUJDQUJD"),
        ("GET https://storage.googleapis.com/b/p.jpg?X-Goog-Signature=abc123def&X-Goog-Expires=900", "abc123def"),
        ("https://bucket.s3.amazonaws.com/p.jpg?X-Amz-Signature=deadbeef&X-Amz-Credential=AKIA1", "deadbeef"),
        ("https://acct.blob.core.windows.net/c/p.jpg?sp=r&se=2026-12-31&sig=s3cr3t", "s3cr3t"),
        ("Authorization: Bearer eyJhbGciOiJSUzI1NiJ9.payload.sig", "eyJhbGciOiJSUzI1NiJ9"),
        ("blob " + "A" * 300, "A" * 300),
    ],
    ids=["data-url", "vertex-bytes", "gcs-signed", "s3-signed", "azure-sas", "bearer", "long-base64"],
)
def test_scrub_redacts_sensitive_values(raw: str, leak: str) -> None:
    clean = scrub(raw)
    assert leak not in clean and "[redacted]" in clean


def test_scrub_keeps_normal_messages() -> None:
    msg = 'GET /garments?category=top HTTP/1.1" 200 for user 00000000-0000-4000-8000-000000000001'
    assert scrub(msg) == msg


def test_log_records_and_exceptions_are_scrubbed(caplog: pytest.LogCaptureFixture) -> None:
    install()
    logger = logging.getLogger("tnc.test")
    caplog.handler.addFilter(ScrubFilter())
    with caplog.at_level(logging.INFO, logger="tnc.test"):
        logger.info("fetched %s", "https://x.test/a.jpg?token=supersecret")
        try:
            raise ValueError("bad image data:image/jpeg;base64," + "/9j/4AAQ" * 40)
        except ValueError:
            logger.exception("render failed")
    text = caplog.text
    assert "supersecret" not in text and "/9j/4AAQ/9j" not in text
    assert "[redacted]" in text


def _access_record(path: str) -> logging.LogRecord:
    """A record shaped exactly like uvicorn's access log: five positional args."""
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 0,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:5000", "GET", path, "1.1", 200), None,
    )


def test_access_log_keeps_its_args_and_formats(caplog: pytest.LogCaptureFixture) -> None:
    """TNC-84: scrubbing must not empty record.args; uvicorn's AccessFormatter unpacks five values."""
    from uvicorn.logging import AccessFormatter

    record = _access_record("/uploads/abc?exp=1797000000&sig=deadbeefcafe")
    assert ScrubFilter().filter(record)
    assert isinstance(record.args, tuple) and len(record.args) == 5
    line = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s', use_colors=False).format(record)
    assert "GET /uploads/abc?exp=1797000000&sig=[redacted] HTTP/1.1" in line
    assert "deadbeefcafe" not in line and "200" in line


def test_access_log_without_secrets_is_unchanged() -> None:
    record = _access_record("/garments?category=top")
    ScrubFilter().filter(record)
    assert record.args == ("127.0.0.1:5000", "GET", "/garments?category=top", "1.1", 200)


def test_dict_args_and_non_string_leaks_are_scrubbed() -> None:
    rec = logging.LogRecord("x", logging.INFO, __file__, 0, "url=%(u)s", ({"u": "https://x/a?token=s3cret"},), None)
    ScrubFilter().filter(rec)
    assert "s3cret" not in rec.getMessage()
    # bytes args can't be scrubbed in place; the record falls back to a redacted, pre-formatted message
    rec2 = logging.LogRecord("x", logging.INFO, __file__, 0, "payload %r", (b"Bearer abc.def.ghi",), None)
    ScrubFilter().filter(rec2)
    assert "abc.def.ghi" not in rec2.getMessage()
