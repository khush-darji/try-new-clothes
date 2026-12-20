"""Garment meshes draped on the avatar (TNC-38).

* One template per kind of garment (t-shirt, shirt, pants, shorts, skirt, dress, jacket, shoes), picked from the
  garment's category and title. Each template is a swept tube (rings around the body) sized from the avatar's
  own joint positions, so it follows the locked body shape and never changes it.
* Draping is a light collision-aware relaxation, not a physics cloth sim: ring radii are smoothed (cloth hangs
  smoothly), then pushed outwards until every ring clears the body by its layer gap. Layers are ordered
  bottom/dress < top < outerwear, each with a larger gap, so an outer layer always sits outside the inner one
  (``check_layering``).
* The texture is the garment's normalised image, planar-projected from the front. Garments with no readable image
  get a flat colour. Photos and garment images are processed in memory; nothing is stored.

A real cloth simulation (e.g. a physics solver on an SMPL-X body) can replace ``drape`` later behind the same
``build_garment_mesh`` interface.
"""

import io
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.services.avatar import JOINTS, TEXTURE_SIZE, Part, _joint_positions, body_scales

SEGS = 28
# Distance (m) a layer keeps from the body surface: inner layers hug it, outer layers sit further out.
LAYER_GAP = {"bottom": 0.010, "dress": 0.012, "top": 0.022, "outerwear": 0.040, "shoes": 0.008}
LAYER_RANK = {"bottom": 0, "dress": 0, "top": 1, "outerwear": 2, "shoes": 3}
TEMPLATES = ("tshirt", "shirt", "pants", "shorts", "skirt", "dress", "jacket", "shoes")
_J = {name: i for i, (name, _) in enumerate(JOINTS)}


class UnsupportedGarment(ValueError):
    pass


@dataclass
class GarmentMesh:
    category: str
    template: str
    layer: int
    parts: list[Part]  # like avatar parts
    texture: bytes | None
    color: tuple[float, float, float, float]
    # (n_rings, SEGS+1) radii of the torso ring stack, used by check_layering
    torso_radii: np.ndarray | None = None
    torso_ys: np.ndarray | None = None


def template_for(category: str, title: str | None) -> str:
    """Which template a garment uses. Accessories have no mesh yet."""
    t = (title or "").lower()
    if category == "shoes":
        return "shoes"
    if category == "dress":
        return "dress"
    if category == "outerwear":
        return "jacket"
    if category == "bottom":
        if "skirt" in t:
            return "skirt"
        if "short" in t:
            return "shorts"
        return "pants"
    if category == "top":
        return "shirt" if any(w in t for w in ("shirt", "blouse", "button", "polo", "sweater", "jumper", "hoodie")) and "t-shirt" not in t and "tee" not in t else "tshirt"
    raise UnsupportedGarment(f"{category} has no 3D template yet")


class _Body:
    """Analytic body proxy matching ``avatar.build_parametric``: torso ellipsoids and tapered limbs."""

    def __init__(self, betas: list[float]) -> None:
        self.jp = _joint_positions(betas)
        s = body_scales(betas)
        self.k = s["height"] / 1.70
        k, jp = self.k, self.jp
        self.waist, self.chest = s["waist"], s["chest"]
        # (centre y, ry, rx, rz)
        self.ellipsoids = [
            ((jp[_J["pelvis"]][1] + jp[_J["spine"]][1]) / 2, 0.12 * k, 0.15 * self.waist * k, 0.10 * k),
            ((jp[_J["spine"]][1] + jp[_J["neck"]][1]) / 2, 0.16 * k, 0.17 * self.chest * k, 0.10 * k),
        ]

    def torso(self, y: float) -> tuple[float, float]:
        rx = rz = 0.0
        for cy, ry, ax, az in self.ellipsoids:
            d = (y - cy) / ry
            if abs(d) < 1:
                f = math.sqrt(1 - d * d)
                rx, rz = max(rx, ax * f), max(rz, az * f)
        # the ellipsoids pinch where they meet; the hips and waist are never narrower than a bridge between them
        lo = self.ellipsoids[0][0]
        if lo - self.ellipsoids[0][1] < y < self.ellipsoids[1][0]:
            rx, rz = max(rx, 0.13 * self.waist * self.k), max(rz, 0.085 * self.k)
        return rx, rz

    def limb(self, a: str, b: str, t: float, r0: float, r1: float) -> float:
        return (r0 + (r1 - r0) * t) * self.k


