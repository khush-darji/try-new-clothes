"""Real product results for stylist suggestions (TNC-29).

`search()` returns 0-3 products per query. Providers:
- "fake": deterministic catalogue (no network, no key). Used in dev, tests and CI.
- "serpapi": Google Shopping results via SerpAPI (needs SERPAPI_API_KEY).
Any provider error or empty result returns [] so the caller keeps the plain search link as the fallback.
Queries (garment descriptions like "white leather sneakers") carry no user data; never log photos or URLs.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.config import Settings
from app.models import Product

log = logging.getLogger(__name__)

MAX_PRODUCTS = 3
_SYMBOL_TO_CODE = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}
_REGION_CURRENCY = {"US": "USD", "GB": "GBP", "UK": "GBP", "IN": "INR", "DE": "EUR", "FR": "EUR", "ES": "EUR", "IT": "EUR"}
_REGION_GL = {"UK": "gb"}
_RETAILERS = ["Northline", "Atelier Row", "Bluebird & Co"]


def currency_for(region: str | None, currency: str | None) -> str:
    if currency:
        return currency.upper()
    return _REGION_CURRENCY.get((region or "").upper(), "USD")


def _swatch(title: str) -> str:
    label = "".join(ch for ch in title if ch not in "&<>'\"")[:40]
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='160' height='200' viewBox='0 0 160 200'>"
        "<rect width='160' height='200' fill='#efe9df'/><rect x='30' y='30' width='100' height='120' rx='12' fill='#cfc8bc'/>"
        f"<text x='80' y='180' font-size='11' text-anchor='middle' fill='#4a4540' font-family='sans-serif'>{label}</text></svg>"
    )
    return "data:image/svg+xml;utf8," + quote_plus(svg).replace("+", "%20")


def _fake(query: str, currency: str) -> list[Product]:
    digest = hashlib.sha256(query.encode()).digest()
    out: list[Product] = []
    for i, retailer in enumerate(_RETAILERS):
        price = 20 + digest[i] % 80 + 30 * i  # deterministic, ascending-ish
        slug = quote_plus(query)
        out.append(
            Product(
                title=f"{query.title()} · {retailer}",
                imageUrl=_swatch(query),
                price=float(price),
                currency=currency,
                url=f"https://shop.example.com/{quote_plus(retailer.lower())}/{slug}",
                retailer=retailer,
            )
        )
    return out


def _parse_price(item: dict[str, Any]) -> tuple[float | None, str | None]:
    raw = item.get("extracted_price")
    price = float(raw) if isinstance(raw, (int, float)) else None
    cur = next((code for sym, code in _SYMBOL_TO_CODE.items() if sym in str(item.get("price", ""))), None)
    return price, cur


async def _serpapi(query: str, region: str | None, currency: str, settings: Settings) -> list[Product]:
    params = {
        "engine": "google_shopping",
        "q": query,
        "api_key": settings.serpapi_api_key,
        "gl": _REGION_GL.get((region or "").upper(), (region or "us").lower()),
    }
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            res = await client.get("https://serpapi.com/search.json", params=params)
            res.raise_for_status()
            results = res.json().get("shopping_results", [])
    except (httpx.HTTPError, ValueError) as e:
        log.warning("product search failed: %s", type(e).__name__)  # never the URL (it carries the key)
        return []
    out: list[Product] = []
    for r in results:
        url = r.get("product_link") or r.get("link")
        if not url or not str(url).startswith("https://") or not r.get("title"):
            continue
        price, cur = _parse_price(r)
        out.append(
            Product(
                title=str(r["title"])[:120],
                imageUrl=r.get("thumbnail") if str(r.get("thumbnail", "")).startswith("https://") else None,
                price=price,
                currency=cur or currency,
                url=str(url),
                retailer=r.get("source"),
            )
        )
    return out


async def search(
    query: str,
    settings: Settings,
    *,
    region: str | None = None,
    currency: str | None = None,
    budget_min: float | None = None,
    budget_max: float | None = None,
) -> list[Product]:
    """Up to 3 products for `query`, filtered by currency/region and budget; [] means "use the search link"."""
    if not query:
        return []
    cur = currency_for(region, currency)
    provider = settings.product_search_provider
    if provider == "auto":
        provider = "serpapi" if settings.serpapi_api_key else "fake"
    found = await _serpapi(query, region, cur, settings) if provider == "serpapi" else _fake(query, cur)
    kept = [
        p
        for p in found
        if p.currency == cur
        and (p.price is None or budget_min is None or p.price >= budget_min)
        and (p.price is None or budget_max is None or p.price <= budget_max)
    ]
    return kept[:MAX_PRODUCTS]
