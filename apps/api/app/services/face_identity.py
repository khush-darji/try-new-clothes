"""Face-identity check for try-on renders (TNC-20).

The product invariant: the user's face stays as it is. After a render we compare the face in the
source photo with the face in the render and reject renders that drift too far.

Backends (``IDENTITY_CHECKER``):
  * ``off``     – always 1.0. Used with the mock provider, whose "render" is a catalogue image.
  * ``basic``   – Pillow only, no model. Compares a normalised grayscale crop of the face region.
                  A coarse guard against gross changes (different head, heavy edits), not real
                  face recognition.
  * ``insightface`` – ArcFace embeddings (needs ``pip install insightface onnxruntime`` and the
                  buffalo_l weights). Never installed or downloaded in CI.

Photos are processed in memory only; nothing here logs image bytes or URLs.
"""

import base64
import io
import math
from typing import Protocol

import httpx
from PIL import Image, ImageOps

# Face region of a portrait photo as fractions of width/height (left, top, right, bottom).
FACE_BOX = (0.30, 0.04, 0.70, 0.30)
_GRID = 16


class IdentityUnavailable(RuntimeError):
    """The configured backend cannot run (missing package or model)."""


async def load_image_bytes(url: str) -> bytes:
    """Bytes of a data: URL or an http(s) image."""
    if url.startswith("data:"):
        return base64.b64decode(url.split(",", 1)[1])
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.content


def _open(data: bytes) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")


def _crop(img: Image.Image, box: tuple[float, float, float, float] = FACE_BOX) -> Image.Image:
    w, h = img.size
    return img.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))


def _vector(img: Image.Image) -> list[float]:
    """Mean-centred, unit-length grayscale grid of the face crop (robust to brightness changes)."""
    g = ImageOps.autocontrast(_crop(img).convert("L").resize((_GRID, _GRID), Image.Resampling.BILINEAR))
    px = list(g.tobytes())
    mean = sum(px) / len(px)
    v = [p - mean for p in px]
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity of two vectors, 0 when either is degenerate."""
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


class FaceEmbedder(Protocol):
    def embed(self, image_bytes: bytes) -> list[float]: ...


class BasicEmbedder:
    def embed(self, image_bytes: bytes) -> list[float]:
        return _vector(_open(image_bytes))


class InsightFaceEmbedder:
    """ArcFace via insightface; the largest detected face is aligned and embedded."""

    def __init__(self) -> None:
        try:
            import numpy as np
            from insightface.app import FaceAnalysis  # type: ignore[import-not-found]
        except ImportError as e:  # pragma: no cover - optional dependency
            raise IdentityUnavailable(
                "IDENTITY_CHECKER=insightface needs `pip install insightface onnxruntime`"
            ) from e
        self._np = np
        self._app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        self._app.prepare(ctx_id=-1)

    def embed(self, image_bytes: bytes) -> list[float]:  # pragma: no cover - optional dependency
        arr = self._np.asarray(_open(image_bytes))[:, :, ::-1]  # RGB -> BGR
        faces = self._app.get(arr)
        if not faces:
            raise IdentityUnavailable("no face found")
        face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return [float(x) for x in face.normed_embedding]


_embedders: dict[str, FaceEmbedder] = {}


def get_embedder(kind: str) -> FaceEmbedder | None:
    if kind == "off":
        return None
    if kind not in _embedders:
        _embedders[kind] = InsightFaceEmbedder() if kind == "insightface" else BasicEmbedder()
    return _embedders[kind]


def similarity_from_bytes(kind: str, source: bytes, render: bytes) -> float:
    """Cosine similarity in [0, 1] between the faces of two images (negative similarity clamps to 0)."""
    emb = get_embedder(kind)
    if emb is None:
        return 1.0
    return max(0.0, min(1.0, cosine(emb.embed(source), emb.embed(render))))


async def score(kind: str, source_url: str, render_url: str) -> float:
    """Face similarity of render vs source. Unreadable images count as a mismatch (0.0)."""
    if kind == "off":
        return 1.0
    try:
        return similarity_from_bytes(
            kind, await load_image_bytes(source_url), await load_image_bytes(render_url)
        )
    except IdentityUnavailable:
        raise
    except Exception:  # noqa: BLE001 - decoding/network errors must not leak URLs or bytes
        return 0.0


def composite_face(source: bytes, render: bytes) -> bytes:
    """Paste the source face region onto the render; returns PNG bytes.

    Only the face box is replaced, so clothes, pose and body of the render are untouched.
    """
    src, out = _open(source), _open(render)
    patch = _crop(src).resize(_crop(out).size, Image.Resampling.LANCZOS)
    w, h = out.size
    left, top = int(FACE_BOX[0] * w), int(FACE_BOX[1] * h)
    out.paste(patch, (left, top))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


async def composite_face_url(source_url: str, render_url: str) -> str | None:
    """Data URL of the render with the source face composited in, or None when it can't be built."""
    try:
        data = composite_face(await load_image_bytes(source_url), await load_image_bytes(render_url))
    except Exception:  # noqa: BLE001
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode()
