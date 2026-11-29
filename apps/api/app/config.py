from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../../.env", extra="ignore")

    database_url: str = "postgresql+asyncpg://tnc:tnc@localhost:5432/tnc"
    # "null" disables connection pooling (used by tests, which run each request on a fresh event loop).
    database_pool: Literal["queue", "null"] = "queue"
    # Until auth lands (TNC-11) every request acts as this local development user.
    dev_user_id: str = "00000000-0000-4000-8000-000000000001"

    tryon_provider: Literal["mock", "vertex"] = "mock"
    google_cloud_project: str | None = None
    google_cloud_location: str = "us-central1"
    vertex_tryon_model: str = "virtual-try-on-preview-08-04"

    anthropic_api_key: str | None = None
    stylist_model: str = "claude-opus-5-5"

    # Minimum face-identity similarity a render must keep vs. the source photo.
    identity_threshold: float = 0.85
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:8081"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
