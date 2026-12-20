"""Rigged 3D avatar (GLB) from the locked body shape and the user's own face photo (TNC-37).

* Body size comes only from the stored SMPL-X betas (``body_shape``); this module never changes
  them, so the avatar has the same proportions as in the photos.
* The head is textured with a crop of the user's own default photo (the same face box the identity
  check uses). No face is generated. Photos are processed in memory; the GLB is built on demand and
  never stored, so there is nothing extra to delete with the account.
* Neutral A-pose, 15 joints, one joint per vertex (rigid skin weights), ready for draping.

The ``parametric`` backend is a stylised mannequin built with numpy (no model download). A real
SMPL-X mesh (``AVATAR_BACKEND=smplx``) needs the licensed model files and raises
``AvatarUnavailable`` until configured.
"""

import io
import json
import math
import struct
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image

from app.services.face_identity import FACE_BOX, _crop, _open

if TYPE_CHECKING:
    from app.services.garment_mesh import GarmentMesh

# One mesh piece: (vertices, normals, uvs, indices, joint index per vertex).
Part = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]

SKIN = (0.80, 0.62, 0.52, 1.0)
TEXTURE_SIZE = 256
# (name, parent index). Index order is the joint order of the skin.
JOINTS: list[tuple[str, int]] = [
    ("pelvis", -1), ("spine", 0), ("neck", 1), ("head", 2),
    ("l_shoulder", 1), ("l_elbow", 4), ("l_wrist", 5),
    ("r_shoulder", 1), ("r_elbow", 7), ("r_wrist", 8),
    ("l_hip", 0), ("l_knee", 10), ("l_ankle", 11),
    ("r_hip", 0), ("r_knee", 13), ("r_ankle", 14),
]  # fmt: skip


class AvatarUnavailable(RuntimeError):
    pass


def body_scales(betas: list[float]) -> dict[str, float]:
    """Metres and width factors from the betas (inverse of ``BasicFitter``'s mapping)."""
    b = (list(betas) + [0.0] * 5)[:5]
    return {
        "height": 1.70 + 0.10 * b[0],
        "waist": 1.0 + 0.08 * b[1],
        "chest": 1.0 + 0.05 * b[2],
        "leg": 1.0 + 0.05 * b[3],
        "torso": 1.0 + 0.05 * b[4],
    }


def _joint_positions(betas: list[float]) -> np.ndarray:
    s = body_scales(betas)
    k = s["height"] / 1.70
    leg, torso = 0.88 * s["leg"] * k, 0.30 * s["torso"] * k  # pelvis height, pelvis->neck
    sh = 0.20 * s["chest"] * k  # half shoulder width
    hp = 0.09 * s["waist"] * k  # half hip width
    arm = 0.30 * k
    ph = leg
    nk = ph + torso
    p = {
        "pelvis": (0, ph, 0), "spine": (0, ph + torso * 0.5, 0), "neck": (0, nk, 0), "head": (0, nk + 0.10 * k, 0),
        # A-pose: arms hang ~35 degrees away from the body
        "l_shoulder": (sh, nk - 0.03, 0), "l_elbow": (sh + arm * 0.57, nk - 0.03 - arm * 0.82, 0),
        "l_wrist": (sh + arm * 1.0, nk - 0.03 - arm * 1.45, 0),
        "r_shoulder": (-sh, nk - 0.03, 0), "r_elbow": (-sh - arm * 0.57, nk - 0.03 - arm * 0.82, 0),
        "r_wrist": (-sh - arm * 1.0, nk - 0.03 - arm * 1.45, 0),
        "l_hip": (hp, ph, 0), "l_knee": (hp, ph - leg * 0.5, 0), "l_ankle": (hp, 0.06, 0),
        "r_hip": (-hp, ph, 0), "r_knee": (-hp, ph - leg * 0.5, 0), "r_ankle": (-hp, 0.06, 0),
    }  # fmt: skip
    return np.array([p[n] for n, _ in JOINTS], dtype=np.float32)


def _ellipsoid(center: np.ndarray, radii: tuple[float, float, float], joint: int, rings: int = 12, segs: int = 18) -> Part:
    """Vertices, normals, uv (front-projected), indices, joint ids for one ellipsoid."""
    v, n, uv = [], [], []
    for i in range(rings + 1):
        th = math.pi * i / rings
        for j in range(segs + 1):
            ph = 2 * math.pi * j / segs
            x, y, z = math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)
            v.append(center + np.array([x * radii[0], y * radii[1], z * radii[2]]))
            n.append([x / radii[0], y / radii[1], z / radii[2]])
            uv.append([0.5 + 0.5 * x, 0.5 - 0.5 * y])  # planar front projection: face photo lands on +z
    idx = []
    for i in range(rings):
        for j in range(segs):
            a, b = i * (segs + 1) + j, i * (segs + 1) + j + 1
            c, d = a + segs + 1, b + segs + 1
            idx += [a, b, c, b, d, c]
    nv = np.array(n, dtype=np.float32)
    nv /= np.linalg.norm(nv, axis=1, keepdims=True)
    return (
        np.array(v, dtype=np.float32), nv, np.array(uv, dtype=np.float32),
        np.array(idx, dtype=np.uint32), np.full(len(v), joint, dtype=np.uint16),
    )  # fmt: skip


