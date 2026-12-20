"""Per-user body shape fit (TNC-24).

Estimates SMPL-X shape coefficients (betas) once from the default photo plus height and
measurements when present, and caches them on the body profile. They are refit only when the
default photo or the measurements change (``fit_key``); every later pipeline step (re-pose,
try-on, AR/VR export) reads them and never writes them. Photos are processed in memory only.

Backends (``BODY_FITTER``):
* ``basic`` (default): Pillow silhouette ratios + height/measurements mapped to the first betas.
  Deterministic, no model download. Falls back to measurements only when no silhouette is found.
* ``smplx``: reserved for a real SMPL-X fit (needs model files and licence); raises
  ``FitterUnavailable`` until configured.
"""

import hashlib
import logging
from typing import Protocol

from app.services.body_proportions import measure

log = logging.getLogger(__name__)

N_BETAS = 10
BETA_LIMIT = 3.0  # SMPL-X shapes beyond +-3 sigma are implausible


class FitterUnavailable(RuntimeError):
    pass


class NothingToFit(ValueError):
    """No photo and no measurements, so there is nothing to estimate from."""


class ShapeFitter(Protocol):
    method: str

    def fit(self, photo: bytes | None, height_cm: float | None, measurements: dict[str, float | None]) -> list[float]: ...


def _clamp(v: float) -> float:
    return round(max(-BETA_LIMIT, min(BETA_LIMIT, v)), 4)


class BasicFitter:
    method = "basic"

    def fit(self, photo: bytes | None, height_cm: float | None, measurements: dict[str, float | None]) -> list[float]:
        betas = [0.0] * N_BETAS
        if height_cm is not None:
            betas[0] = _clamp((height_cm - 170.0) / 10.0)  # beta0 ~ overall size / height
        chest, waist, hip = (measurements.get(k) for k in ("chestCm", "waistCm", "hipCm"))
        if waist and hip:
            betas[1] = _clamp((waist / hip - 0.85) / 0.08)  # beta1 ~ waist-to-hip fullness
        if chest and hip:
            betas[2] = _clamp((chest / hip - 1.0) / 0.1)
        props = measure(photo) if photo else None
        if props is not None:
            if not (waist and hip):
                betas[1] = _clamp((props.waist_hip - 0.85) / 0.08)
            if not (chest and hip):
                betas[2] = _clamp((props.shoulder_hip - 1.0) / 0.1)
            betas[3] = _clamp((props.leg_height - 0.5) / 0.05)
            betas[4] = _clamp((props.torso_height - 0.3) / 0.05)
        return betas


class SmplxFitter:
    method = "smplx"

    def fit(self, photo: bytes | None, height_cm: float | None, measurements: dict[str, float | None]) -> list[float]:
        raise FitterUnavailable("SMPL-X fitting is not configured (set SMPLX_MODEL_DIR and install the model)")


def get_fitter(kind: str) -> ShapeFitter:
    if kind == "smplx":
        return SmplxFitter()
    return BasicFitter()


def fit_key(photo_id: str | None, height_cm: float | None, measurements: dict[str, float | None]) -> str:
    """Stable hash of everything a fit depends on; unchanged key means the cached fit is reused."""
    parts = [photo_id or "-", str(height_cm)] + [str(measurements.get(k)) for k in ("chestCm", "waistCm", "hipCm")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]
