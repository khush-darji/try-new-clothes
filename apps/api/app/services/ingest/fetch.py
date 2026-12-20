"""Safe fetching of user-supplied product links.

Guards (a pasted URL is untrusted input fetched by our server):
- http/https only, at most 5 redirects, 10 s timeout, 2 MB body cap, HTML only
- SSRF: hostnames resolving to any non-global address (private, loopback, link-local, CGNAT, 0.0.0.0, mapped IPv6) are
  refused, and the request connects to the IP that was checked (no second DNS lookup: DNS-rebinding safe)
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


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # ::ffff:127.0.0.1 is loopback in disguise
    return ip.is_global and not ip.is_multicast


async def _pin(url: str, settings: Settings) -> tuple[str, dict[str, str], dict[str, str]]:
    """Validate the URL and resolve its host ONCE; return (url to request, headers, extensions).

    Connecting to the IP that was checked (not re-resolving the name) closes the DNS-rebinding window.
    The original Host header and TLS SNI are preserved so virtual hosting and certificates still work.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise IngestError("Please paste a full web link starting with http:// or https://.")
    if settings.ingest_allow_private_hosts:
        return url, {}, {}
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        addresses = await _resolve(parts.hostname, port)
    except socket.gaierror as e:
        raise IngestError("We couldn't reach that shop. Check the link, or upload a photo instead.") from e
    if not addresses or not all(_is_public(a) for a in addresses):
        raise IngestError("That link points to a private address and can't be used.")
    ip = addresses[0]
    host_ip = f"[{ip}]" if ":" in ip else ip
    netloc = f"{host_ip}:{parts.port}" if parts.port else host_ip
    pinned = parts._replace(netloc=netloc).geturl()
    return pinned, {"host": parts.netloc.rsplit("@", 1)[-1]}, {"sni_hostname": parts.hostname}


async def _robots_allows(
    client: httpx.AsyncClient, url: str, pinned: str, headers: dict[str, str], ext: dict[str, str]
) -> bool:
    """robots.txt is fetched from the same pinned IP as the page (one DNS lookup per hop)."""
    origin = urlsplit(pinned)
    robots_url = f"{origin.scheme}://{origin.netloc}/robots.txt"
    try:
        res = await client.get(robots_url, headers=headers, extensions=ext)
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
            pinned, headers, ext = await _pin(current, settings)
            if not await _robots_allows(client, current, pinned, headers, ext):
                raise IngestError("This shop doesn't allow automated access. Upload a photo of the item instead.")
            try:
                async with client.stream("GET", pinned, headers=headers, extensions=ext) as res:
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
        pinned, headers, ext = await _pin(url, settings)
    except IngestError:
        return None
    try:
        async with client_factory() as client, client.stream("GET", pinned, headers=headers, extensions=ext) as res:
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
