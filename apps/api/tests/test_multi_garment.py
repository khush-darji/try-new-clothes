"""TNC-22: multi-garment try-on: up to 3 pieces, layered bottom -> top -> outerwear."""

from fastapi.testclient import TestClient


def piece(client: TestClient, category: str, name: str) -> str:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": f"https://example.com/{name}.jpg"}).json()["id"]
    assert client.patch(f"/garments/{gid}", json={"category": category, "title": name}).status_code == 200
    return gid


def try_on(client: TestClient, ids: list[str]):  # type: ignore[no-untyped-def]
    return client.post("/try-on", json={"personPhotoId": "p", "garmentIds": ids})


def test_three_pieces_are_layered_bottom_top_outerwear(client: TestClient) -> None:
    jacket, tee, jeans = piece(client, "outerwear", "jacket"), piece(client, "top", "tee"), piece(client, "bottom", "jeans")
    r = try_on(client, [jacket, tee, jeans])
    assert r.status_code == 200, r.text
    assert r.json()["request"]["garmentIds"] == [jeans, tee, jacket]


def test_more_than_three_is_rejected(client: TestClient) -> None:
    ids = [piece(client, c, c) for c in ("bottom", "top", "outerwear", "shoes")]
    assert try_on(client, ids).status_code == 422


def test_two_pieces_for_one_layer_are_rejected(client: TestClient) -> None:
    r = try_on(client, [piece(client, "top", "a"), piece(client, "top", "b")])
    assert r.status_code == 422 and "one garment per layer" in r.text


def test_single_garment_still_works_and_unknown_id_is_404(client: TestClient) -> None:
    assert try_on(client, [piece(client, "top", "solo")]).status_code == 200
    assert try_on(client, [piece(client, "top", "x"), "00000000-0000-4000-8000-00000000dead"]).status_code == 404
