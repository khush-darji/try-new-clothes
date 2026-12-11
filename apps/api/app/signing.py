"""Short-lived signed URLs for user photos (TNC-58).

`<img>` tags can't send tokens, so photo URLs carry `?exp=<unix>&sig=<hmac>`. The HMAC covers the
resource kind, its id, the owning user and the expiry, so a URL can't be re-targeted, extended or
replayed for another user's photo. Stored URLs stay bare; they are signed when an API response is built.
"""

import hashlib
import hmac
import re
import time
import uuid

from app.config import Settings, get_settings

TTL_SECONDS = 15 * 60

# bare or already-signed URLs of our own image endpoints
_OWN_URL = re.compile(
    r"(?P<base>(?:https?://[^\s\"'?#]+?)?/(?P<kind>uploads|photos)/(?P<id>[0-9a-fA-F-]{36})(?P<tail>/image)?)"
    r"(?:\?exp=\d+&sig=[0-9a-f]+)?"
)


def _mac(settings: Settings, kind: str, resource_id: str, user_id: uuid.UUID | str, exp: int) -> str:
    msg = f"{kind}:{resource_id}:{user_id}:{exp}".encode()
    return hmac.new(settings.url_signing_secret.encode(), msg, hashlib.sha256).hexdigest()


def sign_url(url: str, user_id: uuid.UUID | str, settings: Settings | None = None, now: float | None = None) -> str:
    """Return `url` signed for its owner; URLs that aren't ours (e.g. retailer images) pass through."""
    settings = settings or get_settings()
    m = _OWN_URL.fullmatch(url)
    if m is None:
        return url
    exp = int((now if now is not None else time.time()) + TTL_SECONDS)
    sig = _mac(settings, m["kind"], m["id"].lower(), user_id, exp)
    return f"{m['base']}?exp={exp}&sig={sig}"


def verify(kind: str, resource_id: str, owner_id: uuid.UUID | str, exp: str | None, sig: str | None,
           settings: Settings, now: float | None = None) -> bool:
    if not exp or not sig or not exp.isdigit():
        return False
    if int(exp) < (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(_mac(settings, kind, resource_id.lower(), owner_id, int(exp)), sig)


def bare(url: str) -> str:
    """Drop the signature from one of our own URLs so only the stable address is stored."""
    m = _OWN_URL.fullmatch(url)
    return m["base"] if m else url
