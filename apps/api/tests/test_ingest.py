"""TNC-16: retailer parsers (saved fixtures) and the safe-fetch guards (no real network)."""

from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.services import ingest
from app.services.ingest import fetch
from app.services.ingest.errors import IngestError

FIXTURES = Path(__file__).parent / "fixtures" / "retailers"


def parsed(name: str, url: str) -> ingest.parsers.Product:
    return ingest.parse_product((FIXTURES / f"{name}.html").read_text(), url)


@pytest.mark.parametrize(
    ("name", "url", "title", "brand", "amount", "currency", "image_part"),
    [
        ("zara", "https://www.zara.com/us/en/t-shirt-p00722400.html", "TEXTURED RELAXED FIT T-SHIRT", "Zara", 25.95, "USD", "static.zara.net"),
        ("hm", "https://www2.hm.com/en_gb/productpage.1234.html", "Loose Fit Cotton T-shirt", "H&M", 12.99, "GBP", "image.hm.com"),
        ("uniqlo", "https://www.uniqlo.com/us/en/products/E465185-000", "AIRism Cotton Oversized Crew Neck T-Shirt", "Uniqlo", 19.90, "USD", "https://www.uniqlo.com/us/images/goods_465185_09.jpg"),
        ("amazon", "https://www.amazon.com/dp/B07F2K4QPB", "Essentials Men's Regular-Fit Short-Sleeve Crewneck T-Shirt", "Amazon Essentials", 14.90, "USD", "large._AC_SX679_"),
        ("myntra", "https://www.myntra.com/tshirts/roadster/1234567/buy", "Men Solid Round Neck Pure Cotton T-shirt", "Roadster", 399.0, "INR", "assets.myntassets.com"),
    ],
)
def test_retailer_fixture(name, url, title, brand, amount, currency, image_part) -> None:  # type: ignore[no-untyped-def]
    p = parsed(name, url)
    assert p.title == title
    assert p.brand == brand
    assert p.price is not None and p.price.amount == amount and p.price.currency == currency
    assert p.image and image_part in p.image


def test_unknown_shop_uses_generic_parser() -> None:
    p = parsed("zara", "https://shop.example.com/item")
    assert p.title == "TEXTURED RELAXED FIT T-SHIRT" and p.brand is None and p.image


def test_retailer_matching_is_by_domain_suffix() -> None:
    assert ingest.parsers.retailer_for("https://www.amazon.co.uk/dp/x") == "amazon.co.uk"
    assert ingest.parsers.retailer_for("https://evil-zara.com.attacker.io/") is None


# ---------- safe fetch ----------

def use_transport(monkeypatch: pytest.MonkeyPatch, handler) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        fetch, "client_factory", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
    )


PAGE = (FIXTURES / "zara.html").read_text()
OPEN = Settings(ingest_allow_private_hosts=True)


async def test_fetches_html_and_follows_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.path == "/short":
            return httpx.Response(301, headers={"location": "/item"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html; charset=utf-8"})

    use_transport(monkeypatch, handler)
    html, final = await fetch.fetch_html("https://shop.test/short", OPEN)
    assert "TEXTURED" in html and final == "https://shop.test/item"


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (lambda r: httpx.Response(200, text="User-agent: *\nDisallow: /") if r.url.path == "/robots.txt"
         else httpx.Response(200, text=PAGE, headers={"content-type": "text/html"}), "doesn't allow automated access"),
        (lambda r: httpx.Response(404) if r.url.path == "/robots.txt"
         else httpx.Response(200, content=b"x" * (fetch.MAX_BYTES + 1), headers={"content-type": "text/html"}), "too large"),
        (lambda r: httpx.Response(404) if r.url.path == "/robots.txt"
         else httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"}), "isn't a product page"),
        (lambda r: httpx.Response(404) if r.url.path == "/robots.txt"
         else httpx.Response(302, headers={"location": "/loop"}), "redirects too many times"),
        (lambda r: httpx.Response(404) if r.url.path == "/robots.txt" else httpx.Response(503), r"returned an error \(503\)"),
    ],
    ids=["robots", "size-cap", "not-html", "redirect-loop", "http-error"],
)
async def test_fetch_guards(monkeypatch: pytest.MonkeyPatch, handler, message: str) -> None:  # type: ignore[no-untyped-def]
    use_transport(monkeypatch, handler)
    with pytest.raises(IngestError, match=message):
        await fetch.fetch_html("https://shop.test/item", OPEN)


async def test_timeout_is_a_friendly_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ReadTimeout("slow", request=req)

    use_transport(monkeypatch, handler)
    with pytest.raises(IngestError, match="took too long"):
        await fetch.fetch_html("https://shop.test/item", OPEN)


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8000/admin", "http://169.254.169.254/latest/meta-data", "http://10.0.0.5/", "http://localhost/"]
)
async def test_private_addresses_are_refused(url: str) -> None:
    with pytest.raises(IngestError, match="private address"):
        await fetch.fetch_html(url, Settings(ingest_allow_private_hosts=False))


@pytest.mark.parametrize("url", ["ftp://shop.test/x", "file:///etc/passwd", "javascript:alert(1)"])
async def test_non_http_links_are_refused(url: str) -> None:
    with pytest.raises(IngestError, match="http"):
        await fetch.fetch_html(url, OPEN)


# ---------- TNC-57: DNS rebinding + non-global ranges ----------

@pytest.mark.parametrize(
    "ip", ["100.64.0.1", "0.0.0.0", "::ffff:127.0.0.1", "169.254.169.254", "::1", "fd00::1", "224.0.0.1"]  # noqa: S104 - the unspecified address is a blocked input here, not a bind
)
async def test_non_global_addresses_are_refused(monkeypatch: pytest.MonkeyPatch, ip: str) -> None:
    async def resolve(host: str, port: int) -> list[str]:
        return [ip]

    monkeypatch.setattr(fetch, "_resolve", resolve)
    with pytest.raises(IngestError, match="private address"):
        await fetch.fetch_html("https://evil.test/x", Settings(ingest_allow_private_hosts=False))


async def test_mixed_public_and_loopback_answers_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve(host: str, port: int) -> list[str]:
        return ["93.184.216.34", "127.0.0.1"]

    monkeypatch.setattr(fetch, "_resolve", resolve)
    with pytest.raises(IngestError, match="private address"):
        await fetch.fetch_html("https://evil.test/x", Settings(ingest_allow_private_hosts=False))


async def test_request_connects_to_the_checked_ip_not_the_name(monkeypatch: pytest.MonkeyPatch) -> None:
    lookups: list[str] = []

    async def resolve(host: str, port: int) -> list[str]:
        lookups.append(host)
        return ["93.184.216.34"] if len(lookups) % 2 else ["127.0.0.1"]  # a rebinding server alternates answers

    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    monkeypatch.setattr(fetch, "_resolve", resolve)
    use_transport(monkeypatch, handler)
    await fetch.fetch_html("https://shop.test/item", Settings(ingest_allow_private_hosts=False))
    assert len(lookups) == 1, "one DNS lookup per hop; the connection reuses the checked IP"
    assert len(seen) == 2  # robots.txt + page
    for req in seen:
        assert req.url.host == "93.184.216.34"
        assert req.headers["host"] == "shop.test"
        assert req.extensions["sni_hostname"] == "shop.test"
