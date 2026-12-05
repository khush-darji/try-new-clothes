"""Safe fetching of user-supplied product links.

Guards (a pasted URL is untrusted input fetched by our server):
- http/https only, at most 5 redirects, 10 s timeout, 2 MB body cap, HTML only
- SSRF: hostnames that resolve to private, loopback, link-local or reserved addresses are refused
  (opt in with INGEST_ALLOW_PRIVATE_HOSTS=true for local e2e fixtures only)
- robots.txt is respected for our user agent
"""

import asyncio
import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.config import Settings
from app.services.ingest.errors import IngestError

USER_AGENT = "TryNewClothesBot/0.1 (+https://github.com/khush-darji/try-new-clothes)"
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = httpx.Timeout(10.0)
MAX_REDIRECTS = 5

# Tests swap this for an httpx.MockTransport-backed client.
ClientFactory = Callable[[], httpx.AsyncClient]


def default_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, headers={"user-agent": USER_AGENT}, follow_redirects=False)


client_factory: ClientFactory = default_client


async def _check_host(url: str, settings: Settings) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise IngestError("Please paste a full web link starting with http:// or https://.")
    if settings.ingest_allow_private_hosts:
        return
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parts.hostname, parts.port or 443)
    except socket.gaierror as e:
        raise IngestError("We couldn't reach that shop. Check the link, or upload a photo instead.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise IngestError("That link points to a private address and can't be used.")


async def _robots_allows(client: httpx.AsyncClient, url: str) -> bool:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        res = await client.get(robots_url)
    except httpx.HTTPError:
        return True  # unreachable robots.txt = no restrictions
    if res.status_code >= 400:
        return True
    parser = RobotFileParser()
    parser.parse(res.text.splitlines())
    return parser.can_fetch(USER_AGENT, url)


async def fetch_html(url: str, settings: Settings) -> tuple[str, str]:
    """Return (html, final_url) for a product page, enforcing every guard above."""
    async with client_factory() as client:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            await _check_host(current, settings)
            if not await _robots_allows(client, current):
                raise IngestError("This shop doesn't allow automated access. Upload a photo of the item instead.")
            try:
                async with client.stream("GET", current) as res:
                    if res.is_redirect and res.headers.get("location"):
                        current = urljoin(current, res.headers["location"])
                        continue
                    if res.status_code >= 400:
                        raise IngestError(
                            f"The shop returned an error ({res.status_code}). Check the link, or upload a photo instead."
                        )
                    ctype = res.headers.get("content-type", "")
                    if "html" not in ctype:
                        raise IngestError("That link isn't a product page. Paste the page link, or upload a photo.")
                    body = bytearray()
                    async for chunk in res.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            raise IngestError("That page is too large to read. Upload a photo of the item instead.")
                    return body.decode(res.encoding or "utf-8", errors="replace"), current
            except httpx.TimeoutException as e:
                raise IngestError("The shop took too long to respond. Try again, or upload a photo.") from e
            except httpx.HTTPError as e:
                raise IngestError("We couldn't reach that shop. Check the link, or upload a photo instead.") from e
        raise IngestError("That link redirects too many times. Paste the product page link directly.")


MAX_IMAGE_BYTES = 8 * 1024 * 1024


async def fetch_image(url: str, settings: Settings) -> bytes | None:
    """Download a garment image with the same host/robots guards; None when it can't be used."""
    try:
        await _check_host(url, settings)
    except IngestError:
        return None
    try:
        async with client_factory() as client, client.stream("GET", url) as res:
            if res.status_code >= 400 or not res.headers.get("content-type", "").startswith("image/"):
                return None
            body = bytearray()
            async for chunk in res.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_IMAGE_BYTES:
                    return None
            return bytes(body)
    except httpx.HTTPError:
        return None