def _frame(axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ref = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(axis, ref)
    u /= np.linalg.norm(u)
    return u, np.cross(axis, u)


def _smooth(r: np.ndarray, passes: int = 3) -> np.ndarray:
    r = r.copy()
    for _ in range(passes):
        r[1:-1] = (r[:-2] + 2 * r[1:-1] + r[2:]) / 4
    return r


def drape(body_r: np.ndarray, ease: np.ndarray, gap: float) -> np.ndarray:
    """Relax then collide: smooth the cloth radii, then push every ring out to clear the body by ``gap``."""
    floor = body_r + gap
    out: np.ndarray = np.maximum(_smooth(body_r + ease, 4), floor)
    return out


def _sweep(
    centers: np.ndarray,
    radii_u: np.ndarray,
    radii_v: np.ndarray,
    joint_ids: list[int],
    uv_box: tuple[float, float, float, float],
    axis_hint: np.ndarray | None = None,
) -> Part:
    """Tube through ``centers`` (n,3) with elliptical rings; returns an avatar-style part."""
    n = len(centers)
    axis = axis_hint if axis_hint is not None else (centers[-1] - centers[0])
    axis = axis / max(float(np.linalg.norm(axis)), 1e-6)
    if abs(axis[1]) >= 0.9:  # near-vertical tube: x/z frame so the front is +z
        u, w = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    else:
        u, w = _frame(axis)
    v, nrm, uv, joints = [], [], [], []
    x0, x1, y0, y1 = uv_box
    for i in range(n):
        for j in range(SEGS + 1):
            a = 2 * math.pi * j / SEGS
            ca, sa = math.cos(a), math.sin(a)
            p = centers[i] + u * radii_u[i] * ca + w * radii_v[i] * sa
            v.append(p)
            nn = u * ca / max(radii_u[i], 1e-4) + w * sa / max(radii_v[i], 1e-4)
            nrm.append(nn / max(float(np.linalg.norm(nn)), 1e-6))
            uv.append([(p[0] - x0) / max(x1 - x0, 1e-4), 1 - (p[1] - y0) / max(y1 - y0, 1e-4)])
            joints.append(joint_ids[i])
    idx = []
    for i in range(n - 1):
        for j in range(SEGS):
            a, b = i * (SEGS + 1) + j, i * (SEGS + 1) + j + 1
            c, d = a + SEGS + 1, b + SEGS + 1
            idx += [a, c, b, b, c, d]
    return (
        np.array(v, dtype=np.float32), np.array(nrm, dtype=np.float32), np.clip(np.array(uv, dtype=np.float32), 0, 1),
        np.array(idx, dtype=np.uint32), np.array(joints, dtype=np.uint16),
    )  # fmt: skip


def _torso_tube(
    body: _Body, y_top: float, y_bottom: float, gap: float, flare: float, rings: int, joint_of: Callable[[float], int]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[int]]:
    ys = np.linspace(y_top, y_bottom, rings)
    # keep a neck/waist opening so the tube is never degenerate; the layer gap is added on top of it
    base = np.maximum(np.array([body.torso(float(y)) for y in ys]), 0.05 * body.k)
    t = np.linspace(0, 1, rings)
    ease_x = flare * t * body.k  # skirts and dresses flare towards the hem
    rx = drape(base[:, 0], ease_x + 0.004, gap)
    rz = drape(base[:, 1], ease_x + 0.004, gap)
    centers = np.stack([np.zeros(rings), ys, np.zeros(rings)], axis=1)
    return centers, rx, rz, base, [joint_of(float(y)) for y in ys]


def _limb_tube(
    body: _Body, a: str, b: str, t0: float, t1: float, r0: float, r1: float, gap: float, joint: str, rings: int = 6
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[int], np.ndarray]:
    pa, pb = body.jp[_J[a]], body.jp[_J[b]]
    ts = np.linspace(t0, t1, rings)
    centers = np.array([pa + (pb - pa) * float(t) for t in ts])
    base = np.array([body.limb(a, b, float(t), r0, r1) for t in ts])
    r = drape(base, np.full(rings, 0.004), gap)
    return centers, r, r, base, [_J[joint]] * rings, pb - pa


def build_garment_mesh(
    category: str, title: str | None, betas: list[float], image: bytes | None, colors: list[str] | None = None
) -> GarmentMesh:
    template = template_for(category, title)
    body = _Body(betas)
    jp, k = body.jp, body.k
    gap = LAYER_GAP[category]
    pelvis_y, neck_y = float(jp[_J["pelvis"]][1]), float(jp[_J["neck"]][1])
    hem_y = pelvis_y - 0.45 * k  # knee-ish
    x_ext = float(np.abs(jp[:, 0]).max()) + 0.1
    box = (-x_ext, x_ext, 0.0, float(jp[_J["head"]][1]))
    parts: list[Part] = []
    torso_r = torso_y = None

    def torso_joint(y: float) -> int:
        return _J["pelvis"] if y < pelvis_y + 0.05 * k else _J["spine"]

    if template in ("tshirt", "shirt", "jacket", "dress"):
        bottom_y = pelvis_y - (0.05 if template != "dress" else 0.45) * k
        flare = 0.10 if template == "dress" else (0.02 if template == "jacket" else 0.0)
        c, rx, rz, _base, jn = _torso_tube(body, neck_y, bottom_y, gap, flare, 18 if template != "dress" else 26, torso_joint)
        parts.append(_sweep(c, rx, rz, jn, box, axis_hint=np.array([0.0, -1.0, 0.0])))
        torso_r, torso_y = np.stack([rx, rz], axis=1), c[:, 1]
        long_sleeves = template in ("shirt", "jacket")
        for side in ("l", "r"):
            sh, el, wr = f"{side}_shoulder", f"{side}_elbow", f"{side}_wrist"
            if template == "dress":
                continue
            c1, r1, _, _, j1, ax1 = _limb_tube(body, sh, el, 0.0, 1.0, 0.052, 0.042, gap, sh)
            parts.append(_sweep(c1, r1, r1, j1, box, axis_hint=ax1))
            if long_sleeves:
                c2, r2, _, _, j2, ax2 = _limb_tube(body, el, wr, 0.0, 0.95, 0.042, 0.033, gap, el)
                parts.append(_sweep(c2, r2, r2, j2, box, axis_hint=ax2))
    if template in ("pants", "shorts"):
        waist_y = pelvis_y + 0.07 * k
        c, rx, rz, _base, jn = _torso_tube(body, waist_y, pelvis_y - 0.10 * k, gap, 0.0, 6, lambda y: _J["pelvis"])
        parts.append(_sweep(c, rx, rz, jn, box, axis_hint=np.array([0.0, -1.0, 0.0])))
        torso_r, torso_y = np.stack([rx, rz], axis=1), c[:, 1]
        for side in ("l", "r"):
            hip, knee, ankle = f"{side}_hip", f"{side}_knee", f"{side}_ankle"
            c1, r1, _, _, j1, ax1 = _limb_tube(body, hip, knee, 0.0, 0.55 if template == "shorts" else 1.0, 0.082, 0.056, gap, hip)
            parts.append(_sweep(c1, r1, r1, j1, box, axis_hint=ax1))
            if template == "pants":
                c2, r2, _, _, j2, ax2 = _limb_tube(body, knee, ankle, 0.0, 0.92, 0.056, 0.042, gap, knee)
                parts.append(_sweep(c2, r2, r2, j2, box, axis_hint=ax2))
    if template == "skirt":
        waist_y = pelvis_y + 0.07 * k
        c, rx, rz, _base, jn = _torso_tube(body, waist_y, hem_y, gap, 0.16, 14, lambda y: _J["pelvis"])
        parts.append(_sweep(c, rx, rz, jn, box, axis_hint=np.array([0.0, -1.0, 0.0])))
        torso_r, torso_y = np.stack([rx, rz], axis=1), c[:, 1]
    if template == "shoes":
        for side in ("l", "r"):
            foot = body.jp[_J[f"{side}_ankle"]] + np.array([0, -0.03, 0.05]) * k
            parts.append(_shoe(foot, k, gap, _J[f"{side}_ankle"], box))
    return GarmentMesh(
        category=category, template=template, layer=LAYER_RANK[category], parts=parts,
        texture=_texture(image), color=_color(colors), torso_radii=torso_r, torso_ys=torso_y,
    )  # fmt: skip


def _shoe(center: np.ndarray, k: float, gap: float, joint: int, box: tuple[float, float, float, float]) -> Part:
    rings, segs = 8, 14
    r = np.array((0.045 * k + gap, 0.03 * k + gap, 0.11 * k + gap))
    v, n, uv, idx = [], [], [], []
    for i in range(rings + 1):
        th = math.pi * i / rings
        for j in range(segs + 1):
            ph = 2 * math.pi * j / segs
            dirn = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
            p = center + dirn * r
            v.append(p)
            n.append(dirn / r / np.linalg.norm(dirn / r))
            uv.append([(p[0] - box[0]) / (box[1] - box[0]), 1 - (p[1] - box[2]) / (box[3] - box[2])])
    for i in range(rings):
        for j in range(segs):
            a, b = i * (segs + 1) + j, i * (segs + 1) + j + 1
            c, d = a + segs + 1, b + segs + 1
            idx += [a, b, c, b, d, c]
    return (
        np.array(v, dtype=np.float32), np.array(n, dtype=np.float32), np.clip(np.array(uv, dtype=np.float32), 0, 1),
        np.array(idx, dtype=np.uint32), np.full(len(v), joint, dtype=np.uint16),
    )  # fmt: skip


def _texture(image: bytes | None) -> bytes | None:
    if not image:
        return None
    try:
        img = Image.open(io.BytesIO(image)).convert("RGB").resize((TEXTURE_SIZE, TEXTURE_SIZE), Image.Resampling.LANCZOS)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


_NAMED = {
    "black": (0.08, 0.08, 0.09), "white": (0.93, 0.93, 0.92), "grey": (0.5, 0.5, 0.5), "gray": (0.5, 0.5, 0.5),
    "blue": (0.2, 0.35, 0.7), "navy": (0.1, 0.15, 0.35), "red": (0.75, 0.15, 0.15), "green": (0.2, 0.5, 0.3),
    "beige": (0.82, 0.75, 0.62), "brown": (0.4, 0.27, 0.18), "yellow": (0.9, 0.8, 0.25), "pink": (0.9, 0.6, 0.7),
}  # fmt: skip


def _color(colors: list[str] | None) -> tuple[float, float, float, float]:
    for c in colors or []:
        if c.lower() in _NAMED:
            return (*_NAMED[c.lower()], 1.0)
    return (0.6, 0.6, 0.65, 1.0)


def check_layering(inner: GarmentMesh, outer: GarmentMesh) -> bool:
    """True when the outer layer's torso rings clear the inner layer's everywhere they overlap."""
    if inner.torso_radii is None or outer.torso_radii is None or inner.torso_ys is None or outer.torso_ys is None:
        return True
    iy, oy = inner.torso_ys, outer.torso_ys
    lo, hi = max(iy.min(), oy.min()), min(iy.max(), oy.max())
    if hi <= lo:
        return True
    ys = np.linspace(lo, hi, 20)
    order_i, order_o = np.argsort(iy), np.argsort(oy)
    for col in (0, 1):
        ri = np.interp(ys, iy[order_i], inner.torso_radii[order_i, col])
        ro = np.interp(ys, oy[order_o], outer.torso_radii[order_o, col])
        if not np.all(ro > ri):
            return False
    return True
