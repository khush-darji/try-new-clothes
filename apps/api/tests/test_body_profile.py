"""TNC-13: body profile is optional, validated, per-user, and the stylist never comments on size."""

from fastapi.testclient import TestClient

from app.services import stylist
from tests.conftest import sql

EMPTY = {"heightCm": None, "measurements": {"chestCm": None, "waistCm": None, "hipCm": None}}


def test_profile_is_empty_by_default(client: TestClient) -> None:
    r = client.get("/me/body-profile")
    assert r.status_code == 200
    body = r.json()
    assert {k: body[k] for k in ("heightCm", "measurements")} == EMPTY
    assert body["shapeModelUrl"] is None


def test_save_and_update_profile(client: TestClient) -> None:
    r = client.put("/me/body-profile", json={"heightCm": 172.4, "measurements": {"chestCm": 96, "waistCm": 80}})
    assert r.status_code == 200, r.text
    assert r.json()["heightCm"] == 172.4
    assert r.json()["measurements"] == {"chestCm": 96.0, "waistCm": 80.0, "hipCm": None}
    assert client.get("/me/body-profile").json()["measurements"]["chestCm"] == 96.0

    # Clearing a value stores NULL; only one row per user.
    client.put("/me/body-profile", json={"heightCm": 172.4, "measurements": {"chestCm": None}})
    assert client.get("/me/body-profile").json()["measurements"]["chestCm"] is None
    assert sql("SELECT count(*) FROM body_profiles") == [(1,)]


def test_out_of_range_values_are_rejected(client: TestClient) -> None:
    for bad in ({"heightCm": 20}, {"heightCm": 400}, {"measurements": {"waistCm": 5}}, {"measurements": {"hipCm": -1}}):
        assert client.put("/me/body-profile", json=bad).status_code == 422, bad
    assert sql("SELECT count(*) FROM body_profiles") == [(0,)]


def test_shape_model_is_system_owned(client: TestClient) -> None:
    """Users can't set or overwrite the fitted body shape."""
    client.put("/me/body-profile", json={"heightCm": 170})
    sql("UPDATE body_profiles SET shape_model_url = 'https://models.test/shape.npz'")
    r = client.put("/me/body-profile", json={"heightCm": 171, "shapeModelUrl": "https://evil.test/x"})
    assert r.status_code == 200
    assert r.json()["shapeModelUrl"] == "https://models.test/shape.npz"


def test_stylist_is_told_never_to_comment_on_body_size() -> None:
    assert "Never comment on the wearer's body size" in stylist.SYSTEM
