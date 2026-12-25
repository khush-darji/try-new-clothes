"""Request IDs (TNC-88): one ID per request, returned as `X-Request-ID`, on every log record and Sentry event.

An incoming `X-Request-ID` is reused when it is a safe token (so a proxy or the web app can correlate),
otherwise a new one is generated. The ID lives in a context variable for the duration of the request.
"""

import logging
import re
import uuid
from contextvars import ContextVar

import sentry_sdk
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER = "X-Request-ID"
_SAFE = re.compile(r"[A-Za-z0-9._-]{8,64}")

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def resolve(incoming: str | None) -> str:
    """Reuse a safe incoming ID, else generate one (never trust arbitrary header text in logs)."""
    if incoming and _SAFE.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestIdMiddleware:
    """Pure ASGI middleware, so the header is added to every response, including error responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"x-request-id"), None)
        rid = resolve(incoming)
        token = request_id_var.set(rid)
        sentry_sdk.set_tag("request_id", rid)  # no-op unless Sentry is configured

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER] = rid
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            request_id_var.reset(token)


class RequestIdFilter(logging.Filter):
    """Adds `record.request_id` ("-" outside a request) so log formats can include it."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


def install() -> None:
    f = RequestIdFilter()
    loggers = [logging.getLogger(), *(logging.getLogger(n) for n in ("uvicorn", "uvicorn.access", "uvicorn.error"))]
    for logger in loggers:
        if not any(isinstance(x, RequestIdFilter) for x in logger.filters):
            logger.addFilter(f)
        for handler in logger.handlers:
            if not any(isinstance(x, RequestIdFilter) for x in handler.filters):
                handler.addFilter(f)
