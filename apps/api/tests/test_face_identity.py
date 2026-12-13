"""TNC-20: face identity check: score, one composite retry, clear rejection."""

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.services import face_identity as fi
from app.services import tryon


def _portrait(face: int = 200, size: int = 200, shirt: tuple[int, int, int] = (200, 30, 30)) -> bytes:
    img = Image.new("RGB", (size, size * 2), (230, 230, 230))
    d = ImageDraw.Draw(img)
    w = size
    # face region: two eyes and a mouth on a skin-tone patch inside FACE_BOX
    d.rectangle((0.30 * w, 0.04 * w * 2, 0.70 * w, 0.30 * w * 2), fill=(face, 160, 140))
    d.rectangle((0.38 * w, 0.12 * w * 2, 0.45 * w, 0.15 * w * 2), fill=(20, 20, 20))
    d.rectangle((0.55 * w, 0.12 * w * 2, 0.62 * w, 0.15 * w * 2), fill=(20, 20, 20))
    d.rectangle((0.42 * w, 0.22 * w * 2, 0.58 * w, 0.24 * w * 2), fill=(120, 40, 40))
    d.rectangle((0.2 * w, 0.4 * w * 2, 0.8 * w, 0.9 * w * 2), fill=shirt)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _data_url(b: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(b).decode()


def test_same_face_new_shirt_scores_high() -> None:
    a, b = _portrait(), _portrait(shirt=(30, 30, 200))
    assert fi.similarity_from_bytes("basic", a, b) > 0.95


def test_changed_face_scores_low() -> None:
    img = Image.open(io.BytesIO(_portrait()))
    ImageDraw.Draw(img).rectangle((60, 30, 140, 120), fill=(30, 30, 30))
    img.paste(Image.effect_noise(img.size, 80).convert("RGB").crop((0, 0, 80, 90)), (60, 30))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    assert fi.similarity_from_bytes("basic", _portrait(), buf.getvalue()) < 0.85


def test_off_is_always_one_and_cosine_edges() -> None:
    assert fi.similarity_from_bytes("off", b"x", b"y") == 1.0
    assert fi.cosine([0.0, 0.0], [1.0, 1.0]) == 0.0
    assert fi.cosine([1.0, 0.0], [-1.0, 0.0]) == -1.0


async def test_unreadable_image_counts_as_mismatch() -> None:
    assert await fi.score("basic", _data_url(b"not an image"), _data_url(_portrait())) == 0.0


def test_composite_restores_the_face_and_keeps_the_clothes() -> None:
    src = _portrait()
    bad = Image.open(io.BytesIO(_portrait(shirt=(30, 200, 30))))
    ImageDraw.Draw(bad).rectangle((60, 30, 140, 120), fill=(10, 10, 10))
    buf = io.BytesIO()
    bad.save(buf, "PNG")
    before = fi.similarity_from_bytes("basic", src, buf.getvalue())
    fixed = fi.composite_face(src, buf.getvalue())
    assert fi.similarity_from_bytes("basic", src, fixed) > max(before, 0.85)
    px = Image.open(io.BytesIO(fixed)).convert("RGB").getpixel((100, 260))  # shirt area
    assert px == (30, 200, 30)


def test_default_checker_follows_the_provider() -> None:
    assert Settings(tryon_provider="mock").effective_identity_checker == "off"
    assert Settings(tryon_provider="vertex", google_cloud_project="p").effective_identity_checker == "basic"
    assert Settings(identity_checker="insightface").effective_identity_checker == "insightface"


def _garment(client: TestClient) -> str:
    return str(
        client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()[
            "id"
        ]
    )


def test_low_score_is_retried_with_composite_then_accepted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    scores = iter([0.4, 0.93])
    calls: list[str] = []

    async def fake_score(*_a: object) -> float:
        return next(scores)

    async def fake_composite(_s: str, _r: str) -> str:
        calls.append("composite")
        return "data:image/png;base64,AAAA"

    monkeypatch.setattr(tryon, "identity_score", fake_score)
    monkeypatch.setattr(tryon, "face_composite", fake_composite)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert calls == ["composite"]
    assert body["imageUrl"] == "data:image/png;base64,AAAA"
    assert body["identityScore"] == pytest.approx(0.93)


def test_still_low_after_composite_is_rejected_with_clear_message(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def low(*_a: object) -> float:
        return 0.2

    async def comp(_s: str, _r: str) -> str:
        return "data:image/png;base64,AAAA"

    monkeypatch.setattr(tryon, "identity_score", low)
    monkeypatch.setattr(tryon, "face_composite", comp)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]})
    assert res.status_code == 409
    assert "face" in res.json()["detail"].lower()
    assert client.get("/looks").status_code == 200


