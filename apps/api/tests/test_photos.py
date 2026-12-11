"""TNC-12: upload and manage my photos."""

from fastapi.testclient import TestClient

from app import deps
from app.main import app
from app.services import tryon
from tests.test_uploads import png


def add(client: TestClient, size: tuple[int, int] = (300, 400), color: tuple[int, int, int] = (10, 20, 30)):  # type: ignore[no-untyped-def]
    return client.post("/photos", content=png(color, size), headers={"content-type": "image/png"})


def test_first_photo_is_default_and_default_can_change(client: TestClient) -> None:
    a = add(client)
    assert a.status_code == 201 and a.json()["isDefault"] is True
    b = add(client, color=(90, 0, 0)).json()
    assert b["isDefault"] is False
    listed = client.get("/photos").json()
    assert [p["id"] for p in listed] == [b["id"], a.json()["id"]]  # newest first

    assert client.post(f"/photos/{b['id']}/default").json()["isDefault"] is True
    by_id = {p["id"]: p["isDefault"] for p in client.get("/photos").json()}
    assert by_id == {a.json()["id"]: False, b["id"]: True}  # exactly one default


def test_photo_image_is_served_by_its_link(client: TestClient) -> None:
    original = png((1, 2, 3), (300, 300))
    p = client.post("/photos", content=original, headers={"content-type": "image/png"}).json()
    got = TestClient(app).get(p["imageUrl"].replace("http://localhost:8000", ""))
    assert got.status_code == 200 and got.content == original and got.headers["content-type"] == "image/png"
    assert client.get("/photos/not-a-uuid/image").status_code == 404


def test_rejects_small_or_non_photos(client: TestClient) -> None:
    assert add(client, size=(100, 100)).status_code == 422  # too small for try-on
    assert client.post("/photos", content=b"nope", headers={"content-type": "image/png"}).status_code == 422
    assert client.post("/photos", content=png(), headers={"content-type": "application/pdf"}).status_code == 415
    assert client.get("/photos").json() == []


def test_delete_removes_bytes_and_promotes_next_default(client: TestClient) -> None:
    a = add(client).json()
    b = add(client, color=(9, 9, 9)).json()
    assert client.delete(f"/photos/{a['id']}").status_code == 204  # the default
    assert [(p["id"], p["isDefault"]) for p in client.get("/photos").json()] == [(b["id"], True)]
    assert client.delete(f"/photos/{a['id']}").status_code == 404
    assert client.delete(f"/photos/{b['id']}").status_code == 204
    assert client.get("/photos").json() == []


def test_photos_are_private_to_their_owner(client: TestClient) -> None:
    p = add(client).json()
    other = "00000000-0000-4000-8000-000000000002"
    app.dependency_overrides[deps.current_user_id] = lambda: __import__("uuid").UUID(other)
    try:
        assert client.get("/photos").json() == []
        assert client.post(f"/photos/{p['id']}/default").status_code == 404
        assert client.delete(f"/photos/{p['id']}").status_code == 404
    finally:
        app.dependency_overrides.pop(deps.current_user_id, None)
    assert len(client.get("/photos").json()) == 1


def test_try_on_uses_the_default_photo(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    seen: list[str] = []

    class Spy:
        async def render(self, person_url, garments, req):  # type: ignore[no-untyped-def]
            seen.append(person_url)
            return garments[0].imageUrl

    monkeypatch.setattr(tryon, "get_provider", lambda settings: Spy())
    client.post("/me/photo-consent")
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]

    assert client.post("/try-on", json={"personPhotoId": "default", "garmentIds": [gid]}).status_code == 200
    assert seen[-1] == "https://example.com/t.jpg"  # no photo yet: the garment photo stands in

    a = add(client).json()
    b = add(client, color=(7, 7, 7)).json()
    client.post("/try-on", json={"personPhotoId": "default", "garmentIds": [gid]})
    assert seen[-1].split("?")[0] == a["imageUrl"].split("?")[0]  # default
    client.post("/try-on", json={"personPhotoId": b["id"], "garmentIds": [gid]})
    assert seen[-1].split("?")[0] == b["imageUrl"].split("?")[0]  # explicit choice
