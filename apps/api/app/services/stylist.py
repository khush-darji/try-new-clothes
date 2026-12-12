"""Outfit suggestions with Claude: vision on the garment image + structured JSON output."""

import hashlib
import json
import time
from contextvars import ContextVar
from urllib.parse import parse_qs, quote_plus, urlparse

import anthropic

from app.config import Settings
from app.models import Garment, Link, OutfitSuggestions, SuggestionItem, SuggestMode, SuggestRequest
from app.services import products as product_search

SYSTEM = """You are a personal stylist. Given one garment, suggest pieces that pair well with it.
Cover: bottoms or tops (whichever complements the garment), one summer and one winter layering option,
shoes, two accessories, and one hairstyle. Keep colours coordinated and explain each choice in one sentence.
For each item give a short, specific shop search phrase in `search` (empty for hairstyles).
Never comment on the wearer's body size or suggest changing it.
When a wardrobe list is given, prefer pieces the user already owns: for a suggestion that matches an owned piece,
set `ownedGarmentId` to its id (otherwise an empty string)."""

# JSON schema for output_config.format (structured outputs).
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": ["bottom", "top", "outerwear", "shoes", "accessory", "hairstyle", "full-outfit"],
                    },
                    "title": {"type": "string"},
                    "reason": {"type": "string"},
                    "season": {"type": "string", "enum": ["summer", "winter", "spring", "autumn", "all"]},
                    "colors": {"type": "array", "items": {"type": "string"}},
                    "search": {"type": "string"},
                    "ownedGarmentId": {"type": "string"},
                },
                "required": ["kind", "title", "reason", "season", "colors", "search", "ownedGarmentId"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


def _shop_links(search: str) -> list[Link]:
    if not search:
        return []
    q = quote_plus(search)
    return [Link(label="Search Google Shopping", url=f"https://www.google.com/search?tbm=shop&q={q}")]


def _hair_reference(title: str) -> str:
    """Placeholder reference illustration (inline SVG, no external request or user data)."""
    label = title.replace("&", "and").replace("<", "").replace(">", "")
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240' viewBox='0 0 240 240'>"
        "<rect width='240' height='240' fill='#efe9df'/>"
        "<circle cx='120' cy='110' r='52' fill='#d9c9b4'/>"
        "<path d='M64 104c0-40 28-62 56-62s56 22 56 62c-18-22-38-30-56-30s-38 8-56 30z' fill='#6d4c3a'/>"
        f"<text x='120' y='214' font-size='16' text-anchor='middle' fill='#4a4540' font-family='sans-serif'>{label}</text>"
        "</svg>"
    )
    return "data:image/svg+xml;utf8," + quote_plus(svg).replace("+", "%20")


_SWATCH = {
    "white": "#f5f3ee", "black": "#2b2b2b", "grey": "#9a9a9a", "gray": "#9a9a9a", "charcoal": "#4a4a4f",
    "navy": "#1f2d4d", "indigo": "#2f3e6b", "blue": "#3f6fb5", "red": "#b3382c", "green": "#4c7a4a",
    "olive": "#6b6b3a", "brown": "#7a5236", "tan": "#c9a678", "beige": "#d8c7a8", "sand": "#d9c49a",
    "cream": "#f1e8d2", "pink": "#e3a3b4", "yellow": "#e2c24a", "orange": "#d9833a", "purple": "#6f4a8e",
}


def suggestion_swatch(title: str, colors: list[str]) -> str:
    """Placeholder garment image for a suggestion (inline SVG, no external request).

    Suggestions carry no product photo yet (real product data: TNC-29), so this stands in until then.
    """
    fill = next((_SWATCH[c.lower()] for c in colors if c.lower() in _SWATCH), "#cfc8bc")
    label = "".join(ch for ch in title if ch not in "&<>'\"")[:40]
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='240' height='320' viewBox='0 0 240 320'>"
        f"<rect width='240' height='320' fill='#efe9df'/><rect x='50' y='50' width='140' height='190' rx='16' fill='{fill}'/>"
        f"<text x='120' y='286' font-size='14' text-anchor='middle' fill='#4a4540' font-family='sans-serif'>{label}</text>"
        "</svg>"
    )
    return "data:image/svg+xml;utf8," + quote_plus(svg).replace("+", "%20")


