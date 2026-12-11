from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import log_scrub, observability
from app.config import get_settings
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
app.include_router(router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