def _limb(a: np.ndarray, b: np.ndarray, r0: float, r1: float, joint: int) -> Part:
    mid = (a + b) / 2
    half = float(np.linalg.norm(b - a)) / 2
    v, n, uv, idx, j = _ellipsoid(np.zeros(3), (1.0, 1.0, 1.0), joint, rings=8, segs=10)
    v = v * np.array([max(r0, r1), half * 1.05, max(r0, r1)], dtype=np.float32)
    axis = (b - a) / max(float(np.linalg.norm(b - a)), 1e-6)
    y = np.array([0, 1, 0], dtype=np.float32)
    # rotate the +y axis onto the limb axis (Rodrigues)
    c, vx = float(np.dot(y, axis)), np.cross(y, axis)
    kmat = np.array([[0, -vx[2], vx[1]], [vx[2], 0, -vx[0]], [-vx[1], vx[0], 0]])
    rot = np.eye(3) + kmat + kmat @ kmat * (1 / (1 + c) if c > -0.999 else 0.0)
    return (v @ rot.T + mid).astype(np.float32), (n @ rot.T).astype(np.float32), uv, idx, j


def build_parametric(betas: list[float]) -> tuple[list[Part], Part, np.ndarray]:
    """(body parts, head part, joint positions); each part is (v, n, uv, idx, joints)."""
    jp = _joint_positions(betas)
    s = body_scales(betas)
    k = s["height"] / 1.70
    J = {name: i for i, (name, _) in enumerate(JOINTS)}
    body = [
        _ellipsoid((jp[J["pelvis"]] + jp[J["spine"]]) / 2 + 0.0, (0.15 * s["waist"] * k, 0.12 * k, 0.10 * k), J["pelvis"]),
        _ellipsoid((jp[J["spine"]] + jp[J["neck"]]) / 2, (0.17 * s["chest"] * k, 0.16 * k, 0.10 * k), J["spine"]),
        _limb(jp[J["neck"]], jp[J["head"]], 0.045 * k, 0.045 * k, J["neck"]),
    ]  # fmt: skip
    for side in ("l", "r"):
        for a, b, r0, r1, j in (
            (f"{side}_shoulder", f"{side}_elbow", 0.05, 0.04, f"{side}_shoulder"),
            (f"{side}_elbow", f"{side}_wrist", 0.04, 0.03, f"{side}_elbow"),
            (f"{side}_hip", f"{side}_knee", 0.08, 0.055, f"{side}_hip"),
            (f"{side}_knee", f"{side}_ankle", 0.055, 0.04, f"{side}_knee"),
        ):
            body.append(_limb(jp[J[a]], jp[J[b]], r0 * k, r1 * k, J[j]))
        foot = jp[J[f"{side}_ankle"]]
        body.append(_ellipsoid(foot + np.array([0, -0.03, 0.05]) * k, (0.045 * k, 0.03 * k, 0.11 * k), J[f"{side}_ankle"]))
    head = _ellipsoid(jp[J["head"]] + np.array([0, 0.03 * k, 0]), (0.085 * k, 0.11 * k, 0.095 * k), J["head"], rings=16, segs=24)
    return body, head, jp


