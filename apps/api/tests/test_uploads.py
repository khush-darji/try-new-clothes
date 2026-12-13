"""TNC-15: add a garment by uploading a photo."""

import io

from fastapi.testclient import TestClient
from PIL import Image

from app import deps
from app.main import app
from tests.conftest import sql


def png(color: tuple[int, int, int] = (200, 30, 30), size: tuple[int, int] = (120, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def upload(client: TestClient, data: bytes, content_type: str = "image/png"):  # type: ignore[no-untyped-def]
    return client.post("/uploads", content=data, headers={"content-type": content_type})


def test_upload_then_add_garment_detects_colour(client: TestClient) -> None:
    res = upload(client, png())
    assert res.status_code == 201
    up = res.json()
    assert up["imageUrl"].split("?")[0].endswith(f"/uploads/{up['id']}")

    garment = client.post("/garments", json={"kind": "upload", "uploadId": up["id"]})
    assert garment.status_code == 200
    g = garment.json()
    assert g["imageUrl"].split("?")[0] == up["imageUrl"].split("?")[0]
    assert g["colors"] and g["colors"][0] == "red"  # colour detected from the uploaded bytes
    assert [x["id"] for x in client.get("/garments").json()] == [g["id"]]


def test_uploaded_image_is_served_to_link_holders(client: TestClient) -> None:
    original = png((10, 10, 200))
    up = upload(client, original).json()
    path = up["imageUrl"].replace("http://localhost:8000", "")
    got = TestClient(app).get(path)  # <img> tags carry no token, the signature is the credential
    assert got.status_code == 200 and got.headers["content-type"] == "image/png" and got.content == original
    assert client.get("/uploads/not-a-uuid").status_code == 404
    assert client.get("/uploads/00000000-0000-4000-8000-0000000000ff").status_code == 404


def test_rejects_bad_uploads(client: TestClient) -> None:
    assert upload(client, b"").status_code == 422
    assert upload(client, b"GIF89a not an image", "image/png").status_code == 422
    assert upload(client, png(), "application/pdf").status_code == 415
    assert upload(client, png(size=(30, 30))).status_code == 422  # too small
    gif = io.BytesIO()
    Image.new("RGB", (100, 100)).save(gif, "GIF")
    assert upload(client, gif.getvalue(), "image/png").status_code == 415  # real format wins over header
    assert upload(client, b"0" * (8 * 1024 * 1024 + 1)).status_code == 413
    assert sql("SELECT count(*) FROM uploads") == [(0,)]


def test_garment_source_needs_exactly_one_image(client: TestClient) -> None:
    assert client.post("/garments", json={"kind": "upload"}).status_code == 422
    both = {"kind": "upload", "uploadId": "x", "imageUrl": "https://example.com/t.jpg"}
    assert client.post("/garments", json=both).status_code == 422
    assert client.post("/garments", json={"kind": "upload", "uploadId": "nope"}).status_code == 404


def test_uploads_are_private_to_their_owner(client: TestClient) -> None:
    up_id = upload(client, png()).json()["id"]
    other = "00000000-0000-4000-8000-0000000000aa"
    sql(f"INSERT INTO users (id, email) VALUES ('{other}', 'other@example.com')")
    app.dependency_overrides[deps.current_user_id] = lambda: __import__("uuid").UUID(other)
    try:
        r = TestClient(app).post("/garments", json={"kind": "upload", "uploadId": up_id})
        assert r.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_upload_is_deleted_with_the_account(client: TestClient) -> None:
    upload(client, png())
    assert sql("SELECT count(*) FROM uploads") == [(1,)]
    assert client.delete("/me").status_code == 204
    assert sql("SELECT count(*) FROM uploads") == [(0,)]


def _chunks(total: int, size: int = 1024 * 1024):  # type: ignore[no-untyped-def]
    sent = 0
    while sent < total:
        n = min(size, total - sent)
        sent += n
        yield b"\0" * n


def test_chunked_upload_over_limit_is_rejected_for_uploads_and_photos(client: TestClient) -> None:
    from app.services.uploads import MAX_UPLOAD_BYTES

    for path in ("/uploads", "/photos"):
        # A generator body is sent with Transfer-Encoding: chunked and no Content-Length.
        r = client.post(path, content=_chunks(MAX_UPLOAD_BYTES + 1024 * 1024), headers={"content-type": "image/png"})
        assert r.status_code == 413, path


def test_chunked_upload_within_limit_still_works(client: TestClient) -> None:
    data = png((5, 6, 7), (300, 400))
    for path in ("/uploads", "/photos"):
        r = client.post(path, content=iter([data[:100], data[100:]]), headers={"content-type": "image/png"})
        assert r.status_code == 201, path
