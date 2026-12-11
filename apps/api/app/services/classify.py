"""Garment category, season and colour detection (TNC-18).

Deliberately simple and explainable: keyword rules on the product title for category and season,
and colour quantisation on the image for dominant colours (background removed by sampling the
image border). Users can correct every value, and the rules are easy to extend.
"""

import io
import re
from collections import Counter

from PIL import Image

CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    # Order matters: more specific garments first ("shirt dress" is a dress, "jacket" beats "shirt").
    ("dress", ("dress", "gown", "jumpsuit", "playsuit")),
    ("shoes", ("sneaker", "trainer", "shoe", "boot", "sandal", "loafer", "heel", "slipper", "espadrille")),
    ("accessory", ("bag", "backpack", "tote", "hat", "cap", "beanie", "belt", "scarf", "watch", "sunglasses",
                   "necklace", "earring", "bracelet", "ring", "wallet", "tie")),
    ("outerwear", ("jacket", "coat", "overcoat", "topcoat", "raincoat", "parka", "blazer", "puffer", "gilet",
                   "cardigan", "hoodie", "windbreaker", "trench", "overshirt")),
    # "shorts" (not "short"), so "short-sleeve shirt" stays a top.
    ("bottom", ("jeans", "trouser", "pant", "shorts", "skirt", "chino", "legging", "jogger", "cargo")),
    ("top", ("t-shirt", "tee", "shirt", "top", "blouse", "sweater", "jumper", "polo", "tank", "vest", "crew neck",
             "sweatshirt", "camisole", "bodysuit")),
]

WINTER_WORDS = ("wool", "coat", "overcoat", "topcoat", "puffer", "parka", "thermal", "knit", "fleece", "sweater", "jumper", "cardigan",
                "boot", "down", "cashmere", "beanie", "scarf", "turtleneck", "corduroy")
SUMMER_WORDS = ("linen", "shorts", "short-sleeve", "short sleeve", "tank", "sandal", "swim", "sleeveless", "bikini", "espadrille", "sundress",
                "camisole", "seersucker", "straw")

# Named colours a person would use; detection maps each pixel cluster to the nearest one.
PALETTE: dict[str, tuple[int, int, int]] = {
    "black": (20, 20, 20), "white": (245, 245, 245), "grey": (128, 128, 128), "navy": (25, 35, 80),
    "blue": (40, 90, 200), "light blue": (150, 190, 230), "red": (200, 30, 40), "pink": (235, 150, 180),
    "green": (40, 140, 60), "olive": (110, 115, 50), "yellow": (240, 210, 50), "orange": (240, 130, 30),
    "brown": (120, 75, 40), "beige": (225, 205, 170), "purple": (120, 60, 160),
}


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9-]+", " ", text.lower()) + " "


def _has(text: str, word: str) -> bool:
    """Whole-word match that tolerates plurals ("jeans", "shorts", "sneakers")."""
    return re.search(rf"\b{re.escape(word)}(e?s)?\b", text) is not None


def detect_category(title: str | None) -> str | None:
    if not title:
        return None
    text = _words(title)
    for category, words in CATEGORY_RULES:
        if any(_has(text, w) for w in words):
            return category
    return None


def detect_season(title: str | None, category: str | None = None) -> str:
    text = _words(title or "")
    winter = any(_has(text, w) for w in WINTER_WORDS) or category == "outerwear" and "light" not in text
    summer = any(_has(text, w) for w in SUMMER_WORDS)
    if winter and not summer:
        return "winter"
    if summer and not winter:
        return "summer"
    return "all"


def _nearest(rgb: tuple[int, int, int]) -> str:
    return min(PALETTE, key=lambda n: sum((a - b) ** 2 for a, b in zip(PALETTE[n], rgb, strict=True)))


def detect_colors(image_bytes: bytes, max_colors: int = 3, min_share: float = 0.08) -> list[str]:
    """1-3 dominant colour names of the garment, ignoring the background colour."""
    try:
        opened = Image.open(io.BytesIO(image_bytes))
        opened.draft("RGB", (160, 160))  # cheap downscale for JPEGs
        img = opened.convert("RGBA")
    except Exception:  # noqa: BLE001 - unreadable/unsupported image: no colours rather than an error
        return []
    img.thumbnail((96, 96))
    w, h = img.size
    raw = img.tobytes()
    rgba = [(raw[i], raw[i + 1], raw[i + 2], raw[i + 3]) for i in range(0, len(raw), 4)]  # row-major
    pixels = [(r, g, b) for r, g, b, a in rgba if a > 128]  # skip transparent pixels
    if not pixels:
        return []
    # Background = average colour of the border; drop pixels close to it (product shots sit on a plain
    # backdrop). Comparing RGB distance, not colour names, keeps a white tee on an off-white backdrop.
    coords = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    border = [(r, g, b) for r, g, b, a in (rgba[y * w + x] for x, y in coords) if a > 128]
    garment = pixels
    if border:
        bg = [sum(p[i] for p in border) // len(border) for i in range(3)]

        def near_bg(p: tuple[int, int, int]) -> bool:
            return bool(sum((p[i] - bg[i]) ** 2 for i in range(3)) < 20**2)

        garment = [p for p in pixels if not near_bg(p)] or pixels

    counts = Counter(_nearest(p) for p in garment)
    total = sum(counts.values()) or 1
    return [name for name, n in counts.most_common(max_colors) if n / total >= min_share]


def colors_from_title(title: str | None) -> list[str]:
    text = _words(title or "")
    names = sorted(PALETTE, key=len, reverse=True)  # "light blue" before "blue"
    found: list[str] = []
    for name in names:
        if f" {name} " in text and not any(name in f for f in found):
            found.append(name)
    return found[:3]
