"""Product page parsers: retailer-specific first, generic Open Graph / JSON-LD as the fallback.

Each retailer parser fills what it knows; anything it leaves empty is taken from the generic
parser, so a retailer parser stays small and a site redesign degrades gracefully.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from typing import Any
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from app.models import Price


@dataclass
class Product:
    title: str | None = None
    image: str | None = None
    brand: str | None = None
    price: Price | None = None

    def merged_with(self, fallback: "Product") -> "Product":
        return replace(self, **{f.name: getattr(self, f.name) or getattr(fallback, f.name) for f in fields(self)})


# ---------- helpers ----------

def _price(amount: object, currency: object) -> Price | None:
    try:
        value = float(str(amount).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    cur = str(currency or "").strip().upper()[:3]
    return Price(amount=value, currency=cur or "USD") if value >= 0 else None


def _first(value: object) -> object:
    return value[0] if isinstance(value, list) and value else value


def _image_url(value: object) -> str | None:
    value = _first(value)
    if isinstance(value, dict):
        value = value.get("url") or value.get("contentUrl")
    return value if isinstance(value, str) and value.strip() else None


def _brand_name(value: object) -> str | None:
    value = _first(value)
    if isinstance(value, dict):
        value = value.get("name")
    return value.strip() if isinstance(value, str) and value.strip() else None


def _json_ld_products(soup: BeautifulSoup) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop(0)
            if not isinstance(node, dict):
                continue
            stack.extend(node.get("@graph", []) if isinstance(node.get("@graph"), list) else [])
            types = node.get("@type")
            types = types if isinstance(types, list) else [types]
            if "Product" in types or "ProductGroup" in types:
                out.append(node)
    return out


# ---------- generic ----------

def parse_generic(soup: BeautifulSoup, url: str) -> Product:
    def meta(*names: str) -> str | None:
        for n in names:
            tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if tag and tag.get("content"):
                return str(tag["content"]).strip()
        return None

    og = Product(
        title=meta("og:title", "twitter:title"),
        image=meta("og:image", "og:image:secure_url", "twitter:image"),
        brand=meta("product:brand", "og:brand"),
        price=_price(meta("product:price:amount", "og:price:amount"), meta("product:price:currency", "og:price:currency"))
        if meta("product:price:amount", "og:price:amount")
        else None,
    )
    # Structured JSON-LD wins; Open Graph fills gaps (its titles often carry a " | Shop" suffix).
    p = Product()
    for node in _json_ld_products(soup):
        offer = _first(node.get("offers") or {})
        if isinstance(offer, dict) and "price" not in offer and isinstance(offer.get("offers"), list):
            offer = _first(offer["offers"])  # AggregateOffer
        p = p.merged_with(
            Product(
                title=node.get("name"),
                image=_image_url(node.get("image")),
                brand=_brand_name(node.get("brand")),
                price=_price(offer.get("price") or offer.get("lowPrice"), offer.get("priceCurrency"))
                if isinstance(offer, dict)
                else None,
            )
        )
    p = p.merged_with(og)
    if p.image:
        p = replace(p, image=urljoin(url, p.image))
    return p


# ---------- retailers ----------

def parse_amazon(soup: BeautifulSoup, url: str) -> Product:
    title = soup.select_one("#productTitle")
    img = soup.select_one("#landingImage, #imgBlkFront")
    image = None
    if img:
        image = img.get("data-old-hires") or None
        if not image and img.get("data-a-dynamic-image"):
            try:  # {"url": [w, h], ...}: take the largest
                sizes = json.loads(str(img["data-a-dynamic-image"]))
                image = max(sizes, key=lambda k: sizes[k][0] * sizes[k][1])
            except (ValueError, TypeError):
                image = None
        image = image or img.get("src")
    byline = soup.select_one("#bylineInfo")
    brand = None
    if byline:
        brand = re.sub(r"^(Visit the|Brand:)\s*|\s*Store$", "", byline.get_text(" ", strip=True)).strip() or None
    price_tag = soup.select_one(".a-price .a-offscreen")
    price = None
    if price_tag:
        m = re.match(r"\s*([^\d\s.,]+)?\s*([\d.,]+)", price_tag.get_text())
        symbols = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}
        if m:
            price = _price(m.group(2), symbols.get((m.group(1) or "").strip(), "USD"))
    return Product(
        title=title.get_text(strip=True) if title else None, image=image and str(image), brand=brand, price=price
    )


def parse_myntra(soup: BeautifulSoup, url: str) -> Product:
    """Myntra renders product data into `window.__myx = {...}`."""
    for script in soup.find_all("script"):
        text = script.string or ""
        m = re.search(r"window\.__myx\s*=\s*(\{.*\})\s*;?\s*$", text, re.DOTALL)
        if not m:
            continue
        try:
            pdp = json.loads(m.group(1)).get("pdpData", {})
        except json.JSONDecodeError:
            return Product()
        albums = (pdp.get("media") or {}).get("albums") or []
        images = albums[0].get("images", []) if albums else []
        price = pdp.get("price") or {}
        return Product(
            title=pdp.get("name"),
            image=images[0].get("imageURL") if images else None,
            brand=(pdp.get("brand") or {}).get("name"),
            price=_price(price.get("discounted") or price.get("mrp"), "INR") if price else None,
        )
    return Product()


def _brand_default(name: str) -> Callable[[BeautifulSoup, str], Product]:
    """Retailers whose pages carry good JSON-LD/Open Graph: generic parsing plus the house brand."""

    def parse(soup: BeautifulSoup, url: str) -> Product:
        return Product(brand=name)

    return parse


# domain suffix -> parser
RETAILERS: dict[str, Callable[[BeautifulSoup, str], Product]] = {
    "amazon.com": parse_amazon,
    "amazon.co.uk": parse_amazon,
    "amazon.in": parse_amazon,
    "amazon.de": parse_amazon,
    "myntra.com": parse_myntra,
    "zara.com": _brand_default("Zara"),
    "hm.com": _brand_default("H&M"),
    "www2.hm.com": _brand_default("H&M"),
    "uniqlo.com": _brand_default("Uniqlo"),
}


def retailer_for(url: str) -> str | None:
    host = (urlsplit(url).hostname or "").lower()
    return next((d for d in sorted(RETAILERS, key=len, reverse=True) if host == d or host.endswith("." + d)), None)


def parse_product(html: str, url: str) -> Product:
    soup = BeautifulSoup(html, "html.parser")
    generic = parse_generic(soup, url)
    domain = retailer_for(url)
    if not domain:
        return generic
    specific = RETAILERS[domain](soup, url)
    if specific.image:
        specific = replace(specific, image=urljoin(url, specific.image))
    # Retailer data wins, except a house-brand default never overrides a brand found on the page.
    merged = specific.merged_with(generic)
    if RETAILERS[domain].__name__ == "parse" and generic.brand:
        merged = replace(merged, brand=generic.brand)
    return merged
