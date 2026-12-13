"""TNC-19: Vertex try-on provider: stored renders, retries, clear errors, latency."""

import base64
import io

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import app
from app.models import Garment, TryOnRequest
from app.services import tryon
from tests.test_uploads import png


def settings(**kw) -> Settings:  # type: ignore[no-untyped-def]
    return Settings(google_cloud_project="p", tryon_provider="vertex", tryon_retry_backoff_s=0, **kw)


def req_and_garment() -> tuple[TryOnRequest, Garment]:
    req = TryOnRequest(personPhotoId="p", garmentIds=["g"])
    g = Garment.model_construct(imageUrl="http://x/g.png")
    return req, g


def provider(handler, **kw) -> tryon.VertexTryOnProvider:  # type: ignore[no-untyped-def]
    p = tryon.VertexTryOnProvider(
        settings(**kw), client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )

    async def fake_image(url: str, s: Settings) -> bytes:
        return b"img"

    p._token = lambda: "tok"  # type: ignore[method-assign]
    return p


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_image(url: str, s: Settings) -> bytes:
        return b"img"

    monkeypatch.setattr(tryon, "fetch_image", fake_image)


def rendered() -> str:
    return base64.b64encode(png((9, 9, 9), (300, 400))).decode()


async def test_render_uses_person_and_garment_images() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.read()
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"predictions": [{"mimeType": "image/png", "bytesBase64Encoded": rendered()}]})

    req, g = req_and_garment()
    out = await provider(handler).render("http://x/p.png", [g], req)
    assert out.startswith("data:image/png;base64,") and seen["auth"] == "Bearer tok"
    assert seen["body"].count(base64.b64encode(b"img")) == 2  # person + one garment


async def test_retries_transient_failures_then_succeeds() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503 if len(calls) == 1 else 429)
        return httpx.Response(200, json={"predictions": [{"bytesBase64Encoded": rendered()}]})

    req, g = req_and_garment()
    assert (await provider(handler).render("http://x/p.png", [g], req)).startswith("data:image/png")
    assert len(calls) == 3


async def test_gives_up_with_clear_errors() -> None:
    req, g = req_and_garment()

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("secret https://signed?sig=abc")

    with pytest.raises(tryon.TryOnProviderError) as e:
        await provider(timeout).render("http://x/p.png", [g], req)
    assert e.value.status == 504 and "sig=" not in str(e.value)

    with pytest.raises(tryon.TryOnProviderError) as e:
        await provider(lambda r: httpx.Response(500), tryon_max_retries=1).render("http://x/p.png", [g], req)
    assert e.value.status == 503

    with pytest.raises(tryon.TryOnProviderError) as e:  # 4xx is not retried
        await provider(lambda r: httpx.Response(400, text="bad")).render("http://x/p.png", [g], req)
    assert e.value.status == 502

    with pytest.raises(tryon.TryOnProviderError) as e:  # safety filter: no predictions
        await provider(lambda r: httpx.Response(200, json={})).render("http://x/p.png", [g], req)
    assert e.value.status == 422


async def test_unloadable_photo_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    async def none(url: str, s: Settings) -> None:
        return None

    monkeypatch.setattr(tryon, "fetch_image", none)
    req, g = req_and_garment()
    with pytest.raises(tryon.TryOnProviderError) as e:
        await provider(lambda r: httpx.Response(200)).render("http://x/p.png", [g], req)
    assert e.value.status == 422


class FakeVertex:
    async def render(self, person_url, garments, req):  # type: ignore[no-untyped-def]
        return "data:image/png;base64," + rendered()


def test_try_on_stores_render_privately_and_returns_a_link(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    monkeypatch.setattr(tryon, "get_provider", lambda s: FakeVertex())
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).json()
    assert not res["imageUrl"].startswith("data:") and "/renders/" in res["imageUrl"]
    got = TestClient(app).get(res["imageUrl"].replace("http://localhost:8000", ""))
    assert got.status_code == 200 and got.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(got.content)).size == (300, 400)
    assert client.get("/renders/not-a-uuid/image").status_code == 404


def test_provider_failure_is_a_clean_http_error(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class Down:
        async def render(self, person_url, garments, req):  # type: ignore[no-untyped-def]
            raise tryon.TryOnProviderError("The try-on service took too long. Please try again.", 504)

    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    monkeypatch.setattr(tryon, "get_provider", lambda s: Down())
    r = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]})
    assert r.status_code == 504 and "too long" in r.json()["detail"]


def test_unreadable_render_is_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class Junk:
        async def render(self, person_url, garments, req):  # type: ignore[no-untyped-def]
            return "data:image/png;base64," + base64.b64encode(b"not an image").decode()

    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    monkeypatch.setattr(tryon, "get_provider", lambda s: Junk())
    assert client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}).status_code == 502


def test_latency_tracker_p95() -> None:
    t = tryon.LatencyTracker()
    assert t.snapshot() == {"samples": 0, "p50Ms": None, "p95Ms": None}
    for i in range(1, 101):
        t.record(i / 1000)
    assert t.snapshot() == {"samples": 100, "p50Ms": 50, "p95Ms": 95}


def test_provider_is_selected_by_setting() -> None:
    assert isinstance(tryon.get_provider(Settings(tryon_provider="mock")), tryon.MockProvider)
    assert isinstance(tryon.get_provider(settings()), tryon.VertexTryOnProvider)
