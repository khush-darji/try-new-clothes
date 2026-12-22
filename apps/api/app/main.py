from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import log_scrub, observability
from app.config import get_settings
from app.request_id import HEADER as REQUEST_ID_HEADER
from app.request_id import RequestIdMiddleware
from app.request_id import install as install_request_ids
from app.routers.api import router

log_scrub.install()  # no image bytes, signed URLs or tokens in logs (TNC-14)

observability.init_sentry(get_settings())  # no-op without SENTRY_DSN (TNC-42)

app = FastAPI(title="Try New Clothes API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER],  # TNC-88: the web app can show/report it
)
install_request_ids()  # record.request_id on every log record
app.add_middleware(RequestIdMiddleware)  # added last, so it is outermost: every response gets the header


@app.middleware("http")
async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Baseline hardening headers on every API response (TNC-59)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    return response


app.include_router(router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
