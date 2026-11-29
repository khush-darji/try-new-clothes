from fastapi.testclient import TestClient

from app import store
from app.config import Settings, get_settings
from app.main import app
from app.models import Garment

app.dependency_overrides[get_settings] = lambda: Settings(anthropic_api_key=None, tryon_provider="mock")
client = TestClient(app)


def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_try_on_and_suggest_with_mock_providers() -> None:
    g = Garment(imageUrl="https://example.com/tee.jpg", title="White tee")
    store.garments[g.id] = g

    r = client.post("/try-on", json={"personPhotoId": "p1", "garmentIds": [g.id]})
    assert r.status_code == 200
    assert r.json()["identityScore"] >= 0.85

    s = client.post("/suggestions", json={"garmentId": g.id})
    assert s.status_code == 200
    kinds = {i["kind"] for i in s.json()["items"]}
    assert {"bottom", "shoes", "hairstyle"} <= kinds


def test_save_and_list_looks() -> None:
    r = client.post("/looks", json={"name": "Summer casual", "garmentIds": ["a"], "tryOnResultIds": []})
    assert r.status_code == 200
    assert any(l["name"] == "Summer casual" for l in client.get("/looks").json())
