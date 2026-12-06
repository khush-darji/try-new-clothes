"""TNC-36: share a look via a revocable, unguessable private link."""

from fastapi.testclient import TestClient

from tests.test_looks_gallery import garment, look


def _shared_look(client: TestClient) -> dict:
    gid = garment(client, "winter", "Coat")
    client.patch(f"/garments/{gid}", json={"title": "Wool coat"})
    return look(client, "Winter walk", [gid], occasion="casual")


def test_sharing_is_off_by_default(client: TestClient) -> None:
    lk = _shared_look(client)
    assert client.get(f"/looks/{lk['id']}/share").json() == {"enabled": False, "token": None, "path": None}


def test_share_link_shows_render_and_items_only_and_can_be_revoked(client: TestClient) -> None:
    lk = _shared_look(client)
    state = client.post(f"/looks/{lk['id']}/share").json()
    assert state["enabled"] and len(state["token"]) >= 30 and state["path"] == f"/s/{state['token']}"
    # Idempotent: the same link comes back.
    assert client.post(f"/looks/{lk['id']}/share").json()["token"] == state["token"]

    public = client.get(f"/shared/{state['token']}")
    assert public.status_code == 200
    body = public.json()
    assert body["name"] == "Winter walk" and body["imageUrl"].endswith("Coat.jpg")
    assert [i["title"] for i in body["items"]] == ["Wool coat"]
    # Nothing else leaks: no ids, no user, no garment photos, no other renders.
    assert set(body) == {"name", "occasion", "season", "imageUrl", "items"}
    assert set(body["items"][0]) == {"title", "category", "brand", "price", "productUrl"}

    revoked = client.delete(f"/looks/{lk['id']}/share").json()
    assert revoked["enabled"] is False
    assert client.get(f"/shared/{state['token']}").status_code == 404
    # A new link has a new token; the old one stays dead.
    new = client.post(f"/looks/{lk['id']}/share").json()
    assert new["token"] != state["token"]
    assert client.get(f"/shared/{state['token']}").status_code == 404
    assert client.get(f"/shared/{new['token']}").status_code == 200


def test_unknown_token_and_unknown_look(client: TestClient) -> None:
    assert client.get("/shared/nope").status_code == 404
    assert client.post("/looks/00000000-0000-4000-8000-00000000dead/share").status_code == 404


def test_deleting_a_look_kills_its_link(client: TestClient) -> None:
    lk = _shared_look(client)
    token = client.post(f"/looks/{lk['id']}/share").json()["token"]
    client.delete(f"/looks/{lk['id']}")
    assert client.get(f"/shared/{token}").status_code == 404
