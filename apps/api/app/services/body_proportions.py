"""Body-proportion check for try-on renders (TNC-26).

Product invariant: pose may change, body size and shape may not. We measure scale-free silhouette
ratios (shoulder, waist and hip width relative to each other, torso and leg length relative to the
full height) in the source photo and in the render, and reject renders where any ratio moved by
more than the tolerance (default 3%).

The ``basic`` backend is Pillow only: the figure is separated from a flat background by colour
distance to the image border, then measured row by row. It needs a plain, full-length photo and
reports ``None`` (check skipped) when no usable silhouette is found. A pose-keypoint backend can
replace ``measure`` later. Photos are processed in memory; only the numeric metric is ever logged.
"""

import logging
from dataclasses import dataclass

from PIL import Image, ImageFilter

from app.services.face_identity import _open, load_image_bytes

log = logging.getLogger(__name__)

_WORK = 256  # silhouette is measured on a copy scaled to this height
RATIO_NAMES = ("shoulder_hip", "waist_hip", "torso_height", "leg_height")


@dataclass(frozen=True)
class Proportions:
    shoulder_hip: float
    waist_hip: float
    torso_height: float
    leg_height: float

    def as_dict(self) -> dict[str, float]:
        return {n: getattr(self, n) for n in RATIO_NAMES}


def _silhouette(img: Image.Image) -> Image.Image | None:
    """Binary mask (255 = figure) of ``img`` scaled to ``_WORK`` high; None when there is no clear figure."""
    w, h = img.size
    img = img.resize((max(8, round(w * _WORK / h)), _WORK), Image.Resampling.BILINEAR).filter(
        ImageFilter.GaussianBlur(1)
    )
    sw, sh = img.size
    px = img.load()
    border = [px[x, y] for x in (0, sw - 1) for y in range(0, sh, 4)] + [px[x, 0] for x in range(0, sw, 4)]
    bg = tuple(sorted(c[i] for c in border)[len(border) // 2] for i in range(3))
    mask = Image.new("L", img.size, 0)
    mp = mask.load()
    for y in range(sh):
        for x in range(sw):
            p = px[x, y]
            if sum(abs(p[i] - bg[i]) for i in range(3)) > 60:
                mp[x, y] = 255
    return mask


def _row_widths(mask: Image.Image) -> list[int]:
    w, h = mask.size
    mp = mask.load()
    widths = []
    for y in range(h):
        xs = [x for x in range(w) if mp[x, y]]
        widths.append(xs[-1] - xs[0] + 1 if xs else 0)
    return widths


def _smooth(v: list[int], k: int = 2) -> list[float]:
    return [sum(v[max(0, i - k) : i + k + 1]) / len(v[max(0, i - k) : i + k + 1]) for i in range(len(v))]


def measure(image: bytes) -> Proportions | None:
    """Scale-free silhouette ratios, or None when no full-length figure can be found."""
    mask = _silhouette(_open(image))
    if mask is None:
        return None
    widths = _row_widths(mask)
    rows = [y for y, w in enumerate(widths) if w > 0]
    if len(rows) < 64:
        return None
    top, bottom = rows[0], rows[-1]
    height = bottom - top + 1
    if height < 0.5 * len(widths):  # not a full-length figure
        return None
    wd = _smooth(widths)
    at = lambda f: int(top + f * height)
    head = sorted(wd[at(0.02) : at(0.12)] or [0.0])[len(wd[at(0.02) : at(0.12)] or [0.0]) // 2]
    # shoulders: first row below the head where the width clearly exceeds the head width
    sy = next((y for y in range(at(0.10), at(0.35)) if wd[y] > 1.5 * max(head, 1.0)), None)
    if sy is None:
        return None
    sy = min(sy + max(2, height // 40), at(0.35))  # step onto the shoulder line
    hy = max(range(at(0.45), at(0.62)), key=lambda y: wd[y])  # widest row of the hips
    if hy <= sy + 8:
        return None
    wy = min(range(sy + (hy - sy) // 3, hy), key=lambda y: wd[y])  # narrowest row between
    hip = wd[hy]
    if hip <= 0:
        return None
    return Proportions(
        shoulder_hip=wd[sy] / hip,
        waist_hip=wd[wy] / hip,
        torso_height=(hy - sy) / height,
        leg_height=(bottom - hy) / height,
    )


def max_deviation(a: Proportions, b: Proportions) -> float:
    """Largest relative difference between any pair of ratios (0.03 means 3%)."""
    da, db = a.as_dict(), b.as_dict()
    return max(abs(db[n] - da[n]) / da[n] for n in RATIO_NAMES if da[n] > 0)


def deviation_from_bytes(kind: str, source: bytes, render: bytes) -> float | None:
    """Max ratio deviation between source and render; None when the check is off or can't measure."""
    if kind == "off":
        return None
    a, b = measure(source), measure(render)
    if a is None or b is None:
        return None
    return max_deviation(a, b)


async def deviation(kind: str, source_url: str, render_url: str) -> float | None:
    """Async wrapper over URLs. Unreadable images skip the check (the identity check covers them)."""
    if kind == "off":
        return None
    try:
        dev = deviation_from_bytes(kind, await load_image_bytes(source_url), await load_image_bytes(render_url))
    except Exception:  # noqa: BLE001 - never leak URLs or bytes
        return None
    log.info("body_proportion_deviation=%s", "n/a" if dev is None else f"{dev:.4f}")
    return dev
