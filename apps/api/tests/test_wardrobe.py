"""TNC-18: category/season/colour detection and the wardrobe API."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.services import classify, ingest


def png(fg: tuple[int, int, int], bg: tuple[int, int, int] = (239, 233, 225), stripe: tuple[int, int, int] | None = None) -> bytes:
    """A garment-like image: a centred block of `fg` on a `bg` background, optional stripe."""
    img = Image.new("RGB", (120, 120), bg)
    for x in range(30, 90):
        for y in range(20, 110):
            img.putpixel((x, y), stripe if stripe and 55 <= y < 75 else fg)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("title", "category", "season"),
    [
        ("Classic White Tee", "top", "all"),
        ("Linen Short-Sleeve Shirt", "top", "summer"),
        ("Slim Fit Jeans", "bottom", "all"),
        ("Denim Shorts", "bottom", "summer"),
        ("Wool Blend Overcoat", "outerwear", "winter"),
        ("Shirt Dress in Poplin", "dress", "all"),
        ("Chunky Leather Boots", "shoes", "winter"),
        ("Canvas Sneakers", "shoes", "all"),
        ("Leather Belt", "accessory", "all"),
        ("Cable Knit Sweater", "top", "winter"),
        ("Mystery item", None, "all"),
    ],
)
def test_category_and_season_from_title(title: str, category: str | None, season: str) -> None:
    assert classify.detect_category(title) == category
    assert classify.detect_season(title, category) == season


def test_dominant_colours_ignore_the_background() -> None:
    assert classify.detect_colors(png((25, 35, 80))) == ["navy"]
    two = classify.detect_colors(png((245, 245, 245), stripe=(200, 30, 40)))
    assert two == ["white", "red"]


def test_unreadable_image_gives_no_colours() -> None:
    assert classify.detect_colors(b"not an image") == []


def test_colours_from_title_fallback() -> None:
    assert classify.colors_from_title("Light Blue Oxford Shirt") == ["light blue"]
    assert classify.colors_from_title("Black and white striped tee") == ["black", "white"]


# ---------- API ----------

def add(client: TestClient, monkeypatch: pytest.MonkeyPatch, title: str, image: bytes | None = None) -> dict:
    """Create a garment through the API; the title is applied like a parsed product page would."""
    original = ingest._from_source

    async def from_source(source, settings):  # type: ignore[no-untyped-def]
        g = await original(source, settings)
        return g.model_copy(update={"title": title})

    async def fetch_image(*_a, **_k):  # type: ignore[no-untyped-def]
        return image

    monkeypatch.setattr(ingest, "_from_source", from_source)
    monkeypatch.setattr(ingest, "fetch_image", fetch_image)
    r = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/x.png"})
    assert r.status_code == 200, r.text
    return r.json()


def test_new_garment_is_classified(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    g = add(client, monkeypatch, "Wool Blend Overcoat", png((25, 35, 80)))
    assert (g["category"], g["season"], g["colors"]) == ("outerwear", "winter", ["navy"])


def test_wardrobe_lists_and_filters(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    tee = add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    coat = add(client, monkeypatch, "Wool Blend Overcoat", png((25, 35, 80)))
    shorts = add(client, monkeypatch, "Denim Shorts", png((40, 90, 200)))

    def ids(r):
        return [g["id"] for g in r.json()]

    assert ids(client.get("/garments")) == [shorts["id"], coat["id"], tee["id"]]  # newest first
    assert ids(client.get("/garments?category=outerwear")) == [coat["id"]]
    assert set(ids(client.get("/garments?season=summer"))) == {shorts["id"], tee["id"]}  # + all-season
    assert ids(client.get("/garments?color=navy")) == [coat["id"]]
    assert client.get("/garments?category=hats").status_code == 422


def test_wardrobe_text_search(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    tee = add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    coat = add(client, monkeypatch, "Wool Blend Overcoat", png((25, 35, 80)))
    ids = lambda r: [g["id"] for g in r.json()]  # noqa: E731
    assert ids(client.get("/garments?q=OVERCOAT")) == [coat["id"]]  # case-insensitive title
    assert ids(client.get("/garments?q=navy")) == [coat["id"]]  # colour
    assert ids(client.get("/garments?q=tee white")) == [tee["id"]]  # every word, any order
    assert ids(client.get("/garments?q=outerwear")) == [coat["id"]]  # category
    assert ids(client.get("/garments?q=tee&category=outerwear")) == []  # combines with filters
    assert ids(client.get("/garments?q=zzz")) == []
    assert len(client.get("/garments?q=%25").json()) == 0  # "%" is literal, not a wildcard
    assert len(client.get("/garments?q=").json()) == 2
    assert client.get("/garments?q=" + "a" * 61).status_code == 422


def test_user_can_correct_detection(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    g = add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    r = client.patch(f"/garments/{g['id']}", json={"category": "outerwear", "season": "winter", "colors": ["Beige", " "]})
    assert r.status_code == 200, r.text
    assert (r.json()["category"], r.json()["season"], r.json()["colors"]) == ("outerwear", "winter", ["beige"])
    assert client.get("/garments?category=outerwear").json()[0]["id"] == g["id"]
    assert client.patch(f"/garments/{g['id']}", json={"season": "monsoon"}).status_code == 422
    assert client.patch("/garments/00000000-0000-4000-8000-00000000dead", json={"season": "all"}).status_code == 404


def test_favourite_garments_toggle_and_filter(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    a = add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    b = add(client, monkeypatch, "Navy Chinos", png((20, 30, 80)))
    assert a["favourite"] is False
    r = client.patch(f"/garments/{b['id']}", json={"favourite": True})
    assert r.status_code == 200 and r.json()["favourite"] is True
    assert [g["id"] for g in client.get("/garments?favourite=true").json()] == [b["id"]]
    assert len(client.get("/garments").json()) == 2
    assert client.patch(f"/garments/{b['id']}", json={"season": "winter"}).json()["favourite"] is True  # untouched
    assert client.patch(f"/garments/{b['id']}", json={"favourite": False}).json()["favourite"] is False
    assert client.get("/garments?favourite=true").json() == []


def test_wardrobe_summary(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.get("/garments/summary").json() == {"total": 0, "favourites": 0, "byCategory": {}}
    add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    b = add(client, monkeypatch, "Slim Fit Jeans", png((20, 30, 80)))
    add(client, monkeypatch, "Plain Tee", png((120, 30, 30)))
    client.patch(f"/garments/{b['id']}", json={"favourite": True})
    assert client.get("/garments/summary").json() == {"total": 3, "favourites": 1, "byCategory": {"top": 2, "bottom": 1}}
    client.delete(f"/garments/{b['id']}")
    assert client.get("/garments/summary").json() == {"total": 2, "favourites": 0, "byCategory": {"top": 2}}


def test_sort_wardrobe(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    a = add(client, monkeypatch, "banana Tee", png((245, 245, 245)))
    b = add(client, monkeypatch, "Apple Chinos", png((20, 30, 80)))
    c = add(client, monkeypatch, "cherry Coat", png((120, 30, 30)))
    for g, brand in ((a, "Zed"), (b, "alpha")):
        client.patch(f"/garments/{g['id']}", json={"brand": brand})
    ids = lambda qs="": [g["id"] for g in client.get(f"/garments{qs}").json()]  # noqa: E731
    assert ids() == ids("?sort=newest") == [c["id"], b["id"], a["id"]]
    assert ids("?sort=oldest") == [a["id"], b["id"], c["id"]]
    assert ids("?sort=name") == [b["id"], a["id"], c["id"]]  # case-insensitive
    assert ids("?sort=brand") == [b["id"], a["id"], c["id"]]  # alpha < Zed, no brand last
    assert ids("?sort=name&q=tee") == [a["id"]]  # composes with filters
    assert client.get("/garments?sort=bogus").status_code == 422


def test_rename_garment_and_set_brand(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    g = add(client, monkeypatch, "Classic White Tee", png((245, 245, 245)))
    r = client.patch(f"/garments/{g['id']}", json={"title": "  Linen Shirt ", "brand": "Northline"})
    assert r.status_code == 200
    assert r.json()["title"] == "Linen Shirt" and r.json()["brand"] == "Northline"
    assert [x["id"] for x in client.get("/garments?q=northline linen").json()] == [g["id"]]
    assert client.get("/garments?q=classic").json() == []
    for bad in ({"title": "   "}, {"brand": ""}, {"brand": " "}, {"brand": "x" * 121}):
        assert client.patch(f"/garments/{g['id']}", json=bad).status_code == 422
    assert client.patch(f"/garments/{g['id']}", json={"season": "winter"}).json()["brand"] == "Northline"  # untouched


def test_delete_garment_removes_it_and_its_upload_but_keeps_looks(client: TestClient) -> None:
    from tests.conftest import sql

    up = client.post("/uploads", content=png((200, 30, 30)), headers={"content-type": "image/png"}).json()
    g = client.post("/garments", json={"kind": "upload", "uploadId": up["id"]}).json()
    other = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/o.jpg"}).json()
    tid = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [other["id"]]}).json()["id"]
    look = client.post("/looks", json={"name": "L", "garmentIds": [other["id"]], "tryOnResultIds": [tid]}).json()

    assert client.delete(f"/garments/{g['id']}").status_code == 204
    assert g["id"] not in [x["id"] for x in client.get("/garments").json()]
    assert client.delete(f"/garments/{g['id']}").status_code == 404
    assert sql("select count(*) from uploads")[0][0] == 0  # image bytes removed with it
    assert client.get(f"/looks/{look['id']}").status_code == 200  # looks are untouched
    assert client.delete("/garments/not-a-uuid").status_code == 404
