"""Shape-locked re-posing (TNC-25).

The try-on render can be moved into a target pose. The generator is conditioned on the user's
fitted SMPL-X model (TNC-24): it receives the stored shape betas read-only plus a set of *pose*
parameters (axis-angle thetas for a few body joints). It never gets to choose the shape, and the
result is rejected if the shape it reports differs from the stored one. The face composite,
identity check and body-proportion check (TNC-20/21/26) run on the result afterwards.

Backends (``REPOSE_BACKEND``):
* ``basic`` (default): deterministic stand-in with no model. Returns the render unchanged
  (the mock provider's render is a catalogue image) and records the pose parameters it would use.
* ``generator``: reserved for a pose-conditioned image generator; raises ``ReposeUnavailable``
  until configured.
"""

import math
from dataclasses import dataclass
from typing import Protocol

# SMPL-X body joints we drive, as (x, y, z) axis-angle radians. Everything else stays at rest (0).
# "original" has no entry on purpose: the user's own pose is returned untouched.
_D = math.pi / 180
POSE_THETAS: dict[str, dict[str, tuple[float, float, float]]] = {
    "standing-front": {},  # canonical A/T-less rest pose facing the camera
    "standing-3q": {"pelvis": (0.0, 40 * _D, 0.0), "spine1": (0.0, 8 * _D, 0.0)},
    "walking": {
        "left_hip": (-25 * _D, 0.0, 0.0),
        "right_hip": (20 * _D, 0.0, 0.0),
        "left_knee": (5 * _D, 0.0, 0.0),
        "right_knee": (30 * _D, 0.0, 0.0),
        "left_shoulder": (15 * _D, 0.0, 0.0),
        "right_shoulder": (-15 * _D, 0.0, 0.0),
    },
    "sitting": {
        "left_hip": (-85 * _D, 0.0, 0.0),
        "right_hip": (-85 * _D, 0.0, 0.0),
        "left_knee": (85 * _D, 0.0, 0.0),
        "right_knee": (85 * _D, 0.0, 0.0),
    },
}
SUPPORTED_POSES = tuple(POSE_THETAS)


class ReposeUnavailable(RuntimeError):
    pass


class ShapeLockViolation(RuntimeError):
    """The generator returned a different body shape than the one it was given."""


@dataclass(frozen=True)
class ReposeResult:
    url: str
    betas: list[float]  # the shape the generator actually used; must equal the one it was given


class Reposer(Protocol):
    method: str

    async def repose(
        self, image_url: str, pose: dict[str, tuple[float, float, float]], betas: list[float]
    ) -> ReposeResult: ...


class BasicReposer:
    method = "basic"

    async def repose(
        self, image_url: str, pose: dict[str, tuple[float, float, float]], betas: list[float]
    ) -> ReposeResult:
        return ReposeResult(url=image_url, betas=list(betas))


class GeneratorReposer:
    method = "generator"

    async def repose(
        self, image_url: str, pose: dict[str, tuple[float, float, float]], betas: list[float]
    ) -> ReposeResult:
        raise ReposeUnavailable("Re-posing is not configured (set REPOSE_BACKEND=generator and its credentials)")


def get_reposer(kind: str) -> Reposer:
    return GeneratorReposer() if kind == "generator" else BasicReposer()


def pose_params(pose: str) -> dict[str, tuple[float, float, float]] | None:
    """Pose thetas for a supported pose; None for "original" / "custom" (nothing to change)."""
    return POSE_THETAS.get(pose)


def assert_shape_locked(stored: list[float], used: list[float], tol: float = 1e-6) -> None:
    if len(stored) != len(used) or any(abs(a - b) > tol for a, b in zip(stored, used, strict=True)):
        raise ShapeLockViolation("re-pose changed the body shape")


async def repose(reposer: Reposer, image_url: str, pose: str, betas: list[float]) -> str:
    """Move ``image_url`` into ``pose`` with the body shape locked to ``betas``. Returns the new image URL."""
    thetas = pose_params(pose)
    if thetas is None:
        return image_url
    result = await reposer.repose(image_url, thetas, list(betas))
    assert_shape_locked(betas, result.betas)
    return result.url
