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
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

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


def _feather_mask(size: tuple[int, int], *, ellipse: bool = False) -> Image.Image:
    """Mask that is 255 over the face region and fades to 0 over a thin band at the border."""
    w, h = size
    band = max(1, int(min(w, h) * 0.06))
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    box = (band, band, w - 1 - band, h - 1 - band)
    d.ellipse(box, fill=255) if ellipse else d.rectangle(box, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(band / 2))


def _padded_box(img: Image.Image, pad: float = 0.03) -> tuple[int, int, int, int]:
    """FACE_BOX grown by ``pad`` (fraction of the image) on every side, clamped to the image."""
    w, h = img.size
    return (
        max(0, int((FACE_BOX[0] - pad) * w)),
        max(0, int((FACE_BOX[1] - pad) * h)),
        min(w, int((FACE_BOX[2] + pad) * w)),
        min(h, int((FACE_BOX[3] + pad) * h)),
    )


def composite_face(source: bytes, render: bytes) -> bytes:
    """Blend the source face onto the render; the face box is fully replaced, the edge feathered outward.

    Only the face region (plus a thin blend band around it) is replaced, so clothes, pose and body
    of the render are untouched. Geometry is never warped: the patch is the source crop resized to
    the render's box. (A face-parsing model would give a tighter mask; the box is the no-model fallback.)
    """
    src, out = _open(source), _open(render)
    box = _padded_box(out)
    size = (box[2] - box[0], box[3] - box[1])
    patch = src.crop(_padded_box(src)).resize(size, Image.Resampling.LANCZOS)
    band = max(2, int(min(size) * 0.12))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle((band // 2, band // 2, size[0] - 1 - band // 2, size[1] - 1 - band // 2), fill=255)
    out.paste(patch, box[:2], mask.filter(ImageFilter.GaussianBlur(band / 4)))
    return _png(out)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _blend(base: Image.Image, top: Image.Image, mask: Image.Image, strength: float) -> Image.Image:
    return Image.composite(top, base, mask.point(lambda v: int(v * strength)))


def apply_light_makeup(image: bytes) -> bytes:
    """Subtle skin evening, lip tint and brow definition inside the face box; returns PNG bytes.

    Colour/tone changes only (blur-blend, tint, darken) with soft masks: no pixel is moved, so the
    facial geometry is unchanged. Regions are fixed fractions of the face box (no landmark model).
    """
    img = _open(image)
    w, h = img.size
    fx0, fy0, fx1, fy1 = int(FACE_BOX[0] * w), int(FACE_BOX[1] * h), int(FACE_BOX[2] * w), int(FACE_BOX[3] * h)
    face = img.crop((fx0, fy0, fx1, fy1))
    fw, fh = face.size
    # Skin evening: blend 35% of a blurred copy over the whole face ellipse.
    soft = face.filter(ImageFilter.GaussianBlur(max(1.0, fw * 0.02)))
    face = _blend(face, soft, _feather_mask(face.size, ellipse=True), 0.35)
    # Lip tint: warm rose over the mouth band, only on already-reddish pixels.
    lip_box = (int(fw * 0.30), int(fh * 0.66), int(fw * 0.70), int(fh * 0.86))
    lips = face.crop(lip_box)
    lip_mask = Image.new("L", lips.size, 0)
    ImageDraw.Draw(lip_mask).ellipse((0, 0, lips.size[0] - 1, lips.size[1] - 1), fill=255)
    lip_mask = lip_mask.filter(ImageFilter.GaussianBlur(max(1.0, lips.size[1] * 0.2)))
    r, g, _b = lips.split()
    reddish = ImageChops.subtract(r, g).point(lambda v: 255 if v > 25 else 0)
    lip_mask = ImageChops.multiply(lip_mask, reddish)
    tint = Image.blend(lips, Image.new("RGB", lips.size, (190, 70, 90)), 0.5)
    face.paste(_blend(lips, tint, lip_mask, 0.6), lip_box[:2])
    # Brow definition: darken the dark pixels of the brow band.
    brow_box = (int(fw * 0.12), int(fh * 0.28), int(fw * 0.88), int(fh * 0.42))
    brows = face.crop(brow_box)
    dark = brows.convert("L").point(lambda v: 255 if v < 110 else 0).filter(ImageFilter.GaussianBlur(1))
    deeper = brows.point(lambda v: int(v * 0.8))
    face.paste(_blend(brows, deeper, dark, 0.7), brow_box[:2])
    img.paste(face, (fx0, fy0))
    return _png(img)


async def light_makeup_url(image_url: str) -> str | None:
    """Data URL of the image with light makeup, or None when it can't be built (image is kept as is)."""
    try:
        data = apply_light_makeup(await load_image_bytes(image_url))
    except Exception:  # noqa: BLE001 - never leak URLs or bytes
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode()


async def composite_face_url(source_url: str, render_url: str) -> str | None:
    """Data URL of the render with the source face composited in, or None when it can't be built."""
    try:
        data = composite_face(await load_image_bytes(source_url), await load_image_bytes(render_url))
    except Exception:  # noqa: BLE001
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode()
