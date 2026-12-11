"""Garment image normalisation (TNC-17): background removal, wearer removal and a standard canvas.

`basic` is a dependency-free Pillow segmenter: it takes the border colour as the backdrop, floods in
from the edges (so a white logo on a white tee survives), and drops skin tones when a person is
wearing the garment. It suits product shots and flat lays. `rembg` (a segmentation model) is
opt-in via GARMENT_SEGMENTER=rembg; if it isn't installed we fall back to `basic`.
Never log image bytes.
"""

import io
import logging

from PIL import Image, ImageChops, ImageDraw, ImageFilter

log = logging.getLogger(__name__)

CANVAS = 1024  # standard square canvas
MARGIN = 0.06  # empty border around the garment, as a share of the canvas
WORK_SIDE = 384  # segmentation runs on a downscaled copy
BG_TOLERANCE = 38  # RGB distance from the backdrop that still counts as backdrop
MIN_FOREGROUND = 0.02  # less than this and there is nothing to cut out
MAX_FOREGROUND = 0.97  # more than this and there is no plain backdrop to remove


def _distance(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def _backdrop(rgb: Image.Image) -> tuple[int, int, int]:
    w, h = rgb.size
    px = rgb.load()
    border = [px[x, y] for x in range(w) for y in (0, h - 1)] + [px[x, y] for y in range(h) for x in (0, w - 1)]
    return tuple(sorted(p[i] for p in border)[len(border) // 2] for i in range(3))  # type: ignore[return-value]


def _is_skin(r: int, g: int, b: int) -> bool:
    """Classic RGB skin rule (Kovac et al.), good enough to separate a wearer's arms and neck."""
    return r > 95 and g > 40 and b > 20 and max(r, g, b) - min(r, g, b) > 15 and abs(r - g) > 15 and r > g and r > b


def _foreground_mask(small: Image.Image) -> Image.Image:
    """255 where the garment is, 0 for backdrop (connected to the edges) and skin."""
    rgb = small.convert("RGB")
    bg = _backdrop(rgb)
    w, h = rgb.size
    # 255 = looks like the backdrop. Pad by 1px so one flood fill from the corner reaches the whole edge.
    like_bg = Image.new("L", (w + 2, h + 2), 255)
    px = rgb.load()
    lb = like_bg.load()
    for y in range(h):
        for x in range(w):
            lb[x + 1, y + 1] = 255 if _distance(px[x, y], bg) <= BG_TOLERANCE else 0
    ImageDraw.floodfill(like_bg, (0, 0), 128, thresh=0)  # 128 = backdrop reachable from the edge
    mask = Image.new("L", (w, h), 0)
    mp, lp = mask.load(), like_bg.load()
    for y in range(h):
        for x in range(w):
            mp[x, y] = 0 if lp[x + 1, y + 1] == 128 else 255
    if _worn_by_person(mask, rgb):  # a person is wearing it: drop skin, keep fabric
        pix = rgb.load()
        for y in range(h):
            for x in range(w):
                if mp[x, y] and _is_skin(*pix[x, y]):
                    mp[x, y] = 0
    return mask.filter(ImageFilter.MedianFilter(5))  # remove speckle


def _worn_by_person(mask: Image.Image, rgb: Image.Image) -> bool:
    pix = rgb.load()
    mp = mask.load()
    w, h = rgb.size
    fg = skin = 0
    for y in range(h):
        for x in range(w):
            if mp[x, y]:
                fg += 1
                skin += _is_skin(*pix[x, y])
    return fg > 0 and skin / fg >= 0.05


def _basic(image: Image.Image) -> Image.Image | None:
    small = image.convert("RGB")
    small.thumbnail((WORK_SIDE, WORK_SIDE))
    mask = _foreground_mask(small)
    share = sum(1 for v in mask.getdata() if v) / (mask.width * mask.height)
    if not MIN_FOREGROUND <= share <= MAX_FOREGROUND:
        return None
    mask = mask.resize(image.size, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(1.2))
    out = image.convert("RGBA")
    out.putalpha(ImageChops.multiply(mask, out.getchannel("A")))
    return out


def _rembg(image: Image.Image) -> Image.Image | None:
    try:
        from rembg import remove  # type: ignore[import-not-found]  # optional heavy dependency
    except ImportError:
        log.warning("GARMENT_SEGMENTER=rembg but rembg isn't installed; using the basic segmenter")
        return _basic(image)
    return remove(image.convert("RGBA"))


def _to_canvas(cut: Image.Image) -> Image.Image:
    box = cut.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox()
    if box is None:
        raise ValueError("empty cut-out")
    cut = cut.crop(box)
    inner = int(CANVAS * (1 - 2 * MARGIN))
    scale = inner / max(cut.size)  # fill the canvas, enlarging small garments too
    cut = cut.resize((max(1, round(cut.width * scale)), max(1, round(cut.height * scale))), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    canvas.paste(cut, ((CANVAS - cut.width) // 2, (CANVAS - cut.height) // 2))
    return canvas


def normalise(image_bytes: bytes, segmenter: str = "basic") -> bytes | None:
    """A transparent 1024x1024 PNG with the garment centred, or None when there is nothing to cut out
    (no plain backdrop, unreadable file). Callers keep the original image in that case."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as src:
            image = src.convert("RGBA")
        cut = (_rembg if segmenter == "rembg" else _basic)(image)
        if cut is None:
            return None
        out = io.BytesIO()
        _to_canvas(cut).save(out, "PNG", optimize=True)
        return out.getvalue()
    except Exception:  # noqa: BLE001 - normalisation is best-effort; the original photo still works
        log.warning("garment normalisation failed", exc_info=False)
        return None
