import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import log_scrub, observability
from app.config import get_settings
from app.db import session as db_session
from app.routers.api import router

log_scrub.install()  # no image bytes, signed URLs or tokens in logs (TNC-14)

observability.init_sentry(get_settings())  # no-op without SENTRY_DSN (TNC-42)

app = FastAPI(title="Try New Clothes API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Baseline hardening headers on every API response (TNC-59)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    return response


app.include_router(router)


# Liveness: the process is up. No dependencies, so a slow database never restarts the container.
@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


READY_TIMEOUT_S = 3.0


async def _database_ok() -> bool:
    try:
        async with asyncio.timeout(READY_TIMEOUT_S):
            async with db_session.get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
    except Exception:
        # Logged for operators (scrubbed); the response says only "unavailable".
        logging.getLogger(__name__).warning("readiness check: database unavailable", exc_info=True)
        return False
    return True


@app.get("/health/ready", response_model=None, include_in_schema=False)  # ops endpoint, not part of the app API
async def ready() -> JSONResponse:
    """Readiness (TNC-94): can this instance serve requests? Checks the database with SELECT 1."""
    if await _database_ok():
        return JSONResponse({"status": "ready", "database": "ok"})
    return JSONResponse({"status": "not ready", "database": "unavailable"}, status_code=503)