# --- TNC-21: always-on feathered composite and light makeup -------------------------------------


def _px(data: bytes, x: float, y: float) -> tuple[int, int, int]:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    return img.getpixel((int(x * img.width), int(y * img.height)))  # type: ignore[return-value]


def test_composite_is_feathered_and_restores_the_face() -> None:
    src = _portrait()
    drifted = Image.open(io.BytesIO(_portrait(shirt=(30, 30, 200)))).convert("RGB")
    ImageDraw.Draw(drifted).rectangle((60, 16, 140, 120), fill=(30, 30, 30))
    buf = io.BytesIO()
    drifted.save(buf, "PNG")
    out = fi.composite_face(src, buf.getvalue())
    assert fi.similarity_from_bytes("basic", src, out) > 0.95
    # shirt untouched; box corner (outside the ellipse) is not a hard-pasted square
    assert _px(out, 0.5, 0.65) == (30, 30, 200)
    assert _px(out, 0.301, 0.041) != _px(src, 0.301, 0.041)


def test_light_makeup_changes_colour_only() -> None:
    src = _portrait()
    out = fi.apply_light_makeup(src)
    assert out != src
    assert Image.open(io.BytesIO(out)).size == Image.open(io.BytesIO(src)).size
    # outside the face box nothing changes
    assert _px(out, 0.5, 0.65) == _px(src, 0.5, 0.65)
    assert _px(out, 0.05, 0.5) == _px(src, 0.05, 0.5)
    # facial geometry is unchanged: identity similarity stays far above the threshold
    assert fi.similarity_from_bytes("basic", src, out) > 0.9


def test_effective_face_composite_default_follows_identity_checker() -> None:
    assert Settings(tryon_provider="mock").effective_face_composite is False
    assert Settings(tryon_provider="vertex", google_cloud_project="p").effective_face_composite is True
    assert Settings(tryon_provider="mock", face_composite=True).effective_face_composite is True


def test_try_on_composites_every_render_then_applies_makeup(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []

    async def comp(_s: str, _r: str) -> str:
        order.append("composite")
        return "data:image/png;base64,AAAA"

    async def score(*_a: object) -> float:
        order.append("score")
        return 0.99

    async def makeup(_u: str) -> str:
        order.append("makeup")
        return "data:image/png;base64,BBBB"

    monkeypatch.setattr(tryon, "face_composite", comp)
    monkeypatch.setattr(tryon, "identity_score", score)
    monkeypatch.setattr(tryon, "light_makeup", makeup)
    monkeypatch.setenv("FACE_COMPOSITE", "true")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        res = client.post(
            "/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)], "makeup": "light"}
        )
        assert res.status_code == 200, res.text
        assert order == ["composite", "score", "makeup"]
        assert res.json()["imageUrl"] == "data:image/png;base64,BBBB"
        assert res.json()["request"]["makeup"] == "light"
    finally:
        get_settings.cache_clear()


def test_makeup_none_skips_makeup(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(_u: str) -> str:
        raise AssertionError("makeup must not run by default")

    monkeypatch.setattr(tryon, "light_makeup", boom)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]})
    assert res.status_code == 200, res.text