def face_texture(photo: bytes | None) -> bytes:
    """PNG of the user's own face crop (the identity-check box). A flat skin tone when there is no photo."""
    if photo is None:
        img = Image.new("RGB", (TEXTURE_SIZE, TEXTURE_SIZE), tuple(int(c * 255) for c in SKIN[:3]))
    else:
        img = _crop(_open(photo), FACE_BOX).resize((TEXTURE_SIZE, TEXTURE_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _merge(parts: Sequence[Part]) -> Part:
    offs = 0
    vs: list[np.ndarray] = []
    ns: list[np.ndarray] = []
    uvs: list[np.ndarray] = []
    js: list[np.ndarray] = []
    idxs: list[np.ndarray] = []
    for v, n, uv, idx, j in parts:
        vs.append(v)
        ns.append(n)
        uvs.append(uv)
        js.append(j)
        idxs.append(idx + offs)
        offs += len(v)
    return np.concatenate(vs), np.concatenate(ns), np.concatenate(uvs), np.concatenate(idxs), np.concatenate(js)


def build_glb(betas: list[float], photo: bytes | None, garments: "list[GarmentMesh] | None" = None) -> bytes:
    """Binary glTF 2.0: skinned body + head with the user's own face texture, in an A-pose.

    ``garments`` (TNC-38) are ``garment_mesh.GarmentMesh`` pieces, already in layer order; each becomes
    one more skinned primitive with its own material and texture.
    """
    body, head, jp = build_parametric(betas)
    blob = bytearray()
    views: list[dict[str, Any]] = []
    accs: list[dict[str, Any]] = []

    def add(arr: np.ndarray, ctype: int, typ: str, target: int | None = None, minmax: bool = False) -> int:
        while len(blob) % 4:
            blob.append(0)
        data = arr.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **({"target": target} if target else {})})
        blob.extend(data)
        acc: dict[str, Any] = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(arr), "type": typ}
        if minmax:
            acc["min"], acc["max"] = arr.min(axis=0).tolist(), arr.max(axis=0).tolist()
        accs.append(acc)
        return len(accs) - 1

    def prim(part: Sequence[Part], material: int) -> dict[str, Any]:
        v, n, uv, idx, j = _merge(part)
        jn = np.zeros((len(v), 4), dtype=np.uint16)
        jn[:, 0] = j
        w = np.zeros((len(v), 4), dtype=np.float32)
        w[:, 0] = 1.0
        return {
            "attributes": {
                "POSITION": add(v, 5126, "VEC3", 34962, True), "NORMAL": add(n, 5126, "VEC3", 34962),
                "TEXCOORD_0": add(uv, 5126, "VEC2", 34962), "JOINTS_0": add(jn, 5123, "VEC4", 34962),
                "WEIGHTS_0": add(w, 5126, "VEC4", 34962),
            },
            "indices": add(idx, 5125, "SCALAR", 34963), "material": material,
        }  # fmt: skip

    primitives = [prim(body, 0), prim([head], 1)]
    garment_materials: list[dict[str, Any]] = []
    garment_textures: list[bytes] = []
    for i, g in enumerate(garments or []):
        primitives.append(prim(g.parts, 2 + i))
        pbr: dict[str, Any] = {"baseColorFactor": list(g.color), "metallicFactor": 0.0, "roughnessFactor": 0.85}
        if g.texture is not None:
            pbr["baseColorTexture"] = {"index": 1 + len(garment_textures)}
            garment_textures.append(g.texture)
        garment_materials.append({"name": f"garment-{g.category}", "pbrMetallicRoughness": pbr, "doubleSided": True})
    # joint nodes: translation relative to the parent; inverse bind matrices are plain translations
    nodes: list[dict[str, Any]] = []
    for i, (name, parent) in enumerate(JOINTS):
        rel = jp[i] - (jp[parent] if parent >= 0 else 0)
        nodes.append({"name": name, "translation": [float(x) for x in rel], "children": [c for c, (_, p) in enumerate(JOINTS) if p == i]})
    for nd in nodes:
        if not nd["children"]:
            del nd["children"]
    ibm = np.zeros((len(JOINTS), 4, 4), dtype=np.float32)
    for i in range(len(JOINTS)):
        ibm[i] = np.eye(4)
        ibm[i, 3, :3] = -jp[i]  # column-major translation
    nodes.append({"name": "avatar", "mesh": 0, "skin": 0})
    images: list[dict[str, Any]] = []
    for png in [face_texture(photo), *garment_textures]:
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(png)})
        blob.extend(png)
        images.append({"bufferView": len(views) - 1, "mimeType": "image/png"})
    ibm_acc = add(ibm.reshape(len(JOINTS), 16), 5126, "MAT4")
    doc = {
        "asset": {"version": "2.0", "generator": "try-new-clothes avatar"},
        "scene": 0, "scenes": [{"nodes": [0, len(nodes) - 1]}], "nodes": nodes,
        "meshes": [{"name": "avatar", "primitives": primitives}],
        "skins": [{"joints": list(range(len(JOINTS))), "inverseBindMatrices": ibm_acc, "skeleton": 0}],
        "materials": [
            {"name": "skin", "pbrMetallicRoughness": {"baseColorFactor": list(SKIN), "metallicFactor": 0.0, "roughnessFactor": 0.9}},
            {"name": "face", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0.0, "roughnessFactor": 0.9}},
            *garment_materials,
        ],
        "textures": [{"source": i, "sampler": 0} for i in range(len(images))],
        "samplers": [{"magFilter": 9729, "minFilter": 9987}],
        "images": images,
        "bufferViews": views, "accessors": accs, "buffers": [{"byteLength": len(blob)}],
        "extras": {
            "pose": "A", "betas": list(betas), "heightM": round(body_scales(betas)["height"], 3),
            "garments": [{"category": g.category, "template": g.template, "layer": g.layer} for g in garments or []],
        },
    }  # fmt: skip
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    total = 12 + 8 + len(js) + 8 + len(blob)
    return b"glTF" + struct.pack("<II", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob)


def make_avatar(backend: str, betas: list[float], photo: bytes | None, garments: "list[GarmentMesh] | None" = None) -> bytes:
    if backend == "smplx":
        raise AvatarUnavailable("SMPL-X avatar is not configured (set SMPLX_MODEL_DIR and install the model)")
    return build_glb(betas, photo, garments)
