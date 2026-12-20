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

    def names(q: str) -> list[str]:
        return [lk["name"] for lk in client.get(f"/looks{q}").json()]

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

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]  # noqa: E731
    assert names("?q=BEACH") == ["Beach party", "Beach day"]
    assert names("?q=beach%20party") == ["Beach party"]  # every word must match
    assert names("?q=beach&occasion=travel") == ["Beach day"]  # combines with filters
    assert names("?q=%25") == ["100%_wild"]  # LIKE wildcards are literal
    assert names("?q=nothing") == []
    assert client.get("/looks?q=" + "x" * 61).status_code == 422


def test_search_looks_by_note(client: TestClient) -> None:
    """TNC-77: search also matches the private note; the note is never exposed on the shared link."""
    g = [garment(client, title="Tee")]
    a = look(client, "Office", g)
    look(client, "Beach", g)
    client.patch(f"/looks/{a['id']}", json={"note": "Wear with WHITE sneakers"})

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]  # noqa: E731
    assert names("?q=sneakers") == ["Office"]
    assert names("?q=office%20white") == ["Office"]  # name word + note word
    assert names("?q=beach%20white") == []
    assert names("?q=sneakers&favourite=true") == []
    token = client.post(f"/looks/{a['id']}/share").json()["token"]
    assert "sneakers" not in client.get(f"/shared/{token}").text


def test_sort_looks(client: TestClient) -> None:
    g = [garment(client, title="Tee")]
    look(client, "banana day", g, occasion="travel")
    look(client, "Apple walk", g, occasion="travel")
    look(client, "Cherry", g)

    names = lambda q: [lk["name"] for lk in client.get(f"/looks{q}").json()]  # noqa: E731
    assert names("") == names("?sort=newest") == ["Cherry", "Apple walk", "banana day"]
    assert names("?sort=oldest") == ["banana day", "Apple walk", "Cherry"]
    assert names("?sort=name") == ["Apple walk", "banana day", "Cherry"]  # case-insensitive
    assert names("?sort=name&occasion=travel") == ["Apple walk", "banana day"]  # composes with filters
    assert names("?sort=oldest&q=a") == ["banana day", "Apple walk"]
    assert client.get("/looks?sort=bogus").status_code == 422


def test_duplicate_look(client: TestClient) -> None:
    gid = garment(client)
    a = look(client, "Office", [gid], occasion="work")
    client.post(f"/looks/{a['id']}/share")
    sql(f"INSERT INTO look_exports (saved_look_id, version, status) VALUES ('{a['id']}', 1, 'ready')")

    r = client.post(f"/looks/{a['id']}/duplicate")
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["id"] != a["id"] and c["name"] == "Office (copy)" and c["occasion"] == "work"
    assert c["garmentIds"] == a["garmentIds"] and c["tryOnResultIds"] == a["tryOnResultIds"]
    assert client.get(f"/looks/{c['id']}/share").json()["enabled"] is False  # copy is private
    assert sql(f"SELECT count(*) FROM look_exports WHERE saved_look_id = '{c['id']}'") == [(0,)]
    assert client.get(f"/looks/{a['id']}/share").json()["enabled"] is True  # original untouched

    # Deleting the copy keeps the renders the original still uses.
    assert client.delete(f"/looks/{c['id']}").status_code == 204
    assert client.get(f"/looks/{a['id']}").json()["tryOns"]
    assert client.post("/looks/not-a-look/duplicate").status_code == 404


