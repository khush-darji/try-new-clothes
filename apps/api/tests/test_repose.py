"""TNC-25: re-pose changes pose parameters only; the stored body shape is locked."""

import pytest
from fastapi.testclient import TestClient

from app.services import repose
from tests.test_body_proportions import _garment


def test_supported_poses_have_pose_params_and_original_has_none() -> None:
    assert set(repose.SUPPORTED_POSES) == {"standing-front", "standing-3q", "walking", "sitting"}
    assert repose.pose_params("original") is None
    assert repose.pose_params("walking")


def test_pose_params_contain_no_shape() -> None:
    for pose in repose.SUPPORTED_POSES:
        for joint in repose.POSE_THETAS[pose]:
            assert "beta" not in joint and "shape" not in joint


@pytest.mark.asyncio
async def test_original_pose_returns_the_image_unchanged() -> None:
    class Boom:
        method = "boom"

        async def repose(self, *_a: object) -> repose.ReposeResult:
            raise AssertionError("must not be called")

    assert await repose.repose(Boom(), "u", "original", [0.0] * 10) == "u"


@pytest.mark.asyncio
async def test_generator_receives_stored_betas_and_target_pose() -> None:
    seen: dict[str, object] = {}

    class Spy:
        method = "spy"

        async def repose(self, url: str, pose: dict, betas: list[float]) -> repose.ReposeResult:  # type: ignore[type-arg]
            seen.update(url=url, pose=pose, betas=betas)
            return repose.ReposeResult("out", betas)

    out = await repose.repose(Spy(), "in", "sitting", [0.5, -1.0])
    assert out == "out" and seen["betas"] == [0.5, -1.0] and "left_knee" in seen["pose"]  # type: ignore[operator]


@pytest.mark.asyncio
async def test_a_generator_that_changes_the_shape_is_rejected() -> None:
    class Slimmer:
        method = "slim"

        async def repose(self, url: str, pose: dict, betas: list[float]) -> repose.ReposeResult:  # type: ignore[type-arg]
            return repose.ReposeResult(url, [b * 0.9 for b in betas])

    with pytest.raises(repose.ShapeLockViolation):
        await repose.repose(Slimmer(), "in", "walking", [1.0, 2.0])


def test_try_on_with_a_pose_runs_the_reposer_with_the_stored_shape(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.put("/me/body-profile", json={"heightCm": 185}).status_code == 200
    assert client.post("/me/body-profile/fit").status_code == 200
    stored = client.get("/me/body-profile").json()["shape"]["betas"]
    calls: list[tuple[str, list[float]]] = []

    async def fake(_r: object, url: str, pose: str, betas: list[float]) -> str:
        calls.append((pose, betas))
        return url

    monkeypatch.setattr(repose, "repose", fake)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)], "pose": "walking"})
    assert res.status_code == 200, res.text
    assert calls == [("walking", stored)]
    assert res.json()["request"]["pose"] == "walking"


def test_try_on_in_original_pose_skips_reposing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(*_a: object) -> str:
        raise AssertionError("must not re-pose")

    monkeypatch.setattr(repose, "repose", fake)
    assert client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)]}).status_code == 200


def test_try_on_without_a_body_profile_still_works_with_a_pose(client: TestClient) -> None:
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)], "pose": "sitting"})
    assert res.status_code == 200, res.text


def test_shape_lock_violation_is_a_409(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def bad(*_a: object) -> str:
        raise repose.ShapeLockViolation("x")

    monkeypatch.setattr(repose, "repose", bad)
    res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)], "pose": "walking"})
    assert res.status_code == 409 and "body shape" in res.text


def test_unconfigured_generator_is_a_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(update={"repose_backend": "generator"})
    try:
        res = client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [_garment(client)], "pose": "walking"})
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert res.status_code == 503
