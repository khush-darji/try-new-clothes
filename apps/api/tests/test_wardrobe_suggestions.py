"""TNC-33: wardrobe-aware suggestions ("You own this", "Only my wardrobe")."""

from fastapi.testclient import TestClient


def add(client: TestClient, title: str, category: str, season: str = "all") -> str:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": f"https://example.com/{title}.jpg"}).json()["id"]
    r = client.patch(f"/garments/{gid}", json={"category": category, "title": title, "season": season})
    assert r.status_code == 200, r.text
    return gid


def suggest(client: TestClient, gid: str, mode: str | None = None) -> list[dict]:
    body = {"garmentId": gid} if mode is None else {"garmentId": gid, "mode": mode}
    r = client.post("/suggestions", json=body)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_default_mode_ignores_the_wardrobe(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    add(client, "My blue jeans", "bottom")
    items = suggest(client, top)
    assert all(i["ownedGarmentId"] is None for i in items)
    assert "Straight-leg dark denim" in [i["title"] for i in items]


def test_wardrobe_first_marks_owned_pieces_and_keeps_shop_ideas(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    jeans = add(client, "My blue jeans", "bottom")
    items = suggest(client, top, "mixed")
    owned = [i for i in items if i["ownedGarmentId"]]
    assert [(i["title"], i["ownedGarmentId"], i["kind"]) for i in owned] == [("My blue jeans", jeans, "bottom")]
    assert owned[0]["reason"].startswith("You own this") and owned[0]["links"] == []
    assert any(i["kind"] == "shoes" and i["links"] for i in items)  # nothing owned there: still a shop idea


def test_only_my_wardrobe_drops_everything_to_buy(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    add(client, "My blue jeans", "bottom")
    add(client, "My boots", "shoes")
    items = suggest(client, top, "wardrobe")
    assert {i["kind"] for i in items} == {"bottom", "shoes", "hairstyle"}
    assert all(i["ownedGarmentId"] or i["kind"] == "hairstyle" for i in items)


def test_only_my_wardrobe_with_nothing_owned_keeps_just_the_hairstyle(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    assert {i["kind"] for i in suggest(client, top, "wardrobe")} == {"hairstyle"}


def test_the_anchor_garment_is_never_suggested_back(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    assert not [i for i in suggest(client, top, "mixed") if i["ownedGarmentId"] == top]


def test_season_is_respected(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    add(client, "Winter parka", "outerwear", "winter")
    items = {i["title"]: i for i in suggest(client, top, "mixed")}
    assert items["Winter parka"]["season"] == "winter"  # replaces the winter overcoat, not the summer slot
    assert "Wool overcoat" not in items


def test_unknown_mode_is_rejected(client: TestClient) -> None:
    top = add(client, "Anchor tee", "top")
    assert client.post("/suggestions", json={"garmentId": top, "mode": "bogus"}).status_code == 422


def test_try_on_with_an_owned_piece_reuses_it(client: TestClient) -> None:
    client.post("/me/photo-consent")
    top = add(client, "Anchor tee", "top")
    jeans = add(client, "My blue jeans", "bottom")
    before = len(client.get("/garments").json())
    owned = next(i for i in suggest(client, top, "mixed") if i["ownedGarmentId"])
    r = client.post("/suggestions/try-on", json={"garmentIds": [top], "suggestion": owned})
    assert r.status_code == 200, r.text
    assert r.json()["garment"]["id"] == jeans
    assert r.json()["result"]["request"]["garmentIds"] == [jeans, top]
    assert len(client.get("/garments").json()) == before  # no duplicate garment


def test_owned_piece_already_in_the_outfit_is_rejected(client: TestClient) -> None:
    client.post("/me/photo-consent")
    top = add(client, "Anchor tee", "top")
    jeans = add(client, "My blue jeans", "bottom")
    owned = next(i for i in suggest(client, top, "mixed") if i["ownedGarmentId"])
    assert client.post("/suggestions/try-on", json={"garmentIds": [top, jeans], "suggestion": owned}).status_code == 422