def test_favourite_look(client: TestClient) -> None:
    """TNC-75: star a look, filter the gallery to favourites; a copy starts unstarred."""
    gid = garment(client)
    a = look(client, "Office", [gid])
    b = look(client, "Beach", [gid])
    assert a["favourite"] is False
    r = client.patch(f"/looks/{a['id']}", json={"favourite": True})
    assert r.status_code == 200 and r.json()["look"]["favourite"] is True
    # Renaming without the flag keeps it.
    assert client.patch(f"/looks/{a['id']}", json={"name": "Office 2"}).json()["look"]["favourite"] is True
    favs = client.get("/looks?favourite=true").json()
    assert [x["id"] for x in favs] == [a["id"]]
    assert {x["id"] for x in client.get("/looks").json()} == {a["id"], b["id"]}
    assert {x["id"] for x in client.get("/looks?favourite=false").json()} == {a["id"], b["id"]}
    assert client.post(f"/looks/{a['id']}/duplicate").json()["favourite"] is False
    assert client.patch(f"/looks/{a['id']}", json={"favourite": False}).json()["look"]["favourite"] is False
    assert client.get("/looks?favourite=true").json() == []
    assert client.patch("/looks/not-a-look", json={"favourite": True}).status_code == 404


def test_duplicate_look_name_stays_within_limit(client: TestClient) -> None:
    a = look(client, "x" * 200, [garment(client)], render=False)
    c = client.post(f"/looks/{a['id']}/duplicate").json()
    assert len(c["name"]) == 200 and c["name"].endswith(" (copy)")


def test_look_note(client: TestClient) -> None:
    """TNC-76: private note: set, keep on rename, copy on duplicate, clear, validate, never shared."""
    a = look(client, "Office", [garment(client)])
    assert a["note"] is None
    r = client.patch(f"/looks/{a['id']}", json={"note": "  wear with white sneakers  "})
    assert r.status_code == 200 and r.json()["look"]["note"] == "wear with white sneakers"
    assert client.patch(f"/looks/{a['id']}", json={"name": "Office 2"}).json()["look"]["note"] == "wear with white sneakers"
    assert client.get("/looks").json()[0]["note"] == "wear with white sneakers"
    assert client.post(f"/looks/{a['id']}/duplicate").json()["note"] == "wear with white sneakers"
    assert client.patch(f"/looks/{a['id']}", json={"note": "x" * 501}).status_code == 422
    token = client.post(f"/looks/{a['id']}/share").json()["token"]
    assert "note" not in client.get(f"/shared/{token}").json()
    assert "sneakers" not in client.get(f"/shared/{token}").text
    assert client.patch(f"/looks/{a['id']}", json={"note": ""}).json()["look"]["note"] is None
    assert client.patch("/looks/not-a-look", json={"note": "x"}).status_code == 404


def test_looks_summary(client: TestClient) -> None:
    assert client.get("/looks/summary").json() == {"total": 0, "favourites": 0, "bySeason": {}, "byOccasion": {}}
    a = look(client, "Winter walk", [garment(client, "winter", "Coat")])
    look(client, "Beach day", [garment(client, "summer", "Shorts")])
    look(client, "Office", [garment(client, "all", "Shirt")], render=False)
    client.patch(f"/looks/{a['id']}", json={"favourite": True})
    assert client.get("/looks/summary").json() == {
        "total": 3,
        "favourites": 1,
        "bySeason": {"winter": 1, "summer": 1, "all": 1},
        "byOccasion": {},
    }
    client.delete(f"/looks/{a['id']}")
    assert client.get("/looks/summary").json() == {"total": 2, "favourites": 0, "bySeason": {"summer": 1, "all": 1}, "byOccasion": {}}


def test_looks_summary_by_occasion(client: TestClient) -> None:
    """TNC-79: per-occasion counts; looks without an occasion are not counted."""
    a = look(client, "Desk", [garment(client, "all", "Shirt")], occasion="work")
    look(client, "Meeting", [garment(client, "all", "Blazer")], occasion="work")
    look(client, "Gig", [garment(client, "all", "Jacket")], occasion="party")
    look(client, "Plain", [garment(client, "all", "Tee")])
    s = client.get("/looks/summary").json()
    assert s["total"] == 4 and s["byOccasion"] == {"work": 2, "party": 1}
    client.delete(f"/looks/{a['id']}")
    assert client.get("/looks/summary").json()["byOccasion"] == {"work": 1, "party": 1}
