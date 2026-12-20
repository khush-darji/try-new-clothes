"""TNC-39: AR/VR export of a saved look: GLB (web, Android, WebXR) and USDZ (iOS AR Quick Look).

The GLB is the avatar wearing the look (``avatar.make_avatar``). The USDZ is derived from that GLB with
pure Python (no USD toolchain): static meshes with a flat display colour, stored in an uncompressed,
64-byte-aligned zip as the USDZ spec requires. Exports hold the user's face texture and body shape, so
they are served only through short-lived signed URLs (``sign`` / ``verify``).
"""

import hashlib
import hmac
import json
import struct
import time
import zipfile
from io import BytesIO
from typing import Any

import numpy as np

_COMPONENTS = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class ExportError(RuntimeError):
    pass


def parse_glb(glb: bytes) -> tuple[dict[str, Any], bytes]:
    if len(glb) < 28 or glb[:4] != b"glTF":
        raise ExportError("not a GLB file")
    jlen = struct.unpack("<I", glb[12:16])[0]
    doc = json.loads(glb[20 : 20 + jlen])
    blen = struct.unpack("<I", glb[20 + jlen : 24 + jlen])[0]
    return doc, glb[28 + jlen : 28 + jlen + blen]


def _accessor(doc: dict[str, Any], blob: bytes, index: int) -> np.ndarray:
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    dtype = np.dtype(_COMPONENTS[acc["componentType"]]).newbyteorder("<")
    width = _WIDTH[acc["type"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    arr = np.frombuffer(blob, dtype=dtype, count=acc["count"] * width, offset=start)
    return arr.reshape(acc["count"], width) if width > 1 else arr


def glb_to_usda(glb: bytes) -> str:
    """Flat-shaded USD text for every mesh primitive of the GLB (skinning and textures are dropped)."""
    doc, blob = parse_glb(glb)
    lines = ['#usda 1.0', '(', '    defaultPrim = "Look"', '    metersPerUnit = 1', '    upAxis = "Y"', ')', '',
             'def Xform "Look"', '{']
    n = 0
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if "indices" not in prim or "POSITION" not in prim.get("attributes", {}):
                continue
            pos = _accessor(doc, blob, prim["attributes"]["POSITION"])
            idx = _accessor(doc, blob, prim["indices"]).astype(np.int64)
            mat = doc.get("materials", [{}])[prim.get("material", 0)] if doc.get("materials") else {}
            rgb = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [0.8, 0.8, 0.8, 1])[:3]
            pts = ", ".join(f"({x:.5f}, {y:.5f}, {z:.5f})" for x, y, z in pos)
            counts = ", ".join(["3"] * (len(idx) // 3))
            face_idx = ", ".join(str(int(i)) for i in idx[: len(idx) // 3 * 3])
            color = ", ".join(f"{float(c):.4f}" for c in rgb)
            lines += [
                f'    def Mesh "Part{n}"', '    {',
                f'        int[] faceVertexCounts = [{counts}]',
                f'        int[] faceVertexIndices = [{face_idx}]',
                f'        point3f[] points = [{pts}]',
                f'        color3f[] primvars:displayColor = [({color})]',
                '        uniform token subdivisionScheme = "none"', '    }',
            ]
            n += 1
    if n == 0:
        raise ExportError("the GLB has no meshes to convert")
    lines.append('}')
    return "\n".join(lines) + "\n"


def glb_to_usdz(glb: bytes) -> bytes:
    """USDZ package: a stored (uncompressed) zip whose entries start on 64-byte boundaries."""
    usda = glb_to_usda(glb).encode()
    buf = BytesIO()
    name = "look.usda"
    # Pad the local header's extra field so the file data lands on a 64-byte boundary.
    pad = (-(30 + len(name))) % 64
    if 0 < pad < 4:  # an extra field needs at least a 4-byte header
        pad += 64
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_STORED
        info.extra = struct.pack("<HH", 0x1986, pad - 4) + b"\x00" * (pad - 4) if pad else b""
        z.writestr(info, usda)
    return buf.getvalue()


def sign(key: str, look_id: str, version: int, fmt: str, expires: int) -> str:
    msg = f"{look_id}:{version}:{fmt}:{expires}".encode()
    return hmac.new(key.encode(), msg, hashlib.sha256).hexdigest()


def verify(key: str, look_id: str, version: int, fmt: str, expires: int, sig: str) -> bool:
    if expires < int(time.time()):
        return False
    return hmac.compare_digest(sign(key, look_id, version, fmt, expires), sig)
