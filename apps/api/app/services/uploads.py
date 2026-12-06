"""Validation of user-uploaded garment photos (TNC-15)."""

import io

from PIL import Image, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MIN_SIDE = 64
MAX_PIXELS = 40_000_000
PERSON_MIN_SIDE = 256  # photos of yourself need enough detail for try-on
_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class UploadError(Exception):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def validate_image(data: bytes, declared_type: str, min_side: int = MIN_SIDE) -> str:
    """Return the real content type; trust the bytes, not the header."""
    if not data:
        raise UploadError("Choose a photo to upload.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError("That photo is too large (max 8 MB).", 413)
    if declared_type.split(";")[0].strip().lower() not in _FORMATS.values():
        raise UploadError("Upload a JPEG, PNG or WebP photo.", 415)
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt, (w, h) = img.format or "", img.size
            if fmt not in _FORMATS:
                raise UploadError("Upload a JPEG, PNG or WebP photo.", 415)
            if w * h > MAX_PIXELS:
                raise UploadError("That photo has too many pixels (max 40 megapixels).", 413)
            if min(w, h) < min_side:
                raise UploadError(f"That photo is too small (at least {min_side}px on each side).")
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise UploadError("That file isn't a readable photo.") from e
    return _FORMATS[fmt]
