"""TNC-31: one-tap "try this with my outfit" from a suggestion."""

from fastapi.testclient import TestClient


def anchor(client: TestClient, category: str = "top") -> str:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/a.jpg"}).json()["id"]
    assert client.patch(f"/garments/{gid}", json={"category": category}).status_code == 200
    return gid


def item(kind: str, **extra: object) -> dict:
    base = {
        "kind": kind, "title": "Straight-leg dark denim", "reason": "Neutral.", "season": "all",
        "colors": ["indigo"], "links": [{"label": "Search", "url": "https://www.google.com/search?q=jeans"}],
    }
    return {**base, **extra}


def post(client: TestClient, ids: list[str], suggestion: dict):  # type: ignore[no-untyped-def]
    return client.post("/suggestions/try-on", json={"garmentIds": ids, "suggestion": suggestion})


def test_suggested_bottom_is_ingested_and_rendered_with_the_anchor(client: TestClient) -> None:
    top = anchor(client)
    r = post(client, [top], item("bottom"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["garment"]["category"] == "bottom" and body["garment"]["title"] == "Straight-leg dark denim"
    assert body["result"]["request"]["garmentIds"] == [body["garment"]["id"], top]  # bottom first, then top
    assert body["garment"]["id"] in {g["id"] for g in client.get("/garments").json()}  # added to the wardrobe


def test_shoes_work(client: TestClient) -> None:
    r = post(client, [anchor(client)], item("shoes", title="White sneakers", colors=["white"]))
    assert r.status_code == 200 and r.json()["garment"]["category"] == "shoes"


def test_accessories_and_hairstyles_are_not_supported_yet(client: TestClient) -> None:
    top = anchor(client)
    for kind in ("accessory", "hairstyle", "full-outfit"):
        assert post(client, [top], item(kind)).status_code == 422


def test_same_layer_is_rejected_without_storing_a_garment(client: TestClient) -> None:
    top = anchor(client)
    before = len(client.get("/garments").json())
    r = post(client, [top], item("top"))
    assert r.status_code == 422 and "one garment per layer" in r.text
    assert len(client.get("/garments").json()) == before


def test_unknown_anchor_is_404(client: TestClient) -> None:
    assert post(client, ["00000000-0000-4000-8000-00000000dead"], item("bottom")).status_code == 404


def test_requires_photo_consent(client: TestClient) -> None:
    top = anchor(client)
    client.delete("/me/photo-consent")
    assert post(client, [top], item("bottom")).status_code == 403
