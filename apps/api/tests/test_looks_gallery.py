"""TNC-35: looks gallery: thumbnails, season/occasion filters, detail, rename, delete, re-render."""

from fastapi.testclient import TestClient

from tests.conftest import sql


def garment(client: TestClient, season: str = "all", title: str = "Tee", category: str = "top") -> str:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": f"https://example.com/{title}.jpg"}).json()["id"]
    client.patch(f"/garments/{gid}", json={"season": season, "title": title, "category": category})
    return gid


def look(client: TestClient, name: str, gids: list[str], occasion: str | None = None, render: bool = True) -> dict:
    tids = [client.post("/try-on", json={"personPhotoId": "p", "garmentIds": gids}).json()["id"]] if render else []
    body = {"name": name, "garmentIds": gids, "tryOnResultIds": tids, "occasion": occasion}
    r = client.post("/looks", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_gallery_has_thumbnails_season_and_occasion_filters(client: TestClient) -> None:
    winter = look(client, "Winter walk", [garment(client, "winter", "Coat")], occasion="casual")
    summer = look(client, "Beach day", [garment(client, "summer", "Shorts")], occasion="travel")
    office = look(client, "Office", [garment(client, "all", "Shirt")], occasion="work", render=False)

    looks = client.get("/looks").json()
    assert [lk["name"] for lk in looks] == ["Office", "Beach day", "Winter walk"]
    by = {lk["name"]: lk for lk in looks}
    assert by["Winter walk"]["season"] == "winter" and by["Winter walk"]["thumbnailUrl"].endswith("Coat.jpg")
    assert by["Office"]["thumbnailUrl"] is None and by["Office"]["season"] == "all"

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]
    assert names("?season=winter") == ["Office", "Winter walk"]  # + all-season
    assert names("?occasion=travel") == ["Beach day"]
    assert client.get("/looks?occasion=wedding").status_code == 422
    assert {winter["id"], summer["id"], office["id"]}


def test_detail_rename_and_occasion(client: TestClient) -> None:
    lk = look(client, "Draft", [garment(client, title="Tee"), garment(client, title="Jeans", category="bottom")])
    d = client.get(f"/looks/{lk['id']}").json()
    assert [g["title"] for g in d["garments"]] == ["Tee", "Jeans"] and len(d["tryOns"]) == 1

    r = client.patch(f"/looks/{lk['id']}", json={"name": "Friday drinks", "occasion": "party"})
    assert r.status_code == 200 and (r.json()["look"]["name"], r.json()["look"]["occasion"]) == ("Friday drinks", "party")
    assert client.patch(f"/looks/{lk['id']}", json={"name": ""}).status_code == 422
    assert client.get("/looks/00000000-0000-4000-8000-00000000dead").status_code == 404


def test_rerender_with_new_pose_adds_a_render(client: TestClient) -> None:
    lk = look(client, "Pose me", [garment(client)])
    r = client.post(f"/looks/{lk['id']}/render", json={"pose": "walking"})
    assert r.status_code == 200, r.text
    renders = r.json()["tryOns"]
    assert len(renders) == 2 and renders[0]["request"]["pose"] == "walking"  # newest first
    assert client.post(f"/looks/{lk['id']}/render", json={"pose": "moonwalk"}).status_code == 422


def test_delete_removes_look_renders_and_exports_but_keeps_shared_renders(client: TestClient) -> None:
    gid = garment(client)
    a = look(client, "A", [gid])
    shared = a["tryOnResultIds"][0]
    b = client.post("/looks", json={"name": "B", "garmentIds": [gid], "tryOnResultIds": [shared]}).json()
    only_a = client.post(f"/looks/{a['id']}/render", json={"pose": "sitting"}).json()["tryOns"][0]["id"]
    sql(f"INSERT INTO look_exports (saved_look_id, version, status) VALUES ('{a['id']}', 1, 'ready')")

    assert client.delete(f"/looks/{a['id']}").status_code == 204
    assert sql(f"SELECT count(*) FROM saved_looks WHERE id = '{a['id']}'") == [(0,)]
    assert sql("SELECT count(*) FROM look_exports") == [(0,)]
    assert sql(f"SELECT count(*) FROM try_on_results WHERE id = '{only_a}'") == [(0,)]  # orphaned render removed
    assert sql(f"SELECT count(*) FROM try_on_results WHERE id = '{shared}'") == [(1,)]  # still used by B
    assert client.get(f"/looks/{b['id']}").status_code == 200
    assert client.delete(f"/looks/{a['id']}").status_code == 404


def test_search_looks_by_name(client: TestClient) -> None:
    g = [garment(client, title="Tee")]
    look(client, "Beach day", g, occasion="travel")
    look(client, "Beach party", g, occasion="party")
    look(client, "100%_wild", g)

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]
    assert names("?q=BEACH") == ["Beach party", "Beach day"]
    assert names("?q=beach%20party") == ["Beach party"]  # every word must match
    assert names("?q=beach&occasion=travel") == ["Beach day"]  # combines with filters
    assert names("?q=%25") == ["100%_wild"]  # LIKE wildcards are literal
    assert names("?q=nothing") == []
    assert client.get("/looks?q=" + "x" * 61).status_code == 422


def test_sort_looks(client: TestClient) -> None:
    g = [garment(client, title="Tee")]
    look(client, "banana day", g, occasion="travel")
    look(client, "Apple walk", g, occasion="travel")
    look(client, "Cherry", g)

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]
    assert names("") == names("?sort=newest") == ["Cherry", "Apple walk", "banana day"]
    assert names("?sort=oldest") == ["banana day", "Apple walk", "Cherry"]
    assert names("?sort=name") == ["Apple walk", "banana day", "Cherry"]  # case-insensitive
    assert names("?sort=name&occasion=travel") == ["Apple walk", "banana day"]  # composes with filters
    assert names("?sort=oldest&q=a") == ["banana day", "Apple walk"]
    assert client.get("/looks?sort=bogus").status_code == 422