def _hair_links(title: str) -> list[Link]:
    return [Link(label="See reference photos", url=f"https://www.google.com/search?tbm=isch&q={quote_plus(title + ' hairstyle')}")]


def _mock(garment: Garment) -> OutfitSuggestions:
    items = [
        SuggestionItem(kind="bottom", title="Straight-leg dark denim", reason="Neutral base that works with most tops.",
                       season="all", colors=["indigo"], links=_shop_links("straight leg dark jeans")),
        SuggestionItem(kind="shoes", title="White leather sneakers", reason="Clean and easy to match.",
                       season="all", colors=["white"], links=_shop_links("white leather sneakers")),
        SuggestionItem(kind="top", title="Linen short-sleeve shirt", reason="Light and breathable for hot days.",
                       season="summer", colors=["sand"], links=_shop_links("linen short sleeve shirt")),
        SuggestionItem(kind="outerwear", title="Wool overcoat", reason="Warm layer that keeps the look sharp.",
                       season="winter", colors=["charcoal"], links=_shop_links("charcoal wool overcoat")),
        SuggestionItem(kind="accessory", title="Leather belt", reason="Ties the neutrals together.",
                       season="all", colors=["brown"], links=_shop_links("brown leather belt")),
        SuggestionItem(kind="hairstyle", title="Textured crop", reason="Casual, low-maintenance finish.",
                       season="all", colors=[], links=_hair_links("Textured crop"),
                       referenceImageUrl=_hair_reference("Textured crop")),
    ]
    return OutfitSuggestions(anchorGarmentId=garment.id, items=items)


_OWNABLE = ("top", "bottom", "outerwear", "shoes")


def _owned_item(item: SuggestionItem, g: Garment) -> SuggestionItem:
    """The suggestion rewritten as a piece the user already owns (no shop links)."""
    title = g.title or f"Your {g.category}"
    return item.model_copy(update={
        "title": title, "reason": f"You own this. {item.reason}", "colors": g.colors or item.colors,
        "links": [], "referenceImageUrl": g.imageUrl, "ownedGarmentId": g.id,
    })


def _fits_season(item: SuggestionItem, g: Garment) -> bool:
    return "all" in (item.season, g.season) or item.season == g.season


def apply_wardrobe(items: list[SuggestionItem], wardrobe: list[Garment], mode: SuggestMode) -> list[SuggestionItem]:
    """Swap suggestions for owned pieces of the same kind (each piece once), then filter by mode.

    "wardrobe" keeps only owned pieces and hairstyles (nothing to buy); "mixed" keeps the rest as shop ideas.
    """
    if mode == "shop":
        return items
    taken = {i.ownedGarmentId for i in items if i.ownedGarmentId}
    pool = [g for g in wardrobe if g.category in _OWNABLE and g.id not in taken]
    out: list[SuggestionItem] = []
    for it in items:
        if it.ownedGarmentId is None and it.kind in _OWNABLE:
            match = next((g for g in pool if g.category == it.kind and _fits_season(it, g)), None)
            if match is not None:
                pool.remove(match)
                it = _owned_item(it, match)
        out.append(it)
    if mode == "wardrobe":
        out = [i for i in out if i.ownedGarmentId or i.kind == "hairstyle"]
    return out


