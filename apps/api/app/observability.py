"""Error reporting with Sentry (TNC-42). Off unless SENTRY_DSN is set.

Every event is scrubbed before it leaves the process: request bodies, cookies and auth headers are
dropped (photos and tokens travel there) and all remaining strings go through `log_scrub`.
"""

from typing import Any

from app.config import Settings
from app.log_scrub import REDACTED, scrub

_DROPPED_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key"}


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {k: _scrub_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub_value(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_scrub_value(v) for v in value)
    return value


def scrub_event(event: dict[str, Any], hint: dict[str, Any] | None = None) -> dict[str, Any]:
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
        request.pop("cookies", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                k: (REDACTED if k.lower() in _DROPPED_HEADERS else v) for k, v in headers.items()
            }
    event.pop("user", None)  # no emails or IPs; the user id is enough to correlate and is added by the app
    scrubbed: dict[str, Any] = _scrub_value(event)
    return scrubbed


def init_sentry(settings: Settings) -> bool:
    """Start Sentry when configured. Returns whether it is active."""
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(  # type: ignore[call-arg]  # sentry-sdk's init stub lags its runtime kwargs (send_default_pii)
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        send_default_pii=False,
        max_request_body_size="never",
        before_send=scrub_event,  # type: ignore[arg-type]  # our scrubber takes plain dicts, sentry types Event
        before_breadcrumb=lambda crumb, hint: _scrub_value(crumb),
    )
    return True
