"""Hairstyle preview on the user's own photo (TNC-32).

Invariants (see .claude/skills/virtual-try-on/SKILL.md): the face is never changed and the body
is never touched. Only the hair region is edited; the source face is then composited back and the
identity check still applies (see ``app.routers.api.hairstyle_preview``).

Backends (``HAIR_BACKEND``):
  * ``basic``     – Pillow only. Recolours/tones the hair-like pixels in the hair band above the
                    face with a deterministic per-style treatment. A dev stand-in, not a real
                    restyle.
  * ``generator`` – a hair-editing model (inpainting restricted to the hair mask). Not wired yet:
                    raises ``HairstyleUnavailable`` until a provider is configured.

Photos are processed in memory only; nothing here logs image bytes or URLs.
"""

import base64
import hashlib
import io
from typing import Protocol

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from app.services import face_identity

# Hair band as fractions of width/height (left, top, right, bottom): the crown above and around the face.
HAIR_BOX = (0.24, 0.0, 0.76, 0.16)
_PALETTE = [(92, 58, 38), (30, 24, 22), (150, 110, 60), (120, 40, 36), (70, 70, 80)]


class HairstyleUnavailable(RuntimeError):
    """The configured hair backend cannot run."""


class HairEditor(Protocol):
    method: str

    async def edit(self, image: bytes, hairstyle: str) -> bytes: ...


def _style_colour(hairstyle: str) -> tuple[int, int, int]:
    digest = hashlib.sha256(hairstyle.strip().lower().encode()).digest()
    return _PALETTE[digest[0] % len(_PALETTE)]


def hair_mask(size: tuple[int, int]) -> Image.Image:
    """Soft mask over the hair band; the lower face box is cut out so the face is never part of the edit."""
    w, h = size
    box = (int(HAIR_BOX[0] * w), int(HAIR_BOX[1] * h), int(HAIR_BOX[2] * w), int(HAIR_BOX[3] * h))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse((box[0], box[1] - (box[3] - box[1]), box[2], box[3]), fill=255)
    face = Image.new("L", size, 0)
    fx0, fy0, fx1, fy1 = (int(v) for v in (
        face_identity.FACE_BOX[0] * w,
        face_identity.FACE_BOX[1] * h + (box[3] - box[1]) * 0.5,
        face_identity.FACE_BOX[2] * w,
        face_identity.FACE_BOX[3] * h,
    ))
    ImageDraw.Draw(face).rectangle((fx0, fy0, fx1, fy1), fill=255)
    return ImageChops.subtract(mask, face).filter(ImageFilter.GaussianBlur(max(1.0, w * 0.01)))


class BasicHairEditor:
    method = "basic"

    async def edit(self, image: bytes, hairstyle: str) -> bytes:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(image))).convert("RGB")
        dark = img.convert("L").point(lambda v: 255 if v < 150 else 0)  # hair-like pixels only
        mask = ImageChops.multiply(hair_mask(img.size), dark.filter(ImageFilter.GaussianBlur(1)))
        tinted = Image.blend(img, Image.new("RGB", img.size, _style_colour(hairstyle)), 0.55)
        out = Image.composite(tinted, img, mask)
        buf = io.BytesIO()
        out.save(buf, "PNG")
        return buf.getvalue()


class GeneratorHairEditor:
    method = "generator"

    async def edit(self, image: bytes, hairstyle: str) -> bytes:
        raise HairstyleUnavailable("No hair-editing model is configured (HAIR_BACKEND=generator).")


def get_editor(kind: str) -> HairEditor:
    return GeneratorHairEditor() if kind == "generator" else BasicHairEditor()


async def preview(editor: HairEditor, source_url: str, hairstyle: str) -> str:
    """Data URL of the photo with ``hairstyle`` applied to the hair region and the real face restored."""
    source = await face_identity.load_image_bytes(source_url)
    edited = await editor.edit(source, hairstyle)
    restored = face_identity.composite_face(source, edited)  # the face box always comes from the source photo
    return "data:image/png;base64," + base64.b64encode(restored).decode()
