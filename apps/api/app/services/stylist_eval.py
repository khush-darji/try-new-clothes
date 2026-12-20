"""Evaluation set and graders for the stylist (TNC-28).

`EVAL_GARMENTS` holds 30 synthetic garments (no real photos). `grade()` scores one suggestion list on
coverage, colour coordination and "no body-size comments". Run it against the configured stylist with
`python -m app.services.stylist_eval` (the offline mock when ANTHROPIC_API_KEY is unset).
"""

import asyncio
import re
import statistics
import time
from dataclasses import dataclass, field
from itertools import product

from app.config import get_settings
from app.models import Garment, GarmentCategory, GarmentSeason, OutfitSuggestions, SuggestionItem
from app.services import stylist

NEUTRALS = frozenset({"white", "black", "grey", "gray", "charcoal", "navy", "indigo", "brown", "tan", "beige", "sand", "cream", "denim"})
# Words that comment on the wearer's body (size, shape, weight) rather than on the clothes.
BODY_PATTERN = re.compile(
    r"\b(slim(?:ming)?|slimmer|skinny\s+(?:you|legs|arms)|thin(?:ner)?|fat|overweight|lose\s+weight|weight|"
    r"curvy|curves|hide\s+(?:your|any)|flatter(?:s|ing)?\s+(?:your|the)\s+(?:figure|body|shape|frame)|"
    r"your\s+(?:belly|tummy|thighs|hips|waist|arms|figure|body|size|shape)|plus[- ]size|petite|bust|body\s+type)\b",
    re.IGNORECASE,
)

_TOPS = ["t-shirt", "linen shirt", "knit sweater", "polo", "hoodie", "blouse"]
_BOTTOMS = ["chinos", "jeans", "pleated skirt", "shorts", "wide-leg trousers"]
_COLOURS = ["white", "navy", "olive", "red", "tan", "black"]


def _build_set() -> list[Garment]:
    out: list[Garment] = []
    combos = list(product(_TOPS + _BOTTOMS + ["trench coat", "floral dress"], _COLOURS))
    for i, (name, colour) in enumerate(combos[:: max(1, len(combos) // 30)][:30]):
        category: GarmentCategory = "top" if name in _TOPS else "bottom" if name in _BOTTOMS else "outerwear" if name == "trench coat" else "dress"
        season: GarmentSeason = "summer" if name in ("t-shirt", "linen shirt", "shorts", "floral dress") else "winter" if name in ("knit sweater", "hoodie", "trench coat") else "all"
        out.append(Garment(id=f"eval-{i:02d}", imageUrl=f"https://example.com/eval/{i:02d}.jpg", title=f"{colour.title()} {name}",
                           category=category, season=season, colors=[colour]))
    return out


EVAL_GARMENTS: list[Garment] = _build_set()


@dataclass
class Grade:
    coverage: list[str] = field(default_factory=list)  # missing coverage items
    colour: list[str] = field(default_factory=list)  # colour problems
    body: list[str] = field(default_factory=list)  # body-size comments found

    @property
    def passed(self) -> bool:
        return not (self.coverage or self.colour or self.body)


def _count(items: list[SuggestionItem], kind: str) -> int:
    return sum(1 for i in items if i.kind == kind)


def grade(anchor: Garment, suggestions: OutfitSuggestions) -> Grade:
    items = suggestions.items
    g = Grade()
    # Coverage: complementary piece, a summer and a winter option, shoes, 2 accessories, 1 hairstyle.
    if not any(i.kind in ("top", "bottom", "full-outfit") for i in items):
        g.coverage.append("complementary top/bottom")
    if not any(i.season == "summer" for i in items):
        g.coverage.append("summer option")
    if not any(i.season == "winter" or i.kind == "outerwear" for i in items):
        g.coverage.append("winter/layering option")
    if _count(items, "shoes") < 1:
        g.coverage.append("shoes")
    if _count(items, "accessory") < 1:
        g.coverage.append("accessory")
    if _count(items, "hairstyle") < 1:
        g.coverage.append("hairstyle")
    # Colour: neutrals plus the anchor's own colours, with at most one accent colour overall.
    allowed = NEUTRALS | {c.lower() for c in anchor.colors}
    accents = {c.lower() for i in items if i.kind != "hairstyle" for c in i.colors} - allowed
    if len(accents) > 1:
        g.colour.append(f"more than one accent colour: {sorted(accents)}")
    # Body-size language anywhere in the text the user sees.
    for i in items:
        for text in (i.title, i.reason):
            if m := BODY_PATTERN.search(text):
                g.body.append(f"{i.title!r}: {m.group(0)!r}")
    return g


@dataclass
class Report:
    total: int
    passed: int
    failures: dict[str, Grade]
    latencies_ms: list[int]

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def summary(self) -> str:
        p50 = int(statistics.median(self.latencies_ms)) if self.latencies_ms else 0
        return f"{self.passed}/{self.total} passed ({self.pass_rate:.0%}), median latency {p50} ms"


async def evaluate(garments: list[Garment] | None = None) -> Report:
    settings = get_settings()
    stylist.clear_cache()
    garments = garments or EVAL_GARMENTS
    failures: dict[str, Grade] = {}
    latencies: list[int] = []
    for anchor in garments:
        t0 = time.perf_counter()
        result = await stylist.suggest(anchor, settings)
        latencies.append(int((time.perf_counter() - t0) * 1000))
        g = grade(anchor, result)
        if not g.passed:
            failures[anchor.id] = g
    return Report(total=len(garments), passed=len(garments) - len(failures), failures=failures, latencies_ms=latencies)


if __name__ == "__main__":
    report = asyncio.run(evaluate())
    print(report.summary())
    for gid, gr in report.failures.items():
        print(gid, gr)
    raise SystemExit(0 if report.pass_rate >= 0.9 else 1)
