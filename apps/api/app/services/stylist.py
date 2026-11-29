"""Outfit suggestions with Claude: vision on the garment image + structured JSON output."""

import json
from urllib.parse import quote_plus

import anthropic

from app.config import Settings
from app.models import Garment, Link, OutfitSuggestions, SuggestionItem

SYSTEM = """You are a personal stylist. Given one garment, suggest pieces that pair well with it.
Cover: bottoms or tops (whichever complements the garment), one summer and one winter layering option,
shoes, two accessories, and one hairstyle. Keep colours coordinated and explain each choice in one sentence.
For each item give a short, specific shop search phrase in `search` (empty for hairstyles).
Never comment on the wearer's body size or suggest changing it."""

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
                },
                "required": ["kind", "title", "reason", "season", "colors", "search"],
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


def _mock(garment: Garment) -> OutfitSuggestions:
    items = [
        SuggestionItem(kind="bottom", title="Straight-leg dark denim", reason="Neutral base that works with most tops.",
                       season="all", colors=["indigo"], links=_shop_links("straight leg dark jeans")),
        SuggestionItem(kind="shoes", title="White leather sneakers", reason="Clean and easy to match.",
                       season="all", colors=["white"], links=_shop_links("white leather sneakers")),
        SuggestionItem(kind="hairstyle", title="Textured crop", reason="Casual, low-maintenance finish.",
                       season="all", colors=[], links=[]),
    ]
    return OutfitSuggestions(anchorGarmentId=garment.id, items=items)


async def suggest(garment: Garment, settings: Settings) -> OutfitSuggestions:
    if not settings.anthropic_api_key:
        return _mock(garment)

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
                    {"type": "text", "text": f"Garment: {garment.title or 'see image'} (category: {garment.category})."},
                ],
            }
        ],
    )
    if response.stop_reason == "refusal":
        return _mock(garment)

    text = next(b.text for b in response.content if b.type == "text")
    raw = json.loads(text)["items"]
    items = [
        SuggestionItem(**{k: v for k, v in it.items() if k != "search"}, links=_shop_links(it["search"])) for it in raw
    ]
    return OutfitSuggestions(anchorGarmentId=garment.id, items=items)