# TNC-28: live suggestions are cached per garment (and mode / wardrobe), so repeat views cost nothing.
CACHE_TTL_SECONDS = 24 * 3600
_CACHE_MAX = 512
_cache: dict[str, tuple[float, OutfitSuggestions]] = {}
# True when the last suggest() call in this task was answered from the cache (usage tracking bills it as free).
last_call_cached: ContextVar[bool] = ContextVar("stylist_last_call_cached", default=False)


def clear_cache() -> None:
    _cache.clear()


def _cache_key(garment: Garment, others: list[Garment], mode: SuggestMode, settings: Settings) -> str:
    wardrobe = sorted(f"{g.id}:{g.category}:{g.season}:{','.join(g.colors)}:{g.title}" for g in others)
    raw = "|".join([settings.stylist_model, garment.id, garment.imageUrl, garment.category, mode, *wardrobe])
    return hashlib.sha256(raw.encode()).hexdigest()


async def suggest(
    garment: Garment, settings: Settings, wardrobe: list[Garment] | None = None, mode: SuggestMode = "shop"
) -> OutfitSuggestions:
    last_call_cached.set(False)
    others = [g for g in (wardrobe or []) if g.id != garment.id] if mode != "shop" else []
    if not settings.anthropic_api_key:
        base = _mock(garment)
        return base.model_copy(update={"items": apply_wardrobe(base.items, others, mode)})

    key = _cache_key(garment, others, mode, settings)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SECONDS:
        last_call_cached.set(True)
        return hit[1].model_copy(deep=True)

    owned_text = ""
    if others:
        lines = "; ".join(f"{g.id}: {g.title or g.category} ({g.category}, {g.season}, {'/'.join(g.colors) or 'no colour'})" for g in others)
        owned_text = f" Wardrobe: {lines}."
    owned = {g.id: g for g in others}
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.beta.messages.create(
        model=settings.stylist_model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "url", "url": garment.imageUrl}},
                    {"type": "text", "text": f"Garment: {garment.title or 'see image'} (category: {garment.category}).{owned_text}"},
                ],
            }
        ],
    )
    if response.stop_reason == "refusal":
        base = _mock(garment)
        return base.model_copy(update={"items": apply_wardrobe(base.items, others, mode)})

    text = next(b.text for b in response.content if b.type == "text")
    raw = json.loads(text)["items"]
    items = [
        SuggestionItem(
            **{k: v for k, v in it.items() if k not in ("search", "ownedGarmentId")},
            links=_hair_links(it["title"]) if it["kind"] == "hairstyle" else _shop_links(it["search"]),
            referenceImageUrl=_hair_reference(it["title"]) if it["kind"] == "hairstyle" else None,
        )
        for it in raw
    ]
    for i, it in enumerate(raw):  # trust only ids from the wardrobe we sent
        g = owned.get(it.get("ownedGarmentId", ""))
        if g is not None and items[i].kind in _OWNABLE and g.category == items[i].kind:
            items[i] = _owned_item(items[i], g)
    result = OutfitSuggestions(anchorGarmentId=garment.id, items=apply_wardrobe(items, others, mode))
    if len(_cache) >= _CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[key] = (time.monotonic(), result.model_copy(deep=True))
    return result


_SHOPPABLE = {"top", "bottom", "outerwear", "shoes", "accessory"}


async def attach_products(result: OutfitSuggestions, settings: Settings, req: SuggestRequest) -> OutfitSuggestions:
    """TNC-29: add 2-3 real products to each shop item. Cached suggestions stay filter-free; owned pieces get none.

    The search link stays on every item, so an empty product list falls back to it.
    """
    items = []
    for it in result.items:
        if it.kind in _SHOPPABLE and not it.ownedGarmentId and it.links:
            query = parse_qs(urlparse(it.links[0].url).query).get("q", [""])[0]
            found = await product_search.search(
                query, settings, region=req.region, currency=req.currency, budget_min=req.budgetMin, budget_max=req.budgetMax
            )
            it = it.model_copy(update={"products": found})
        items.append(it)
    return result.model_copy(update={"items": items})
