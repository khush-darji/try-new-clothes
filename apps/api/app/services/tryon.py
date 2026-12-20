"""Virtual try-on providers.

Hard rules (see .claude/skills/virtual-try-on/SKILL.md):
  * face identity is preserved — renders under the identity threshold are rejected
  * body size/shape is never changed; only pose may change
  * makeup is at most "light"
"""

import asyncio
import base64
import math
import re
import uuid
from collections import deque
from collections.abc import Callable
from typing import Protocol

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app import repositories as repo
from app.config import Settings, get_settings
from app.models import Garment, TryOnRequest
from app.services import body_proportions, face_identity
from app.services.ingest.fetch import fetch_image
from app.services.uploads import UploadError, validate_image

# Layers are applied innermost first: bottom -> top -> outerwear (shoes/accessories last).
_LAYER_RANK = {"bottom": 0, "dress": 0, "top": 1, "outerwear": 2, "shoes": 3, "accessory": 4}


def layer_order(rows: list) -> list:  # type: ignore[type-arg]
    """Sort garment rows into rendering order; reject two pieces competing for the same layer."""
    seen: set[int] = set()
    for r in rows:
        rank = _LAYER_RANK[r.category]
        if rank in seen:
            raise ValueError("Pick at most one garment per layer (bottom or dress, top, outerwear).")
        seen.add(rank)
    return sorted(rows, key=lambda r: _LAYER_RANK[r.category])


