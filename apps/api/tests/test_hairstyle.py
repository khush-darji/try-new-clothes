"""TNC-32: hairstyle preview edits the hair only; face and body stay as they are."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.main import app
from app.services import face_identity, hairstyle
from tests.test_photos import add
from tests.test_uploads import png


def _portrait() -> bytes:
    """Dark 'hair' at the top, skin-toned face box, light background."""
    img = Image.new("RGB", (300, 400), (235, 235, 235))
    for x in range(60, 240):
        for y in range(50):
            img.putpixel((x, y), (40, 30, 25))
    for x in range(95, 205):
        for y in range(25, 110):
            img.putpixel((x, y), (200, 160, 130))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def portrait(monkeypatch: pytest.MonkeyPatch) -> bytes:
    data = _portrait()

    async def load(_url: str) -> bytes:
        return data

    monkeypatch.setattr(face_identity, "load_image_bytes", load)
    return data


def _px(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


@pytest.mark.asyncio
async def test_only_the_hair_region_changes_and_the_face_box_is_identical(portrait: bytes) -> None:
    url = await hairstyle.preview(hairstyle.BasicHairEditor(), "u", "Textured crop")
    out = _px(__import__("base64").b64decode(url.split(",", 1)[1]))
    src = _px(portrait)
    assert out.size == src.size
    fx0, fy0, fx1, fy1 = (v * s for v, s in zip(face_identity.FACE_BOX, (300, 400, 300, 400), strict=True))
    box = (int(fx0 + 6), int(fy0 + 6), int(fx1 - 6), int(fy1 - 6))  # inside the thin blend band
    assert out.crop(box).tobytes() == src.crop(box).tobytes()  # face untouched
    assert out.getpixel((150, 380)) == src.getpixel((150, 380))  # body/background untouched
    assert out.tobytes() != src.tobytes()  # the hair did change


@pytest.mark.asyncio
async def test_different_styles_give_different_results(portrait: bytes) -> None:
    a = await hairstyle.preview(hairstyle.BasicHairEditor(), "u", "Textured crop")
    b = await hairstyle.preview(hairstyle.BasicHairEditor(), "u", "Long layers")
    assert a != b


def test_preview_endpoint_returns_original_and_new(client: TestClient, portrait: bytes) -> None:
    photo = add(client).json()
    res = client.post("/hairstyle-preview", json={"personPhotoId": photo["id"], "hairstyle": "Textured crop"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["hairstyle"] == "Textured crop"
    assert body["imageUrl"].startswith("data:image/png;base64,")
    assert body["originalImageUrl"] != body["imageUrl"] and "/photos/" in body["originalImageUrl"]
    assert body["identityScore"] >= 0.85


def test_preview_requires_consent_and_a_photo(client: TestClient, portrait: bytes) -> None:
    assert client.post("/hairstyle-preview", json={"personPhotoId": "nope", "hairstyle": "Bob"}).status_code == 404
    photo = add(client).json()
    client.delete("/me/photo-consent")
    res = client.post("/hairstyle-preview", json={"personPhotoId": photo["id"], "hairstyle": "Bob"})
    assert res.status_code == 403


def test_a_render_that_drifts_from_my_face_is_rejected(client: TestClient, portrait: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import tryon

    async def low(*_a: object) -> float:
        return 0.2

    monkeypatch.setattr(tryon, "identity_score", low)
    photo = add(client).json()
    res = client.post("/hairstyle-preview", json={"personPhotoId": photo["id"], "hairstyle": "Bob"})
    assert res.status_code == 409 and "face" in res.text


def test_unconfigured_generator_is_a_503(client: TestClient, portrait: bytes) -> None:
    photo = add(client).json()
    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(update={"hair_backend": "generator"})
    try:
        res = client.post("/hairstyle-preview", json={"personPhotoId": photo["id"], "hairstyle": "Bob"})
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert res.status_code == 503


def test_unreadable_photo_is_a_422(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def load(_url: str) -> bytes:
        return b"not an image"

    monkeypatch.setattr(face_identity, "load_image_bytes", load)
    photo = client.post("/photos", content=png(size=(300, 400)), headers={"content-type": "image/png"}).json()
    res = client.post("/hairstyle-preview", json={"personPhotoId": photo["id"], "hairstyle": "Bob"})
    assert res.status_code == 422
