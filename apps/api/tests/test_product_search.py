"""TNC-29: real products for suggestions, with filters and the search-link fallback."""

from typing import Self

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.models import SuggestRequest
from app.services import products


async def test_fake_provider_returns_up_to_three_priced_products() -> None:
    found = await products.search("white sneakers", Settings(product_search_provider="fake"))
    assert 2 <= len(found) <= 3
    assert all(p.price and p.currency == "USD" and p.url.startswith("https://") for p in found)


async def test_currency_region_and_budget_filters() -> None:
    s = Settings(product_search_provider="fake")
    gbp = await products.search("jeans", s, region="GB")
    assert gbp and {p.currency for p in gbp} == {"GBP"}
    assert await products.search("jeans", s, budget_max=1) == []
    capped = await products.search("jeans", s, budget_min=0, budget_max=70)
    assert all(p.price is not None and p.price <= 70 for p in capped)


async def test_empty_query_and_auto_provider_without_key() -> None:
    assert await products.search("", Settings()) == []
    assert await products.search("belt", Settings(serpapi_api_key=None, product_search_provider="auto"))


async def test_serpapi_failure_falls_back_to_no_products(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    class Boom:
        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *a: object) -> None:
            return None

        async def get(self, *a: object, **k: object) -> None:
            raise httpx.ConnectError("down")

    monkeypatch.setattr(products.httpx, "AsyncClient", lambda **k: Boom())
    s = Settings(product_search_provider="serpapi", serpapi_api_key="k")
    assert await products.search("belt", s) == []


def test_request_validation() -> None:
    with pytest.raises(ValueError):
        SuggestRequest(garmentId="g", currency="DOLLARS")


def _suggest(client: TestClient, **extra: object) -> list[dict]:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/a.jpg"}).json()["id"]
    r = client.post("/suggestions", json={"garmentId": gid, **extra})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_suggestions_carry_products_and_keep_the_search_link(client: TestClient) -> None:
    items = _suggest(client)
    shop = [i for i in items if i["kind"] != "hairstyle"]
    assert shop and all(2 <= len(i["products"]) <= 3 and i["links"] for i in shop)
    assert all(i["products"] == [] for i in items if i["kind"] == "hairstyle")


def test_budget_with_no_matches_falls_back_to_the_search_link(client: TestClient) -> None:
    items = _suggest(client, budgetMax=1, currency="EUR")
    assert all(i["products"] == [] and i["links"] for i in items)
