"""TNC-26: body-proportion check: silhouette ratios, tolerance, rejection."""

import io
import logging

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.services import body_proportions as bp
from app.services import tryon


def _figure(shoulder: int = 90, waist: int = 60, hip: int = 80, legs: int = 160, size: int = 400) -> bytes:
    """Flat-background full-length figure: head, shoulders, waist, hips, two legs."""
    w, h = size, 300 + legs + 40  # canvas hugs the figure, as in a full-length photo
    img = Image.new("RGB", (w, h), (235, 235, 235))
    d = ImageDraw.Draw(img)
    c = w // 2
    col = (60, 60, 120)
    top = 40
    d.ellipse((c - 25, top, c + 25, top + 60), fill=col)  # head
    sy, wy, hy = top + 100, top + 190, top + 260
    d.polygon([(c - shoulder, sy), (c + shoulder, sy), (c + waist, wy), (c + hip, hy), (c - hip, hy), (c - waist, wy)], fill=col)
    d.rectangle((c - hip, hy, c - 8, hy + legs), fill=col)
    d.rectangle((c + 8, hy, c + hip, hy + legs), fill=col)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_same_body_different_scale_is_within_tolerance() -> None:
    small = _figure(size=400)
    img = Image.open(io.BytesIO(small)).resize((300, 600))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    dev = bp.deviation_from_bytes("basic", small, buf.getvalue())
    assert dev is not None and dev < 0.03


def test_wider_hips_exceed_tolerance() -> None:
    dev = bp.deviation_from_bytes("basic", _figure(), _figure(hip=100))
    assert dev is not None and dev > 0.03


def test_shorter_legs_exceed_tolerance() -> None:
    dev = bp.deviation_from_bytes("basic", _figure(), _figure(legs=110))
    assert dev is not None and dev > 0.03


def test_ratios_are_plausible() -> None:
    p = bp.measure(_figure())
    assert p is not None
    assert 0.9 < p.shoulder_hip < 1.4 and 0.5 < p.waist_hip < 0.9
    assert 0.1 < p.torso_height < 0.4 and 0.3 < p.leg_height < 0.6


def test_unmeasurable_images_skip_the_check() -> None:
    blank = io.BytesIO()
    Image.new("RGB", (100, 200), (200, 200, 200)).save(blank, "PNG")
    assert bp.measure(blank.getvalue()) is None
    assert bp.deviation_from_bytes("basic", blank.getvalue(), _figure()) is None
    assert bp.deviation_from_bytes("off", b"x", b"y") is None


async def test_deviation_logs_only_the_number(caplog: pytest.LogCaptureFixture) -> None:
    import base64

    url = "data:image/png;base64," + base64.b64encode(_figure()).decode()
    bp.log.disabled = False  # alembic's fileConfig (test setup) disables existing loggers
    with caplog.at_level(logging.INFO, logger="app.services.body_proportions"):
        dev = await bp.deviation("basic", url, url)
    assert dev == 0.0
    assert "body_proportion_deviation=0.0000" in caplog.text
    assert "base64" not in caplog.text


def test_default_checker_follows_the_provider() -> None:
    assert Settings(tryon_provider="mock").effective_body_checker == "off"
    assert Settings(tryon_provider="vertex", google_cloud_project="p").effective_body_checker == "basic"
    assert Settings(body_checker="basic").effective_body_checker == "basic"


def _garment(client: TestClient) -> str:
    res = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"})
    return str(res.json()["id"])


def test_try_on_rejects_a_render_that_changes_proportions(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def dev(*_a: object) -> float:
        return 0.08

    monkeypatch.setattr(tryon, "body_deviation", dev)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]})
    assert res.status_code == 409
    assert "proportions" in res.json()["detail"]


def test_try_on_accepts_a_render_within_tolerance(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def dev(*_a: object) -> float:
        return 0.01

    monkeypatch.setattr(tryon, "body_deviation", dev)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]})
    assert res.status_code == 200, res.text
