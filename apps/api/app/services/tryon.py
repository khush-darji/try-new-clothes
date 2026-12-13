"""Virtual try-on providers.

Hard rules (see .claude/skills/virtual-try-on/SKILL.md):
  * face identity is preserved — renders under the identity threshold are rejected
  * body size/shape is never changed; only pose may change
  * makeup is at most "light"
"""

import base64
from typing import Protocol

import httpx

from app.config import Settings, get_settings
from app.models import Garment, TryOnRequest
from app.services import body_proportions, face_identity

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


class TryOnProvider(Protocol):
    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        """Return a URL (or data URL) of the rendered image."""
        ...


class MockProvider:
    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        return garments[0].imageUrl


class VertexTryOnProvider:
    """Google Vertex AI Virtual Try-On (person image + product image -> image)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.google_cloud_project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT is required for the vertex try-on provider")
        self.settings = settings

    async def _b64(self, client: httpx.AsyncClient, url: str) -> str:
        return base64.b64encode((await client.get(url)).content).decode()

    async def render(self, person_image_url: str, garments: list[Garment], req: TryOnRequest) -> str:
        import google.auth
        import google.auth.transport.requests

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())
        s = self.settings
        endpoint = (
            f"https://{s.google_cloud_location}-aiplatform.googleapis.com/v1/projects/{s.google_cloud_project}"
            f"/locations/{s.google_cloud_location}/publishers/google/models/{s.vertex_tryon_model}:predict"
        )
        async with httpx.AsyncClient(timeout=120) as client:
            body = {
                "instances": [
                    {
                        "personImage": {"image": {"bytesBase64Encoded": await self._b64(client, person_image_url)}},
                        "productImages": [
                            {"image": {"bytesBase64Encoded": await self._b64(client, g.imageUrl)}} for g in garments
                        ],
                    }
                ],
                "parameters": {"sampleCount": 1},
            }
            res = await client.post(endpoint, json=body, headers={"Authorization": f"Bearer {creds.token}"})
            res.raise_for_status()
        pred = res.json()["predictions"][0]
        # TODO(TNC): upload to storage and return a stable URL instead of a data URL.
        return f"data:{pred.get('mimeType', 'image/png')};base64,{pred['bytesBase64Encoded']}"


def get_provider(settings: Settings) -> TryOnProvider:
    return VertexTryOnProvider(settings) if settings.tryon_provider == "vertex" else MockProvider()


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
