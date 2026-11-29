"""Clerk session-token verification.

Clerk signs short-lived session JWTs (RS256) with keys published at {issuer}/.well-known/jwks.json.
We verify signature, issuer, expiry, and (for browser tokens) the authorized party, then use `sub`
(the Clerk user id) as the identity.
"""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from anyio import to_thread

from app.config import Settings


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class Identity:
    subject: str
    email: str | None


@lru_cache(maxsize=4)
def _jwks_client(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer.rstrip('/')}/.well-known/jwks.json", cache_keys=True, lifespan=3600)


def signing_key_for(token: str, issuer: str) -> object:
    """Resolve the public key for a token (overridden in tests)."""
    return _jwks_client(issuer).get_signing_key_from_jwt(token).key


async def verify_token(token: str, settings: Settings) -> Identity:
    if not settings.clerk_issuer:
        raise AuthError("CLERK_ISSUER is not configured")
    issuer = settings.clerk_issuer.rstrip("/")
    try:
        key = await to_thread.run_sync(signing_key_for, token, issuer)
        claims = jwt.decode(
            token,
            key=key,  # type: ignore[arg-type]
            algorithms=["RS256"],
            issuer=issuer,
            leeway=5,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.PyJWTError as e:
        raise AuthError(f"Invalid session token: {e}") from e

    azp = claims.get("azp")
    if azp and azp not in settings.clerk_authorized_parties:
        raise AuthError("Token issued for an unexpected origin")
    return Identity(subject=claims["sub"], email=claims.get("email"))
