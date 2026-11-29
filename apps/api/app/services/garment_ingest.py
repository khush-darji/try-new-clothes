"""Turn a product link or uploaded image into a Garment.

For links we read Open Graph / JSON-LD product metadata. Retailer-specific
scrapers can be added behind the same function.
"""

import json

import httpx
from bs4 import BeautifulSoup

from app.models import Garment, GarmentSource, GarmentSourceLink, Price


async def ingest(source: GarmentSource) -> Garment:
    if not isinstance(source, GarmentSourceLink):
        return Garment(imageUrl=str(source.imageUrl))

    url = str(source.productUrl)
    async with httpx.AsyncClient(follow_redirects=True, timeout=15, headers={"user-agent": "tnc-ingest/0.1"}) as client:
        html = (await client.get(url)).text
    soup = BeautifulSoup(html, "html.parser")

    def og(prop: str) -> str | None:
        tag = soup.find("meta", property=f"og:{prop}")
        return tag.get("content") if tag else None  # type: ignore[return-value]

    title, image, price = og("title"), og("image"), None
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except json.JSONDecodeError:
            continue
        for node in data if isinstance(data, list) else [data]:
            if isinstance(node, dict) and node.get("@type") == "Product":
                title = title or node.get("name")
                img = node.get("image")
                image = image or (img[0] if isinstance(img, list) else img)
                offer = node.get("offers") or {}
                offer = offer[0] if isinstance(offer, list) and offer else offer
                if isinstance(offer, dict) and offer.get("price"):
                    price = Price(amount=float(offer["price"]), currency=offer.get("priceCurrency", "USD"))

    if not image:
        raise ValueError("Could not find a product image on that page; upload a photo instead.")
    return Garment(title=title, imageUrl=image, productUrl=url, price=price)
