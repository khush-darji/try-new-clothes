"""TNC-24: SMPL-X shape fit is cached, refit only on photo/measurement change, and system-owned."""

import io

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.services import body_shape
from tests.conftest import sql


def figure(waist: int = 40) -> bytes:
    """Plain full-length stick figure on a white background (no real person)."""
    img = Image.new("RGB", (300, 600), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((130, 20, 170, 70), fill=(40, 40, 40))
    d.polygon([(90, 100), (210, 100), (150 + waist, 260), (150 - waist, 260)], fill=(40, 40, 40))
    d.rectangle((110, 260, 190, 300), fill=(40, 40, 40))
    d.rectangle((115, 300, 145, 570), fill=(40, 40, 40))
    d.rectangle((155, 300, 185, 570), fill=(40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def upload(client: TestClient, data: bytes) -> str:
    r = client.post("/photos", content=data, headers={"content-type": "image/png"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_fit_needs_something_to_fit(client: TestClient) -> None:
    assert client.post("/me/body-profile/fit").status_code == 422
    assert client.get("/me/body-profile").json()["shape"] is None


def test_fit_requires_photo_consent() -> None:
    from app.main import app

    c = TestClient(app)  # no consent given
    c.put("/me/body-profile", json={"heightCm": 170})
    assert c.post("/me/body-profile/fit").status_code == 403


def test_fit_from_height_and_measurements(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 180, "measurements": {"waistCm": 80, "hipCm": 100}})
    r = client.post("/me/body-profile/fit")
    assert r.status_code == 200, r.text
    shape = r.json()["shape"]
    assert len(shape["betas"]) == body_shape.N_BETAS
    assert shape["betas"][0] == 1.0 and shape["method"] == "basic" and shape["stale"] is False
    assert all(abs(b) <= body_shape.BETA_LIMIT for b in shape["betas"])


def test_fit_is_cached_until_inputs_change(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 170})
    first = client.post("/me/body-profile/fit").json()["shape"]
    again = client.post("/me/body-profile/fit").json()["shape"]
    assert again["fittedAt"] == first["fittedAt"]  # no refit

    r = client.put("/me/body-profile", json={"heightCm": 185})
    assert r.json()["shape"]["stale"] is True  # old fit kept, flagged stale
    assert r.json()["shape"]["betas"] == first["betas"]
    refit = client.post("/me/body-profile/fit").json()["shape"]
    assert refit["betas"][0] == 1.5 and refit["stale"] is False and refit["fittedAt"] != first["fittedAt"]


def test_changing_default_photo_marks_fit_stale(client: TestClient) -> None:
    upload(client, figure())
    assert client.post("/me/body-profile/fit").status_code == 200
    second = upload(client, figure(waist=20))
    assert client.get("/me/body-profile").json()["shape"]["stale"] is False  # default unchanged
    client.post(f"/photos/{second}/default")
    assert client.get("/me/body-profile").json()["shape"]["stale"] is True
    refit = client.post("/me/body-profile/fit").json()["shape"]
    assert refit["stale"] is False


def test_shape_is_system_owned(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 170})
    client.post("/me/body-profile/fit")
    before = sql("SELECT shape_betas FROM body_profiles")
    client.put("/me/body-profile", json={"heightCm": 170, "shape": {"betas": [3] * 10, "method": "x", "fittedAt": "x"}})
    assert sql("SELECT shape_betas FROM body_profiles") == before


def test_shape_is_private_to_the_user_and_deleted_with_account(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 170})
    client.post("/me/body-profile/fit")
    assert client.delete("/me").status_code == 204
    assert sql("SELECT count(*) FROM body_profiles") == [(0,)]


def test_unconfigured_smplx_is_a_clean_503(client: TestClient, monkeypatch) -> None:
    from app.config import get_settings

    client.put("/me/body-profile", json={"heightCm": 170})
    monkeypatch.setattr(get_settings(), "body_fitter", "smplx")
    assert client.post("/me/body-profile/fit").status_code == 503