class TryOnProviderError(Exception):
    """The provider could not produce a render; the message is safe to show (never has URLs or bytes)."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


class TryOnProvider(Protocol):
    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        """Return a URL (or data URL) of the rendered image."""
        ...


class MockProvider:
    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        return garments[0].imageUrl


_RETRYABLE = {408, 429, 500, 502, 503, 504}


class VertexTryOnProvider:
    """Google Vertex AI Virtual Try-On (person image + product image -> image)."""

    def __init__(self, settings: Settings, client_factory: Callable[[], httpx.AsyncClient] | None = None) -> None:
        if not settings.google_cloud_project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT is required for the vertex try-on provider")
        self.settings = settings
        self._client_factory = client_factory or (lambda: httpx.AsyncClient(timeout=settings.tryon_timeout_s))

    async def _image_b64(self, url: str) -> str:
        data = await fetch_image(url, self.settings)
        if data is None:
            raise TryOnProviderError("A photo needed for the try-on could not be loaded.", 422)
        return base64.b64encode(data).decode()

    def _token(self) -> str:
        import google.auth
        import google.auth.transport.requests

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())  # type: ignore[no-untyped-call]  # google-auth ships no annotations for refresh
        return str(creds.token)

    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        s = self.settings
        endpoint = (
            f"https://{s.google_cloud_location}-aiplatform.googleapis.com/v1/projects/{s.google_cloud_project}"
            f"/locations/{s.google_cloud_location}/publishers/google/models/{s.vertex_tryon_model}:predict"
        )
        body = {
            "instances": [
                {
                    "personImage": {"image": {"bytesBase64Encoded": await self._image_b64(person_image_url)}},
                    "productImages": [
                        {"image": {"bytesBase64Encoded": await self._image_b64(g.imageUrl)}} for g in garments
                    ],
                }
            ],
            "parameters": {"sampleCount": 1},
        }
        try:
            token = await asyncio.to_thread(self._token)
        except Exception as e:  # google.auth raises several unrelated types; never echo their text
            raise TryOnProviderError("Try-on is not configured correctly. Please try again later.", 503) from e
        res = await self._post_with_retries(endpoint, body, token)
        try:
            pred = res.json()["predictions"][0]
            return f"data:{pred.get('mimeType', 'image/png')};base64,{pred['bytesBase64Encoded']}"
        except (ValueError, KeyError, IndexError, TypeError) as e:
            # Vertex returns no predictions when its safety filters reject the photo or the garment.
            raise TryOnProviderError("The try-on service could not render this combination. Try another photo.", 422) from e

    async def _post_with_retries(self, endpoint: str, body: dict, token: str) -> httpx.Response:  # type: ignore[type-arg]
        attempts = self.settings.tryon_max_retries + 1
        last = "The try-on service is busy. Please try again in a moment."
        async with self._client_factory() as client:
            for attempt in range(attempts):
                if attempt:
                    await asyncio.sleep(self.settings.tryon_retry_backoff_s * 2 ** (attempt - 1))
                try:
                    res = await client.post(endpoint, json=body, headers={"Authorization": f"Bearer {token}"})
                except httpx.TimeoutException:
                    last = "The try-on service took too long. Please try again."
                    continue
                except httpx.HTTPError:
                    last = "Couldn't reach the try-on service. Please try again."
                    continue
                if res.status_code in _RETRYABLE:
                    continue
                if res.status_code >= 400:
                    raise TryOnProviderError("The try-on service rejected this request.", 502)
                return res
        raise TryOnProviderError(last, 504 if "too long" in last else 503)


def get_provider(settings: Settings) -> TryOnProvider:
    return VertexTryOnProvider(settings) if settings.tryon_provider == "vertex" else MockProvider()


def decode_data_url(url: str) -> tuple[str, bytes] | None:
    """Split a base64 data URL into (declared type, bytes); None for ordinary URLs."""
    m = re.fullmatch(r"data:([\w/+.-]+);base64,([A-Za-z0-9+/=\s]+)", url)
    if m is None:
        return None
    try:
        return m.group(1), base64.b64decode(m.group(2))
    except ValueError as e:
        raise TryOnProviderError("The try-on service returned an unreadable image.") from e


async def store_render(session: AsyncSession, user_id: uuid.UUID, settings: Settings, image_url: str) -> str:
    """Move a provider render into private storage and return its link (never a data URL)."""
    decoded = decode_data_url(image_url)
    if decoded is None:
        return image_url
    declared, data = decoded
    try:
        content_type = validate_image(data, declared, min_side=64)
    except UploadError as e:
        raise TryOnProviderError("The try-on service returned an unreadable image.") from e
    row = await repo.add_render_image(session, user_id, content_type, data)
    return f"{settings.public_api_url.rstrip('/')}/renders/{row.id}/image"


class LatencyTracker:
    """Rolling window of provider call latencies, so p95 can be read without a metrics stack (TNC-19)."""

    def __init__(self, size: int = 500) -> None:
        self._samples: deque[float] = deque(maxlen=size)

    def record(self, seconds: float) -> None:
        self._samples.append(seconds)

    def percentile(self, q: float) -> float | None:
        if not self._samples:
            return None
        ordered = sorted(self._samples)
        return ordered[min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))]

    def snapshot(self) -> dict[str, float | int | None]:
        p50, p95 = self.percentile(0.5), self.percentile(0.95)
        return {
            "samples": len(self._samples),
            "p50Ms": None if p50 is None else int(p50 * 1000),
            "p95Ms": None if p95 is None else int(p95 * 1000),
        }


latency = LatencyTracker()


async def body_deviation(source_url: str, render_url: str) -> float | None:
    """Largest silhouette-ratio change between source and render, None when not checked (see body_proportions)."""
    return await body_proportions.deviation(get_settings().effective_body_checker, source_url, render_url)


async def identity_score(source_url: str, render_url: str) -> float:
    """Face-identity similarity between the source photo and the render (see face_identity)."""
    return await face_identity.score(get_settings().effective_identity_checker, source_url, render_url)


async def face_composite(source_url: str, render_url: str) -> str | None:
    """Render with the source face composited back in (the one retry for a drifted face)."""
    return await face_identity.composite_face_url(source_url, render_url)


async def light_makeup(image_url: str) -> str | None:
    """Render with subtle skin evening, lip tint and brow definition (face geometry unchanged)."""
    return await face_identity.light_makeup_url(image_url)
