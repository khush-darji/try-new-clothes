from fastapi.testclient import TestClient

from tests.conftest import sql

TEE = {"kind": "upload", "imageUrl": "https://example.com/tee.jpg"}


def _garment(client: TestClient, url: str = TEE["imageUrl"]) -> str:
    r = client.post("/garments", json={"kind": "upload", "imageUrl": url})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_garment_is_persisted(client: TestClient) -> None:
    gid = _garment(client)
    assert sql(f"SELECT image_url, category FROM garments WHERE id = '{gid}'") == [
        ("https://example.com/tee.jpg", "top")
    ]


def test_try_on_and_suggest_with_mock_providers(client: TestClient) -> None:
    gid = _garment(client)

    r = client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": [gid], "pose": "walking"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["identityScore"] >= 0.85
    assert sql(f"SELECT pose, makeup FROM try_on_results WHERE id = '{body['id']}'") == [("walking", "none")]
    assert sql(f"SELECT garment_id::text FROM try_on_result_garments WHERE try_on_result_id = '{body['id']}'") == [
        (gid,)
    ]

    s = client.post("/suggestions", json={"garmentId": gid})
    assert s.status_code == 200
    kinds = {i["kind"] for i in s.json()["items"]}
    assert {"bottom", "shoes", "hairstyle"} <= kinds


def test_suggestions_cover_every_section_with_hairstyle_reference(client: TestClient) -> None:
    """TNC-30: summer/winter pieces, accessories, and a hairstyle with a reference image."""
    items = client.post("/suggestions", json={"garmentId": _garment(client)}).json()["items"]
    assert {i["season"] for i in items if i["kind"] in ("top", "outerwear")} == {"summer", "winter"}
    assert any(i["kind"] == "accessory" for i in items)
    hair = next(i for i in items if i["kind"] == "hairstyle")
    assert hair["referenceImageUrl"].startswith("data:image/svg+xml")
    assert hair["links"] and all(i["referenceImageUrl"] is None for i in items if i["kind"] != "hairstyle")


def test_try_on_unknown_garment_is_404(client: TestClient) -> None:
    r = client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": ["00000000-0000-4000-8000-00000000dead"]})
    assert r.status_code == 404
    assert client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": ["not-a-uuid"]}).status_code == 404


def test_save_and_list_looks(client: TestClient) -> None:
    top, bottom = _garment(client), _garment(client, "https://example.com/jeans.jpg")
    client.patch(f"/garments/{bottom}", json={"category": "bottom"})
    tid = client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": [top, bottom]}).json()["id"]
    suggestion = {"kind": "shoes", "title": "White sneakers", "reason": "Clean.", "season": "all",
                  "colors": ["white"], "links": []}

    r = client.post("/looks", json={"name": "Summer casual", "garmentIds": [top, bottom],
                                    "tryOnResultIds": [tid], "suggestions": [suggestion]})
    assert r.status_code == 200, r.text
    look = r.json()
    assert look["garmentIds"] == [top, bottom]  # order preserved
    assert look["tryOnResultIds"] == [tid]
    assert look["suggestions"][0]["title"] == "White sneakers"

    listed = client.get("/looks").json()
    assert [lk["name"] for lk in listed] == ["Summer casual"]
    assert sql("SELECT count(*) FROM saved_look_garments") == [(2,)]


def test_look_with_unknown_garment_is_404(client: TestClient) -> None:
    r = client.post("/looks", json={"name": "x", "garmentIds": ["00000000-0000-4000-8000-00000000dead"],
                                    "tryOnResultIds": []})
    assert r.status_code == 404
    assert sql("SELECT count(*) FROM saved_looks") == [(0,)]


def test_deleting_user_removes_all_their_data(client: TestClient) -> None:
    """Privacy: delete account must delete everything (FK cascades)."""
    gid = _garment(client)
    tid = client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": [gid]}).json()["id"]
    client.post("/looks", json={"name": "L", "garmentIds": [gid], "tryOnResultIds": [tid]})

    sql("DELETE FROM users")
    for table in ("garments", "try_on_results", "try_on_result_garments", "saved_looks", "saved_look_garments"):
        assert sql(f"SELECT count(*) FROM {table}") == [(0,)], table


def test_db_constraints_reject_invalid_values() -> None:
    import pytest
    from sqlalchemy.exc import IntegrityError

    sql("INSERT INTO users (id) VALUES ('00000000-0000-4000-8000-000000000002')")
    with pytest.raises(IntegrityError):
        sql("INSERT INTO garments (user_id, category, image_url) "
            "VALUES ('00000000-0000-4000-8000-000000000002', 'hat', 'x')")
