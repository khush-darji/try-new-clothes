from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../../.env", extra="ignore")

    database_url: str = "postgresql+asyncpg://tnc:tnc@localhost:5432/tnc"
    # "null" disables connection pooling (used by tests, which run each request on a fresh event loop).
    database_pool: Literal["queue", "null"] = "queue"
    # "dev": no sign-in, every request acts as dev_user_id (local dev, tests, previews without keys).
    # "clerk": every request needs a valid Clerk session token (Authorization: Bearer <jwt>).
    auth_mode: Literal["dev", "clerk"] = "dev"
    dev_user_id: str = "00000000-0000-4000-8000-000000000001"
    # Clerk Frontend API URL, e.g. https://your-app.clerk.accounts.dev (Clerk dashboard -> API keys).
    clerk_issuer: str | None = None
    # Origins allowed in the token's `azp` claim (web). Native tokens carry no azp and are accepted.
    clerk_authorized_parties: list[str] = ["http://localhost:3000"]
    # Clerk Backend API key; when set, deleting an account also deletes the Clerk user.
    clerk_secret_key: str | None = None

    # Allow product links on private/loopback hosts (local e2e fixture shop only; never in production).
    ingest_allow_private_hosts: bool = False

    tryon_provider: Literal["mock", "vertex"] = "mock"
    google_cloud_project: str | None = None
    google_cloud_location: str = "us-central1"
    vertex_tryon_model: str = "virtual-try-on-preview-08-04"
    # Provider call budget (TNC-19): per-attempt timeout, retries on timeouts / 429 / 5xx, backoff base.
    tryon_timeout_s: float = 90.0
    tryon_max_retries: int = 2
    tryon_retry_backoff_s: float = 1.0

    # Garment background removal (TNC-17): "basic" (Pillow, no model) or "rembg" (needs `pip install rembg`).
    garment_segmenter: Literal["basic", "rembg"] = "basic"

    anthropic_api_key: str | None = None
    stylist_model: str = "claude-opus-5-5"

    # Product search for suggestions (TNC-29): "fake" (deterministic catalogue), "serpapi" (needs SERPAPI_API_KEY)
    # or "auto" (serpapi when the key is set, else fake).
    product_search_provider: Literal["auto", "fake", "serpapi"] = "auto"
    serpapi_api_key: str | None = None

    # Minimum face-identity similarity a render must keep vs. the source photo.
    identity_threshold: float = 0.85
    # How faces are compared (TNC-20): "off" (mock provider), "basic" (Pillow, no model) or "insightface".
    identity_checker: Literal["off", "basic", "insightface"] | None = None  # default: basic with vertex, off with mock
    # Always composite the source face back onto every render (TNC-21). Default: on whenever the
    # identity checker is on (real providers); off with the mock provider, whose "render" is a catalogue image.
    face_composite: bool | None = None
    # Body-proportion check (TNC-26): "off" (mock provider) or "basic" (Pillow silhouette ratios).
    body_checker: Literal["off", "basic"] | None = None  # default: basic with vertex, off with mock
    body_tolerance: float = 0.03  # max relative change of any silhouette ratio
    # Body shape fitter (TNC-24): "basic" (Pillow silhouette + measurements) or "smplx" (needs model files).
    body_fitter: Literal["basic", "smplx"] = "basic"
    avatar_backend: Literal["parametric", "smplx"] = "parametric"  # TNC-37
    # AR/VR export (TNC-39): HMAC key for signed download links (set in production) and their lifetime.
    export_signing_key: str | None = None
    export_url_ttl_seconds: int = 600
    # Re-pose backend (TNC-25): "basic" (no model, render unchanged) or "generator" (pose-conditioned model).
    repose_backend: Literal["basic", "generator"] = "basic"
    # Hairstyle preview backend (TNC-32): "basic" (Pillow stand-in) or "generator" (hair-editing model).
    hair_backend: Literal["basic", "generator"] = "basic"
    # Public base URL of this API; used to build links to uploaded garment photos (TNC-15).
    public_api_url: str = "http://localhost:8000"
    # HMAC key for short-lived signed photo URLs (TNC-58). MUST be set to a long random value in production.
    url_signing_secret: str = "dev-only-signing-secret-change-me"  # noqa: S105  dev-only default, overridden in production
    # Per-user rate limits per rolling hour and estimated cost per real provider call (TNC-42).
    try_on_per_hour: int = 30
    suggestions_per_hour: int = 60
    tryon_cost_usd: float = 0.04
    stylist_cost_usd: float = 0.02
    # Operators allowed to read the cross-user usage dashboard (comma-free JSON list of user ids) (TNC-42).
    admin_user_ids: list[str] = []
    # Error reporting; off when no DSN is set. Events are scrubbed of images, URLs and tokens first.
    sentry_dsn: str | None = None
    sentry_environment: str = "development"
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:8081"]

    @property
    def effective_face_composite(self) -> bool:
        return self.face_composite if self.face_composite is not None else self.effective_identity_checker != "off"

    @property
    def effective_body_checker(self) -> str:
        return self.body_checker or ("basic" if self.tryon_provider == "vertex" else "off")

    @property
    def effective_identity_checker(self) -> str:
        return self.identity_checker or ("basic" if self.tryon_provider == "vertex" else "off")


@lru_cache
def get_settings() -> Settings:
    return Settings()
