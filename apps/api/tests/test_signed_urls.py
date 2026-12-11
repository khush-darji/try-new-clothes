"""Photo URLs are short-lived and signed (TNC-58)."""

import time

from fastapi.testclient import TestClient

from app import signing
from app.config import get_settings
from app.log_scrub import scrub
from app.main import app
from tests.test_uploads import png

PUBLIC = "http://localhost:8000"


def _path(url: str) -> str:
    return url.replace(PUBLIC, "")


def _upload(client: TestClient) -> dict:
    return client.post("/uploads", content=png(), headers={"content-type": "image/png"}).json()


def test_valid_signature_serves_with_private_headers(client: TestClient) -> None:
    up = _upload(client)
    got = TestClient(app).get(_path(up["imageUrl"]))
    assert got.status_code == 200
    assert got.headers["referrer-policy"] == "no-referrer"
    assert got.headers["x-content-type-options"] == "nosniff"
    assert got.headers["cache-control"].startswith("private, max-age=")


def test_bare_uuid_url_no_longer_works(client: TestClient) -> None:
    up = _upload(client)
    assert TestClient(app).get(f"/uploads/{up['id']}").status_code == 403


def test_tampered_or_expired_signature_is_refused(client: TestClient) -> None:
    up = _upload(client)
    path = _path(up["imageUrl"])
    base, query = path.split("?")
    exp, sig = (kv.split("=")[1] for kv in query.split("&"))
    anon = TestClient(app)
    assert anon.get(f"{base}?exp={int(exp) + 3600}&sig={sig}").status_code == 403  # extended
    assert anon.get(f"{base}?exp={exp}&sig={'0' * len(sig)}").status_code == 403  # forged
    past = signing.sign_url(f"{PUBLIC}/uploads/{up['id']}", "00000000-0000-4000-8000-000000000001", now=time.time() - 3600)
    assert anon.get(_path(past)).status_code == 403  # expired


def test_other_users_signature_is_refused(client: TestClient) -> None:
    up = _upload(client)
    forged = signing.sign_url(f"{PUBLIC}/uploads/{up['id']}", "00000000-0000-4000-8000-0000000000aa")
    assert TestClient(app).get(_path(forged)).status_code == 403


def test_photos_are_signed_and_refreshed_on_every_list(client: TestClient) -> None:
    p = client.post("/photos", content=png(size=(300, 300)), headers={"content-type": "image/png"}).json()
    assert "sig=" in p["imageUrl"]
    listed = client.get("/photos").json()[0]["imageUrl"]
    assert TestClient(app).get(_path(listed)).status_code == 200
    assert TestClient(app).get(f"/photos/{p['id']}/image").status_code == 403


def test_garment_photos_resolve_to_signed_urls_and_external_urls_pass_through(client: TestClient) -> None:
    up = _upload(client)
    g = client.post("/garments", json={"kind": "upload", "uploadId": up["id"]}).json()
    assert "sig=" in g["imageUrl"]
    assert TestClient(app).get(_path(g["imageUrl"])).status_code == 200
    ext = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()
    assert ext["imageUrl"] == "https://example.com/t.jpg"


def test_signatures_are_not_stored_or_logged(client: TestClient) -> None:
    up = _upload(client)
    assert signing.bare(up["imageUrl"]) == f"{PUBLIC}/uploads/{up['id']}"
    scrubbed = scrub(f"GET {up['imageUrl']} 200")
    assert "sig=[redacted]" in scrubbed and up["imageUrl"].split("sig=")[1] not in scrubbed
    assert get_settings().url_signing_secret
