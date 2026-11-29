---
name: outfit-stylist
description: Use when working on outfit pairing and recommendations in apps/api/app/services/stylist.py — matching bottoms/tops, summer and winter layers, shoes, hairstyles, accessories, shop links, the Claude prompt and JSON schema, or how suggestions are shown in web/mobile.
---

# Outfit stylist

Given an anchor garment (and, later, the user's saved wardrobe and preferences), return `OutfitSuggestions`: a list of `SuggestionItem { kind, title, reason, season, colors, links }`.

## Coverage for every request

- 1–2 complementary pieces (bottoms for a top, tops for a bottom; for a dress, use outerwear instead)
- 1 summer option and 1 winter or layering option (`outerwear`)
- 1–2 shoes
- 2 accessories
- 1 hairstyle (no links)

## Rules

- Colour coordination: base the palette on the anchor's dominant colours; use neutrals plus at most one accent.
- Every `reason` is one plain sentence about why the item pairs well.
- **Never** comment on body size or suggest changing it. Advice is about the clothes.
- Links: build them from the model's `search` phrase (`_shop_links`). Never invent product URLs. Retailer or affiliate APIs can replace the search link later.

## Implementation

- Model: `STYLIST_MODEL` (default `claude-opus-5-5`), called through the Anthropic Python SDK with the garment **image block** and **structured outputs** (`output_config.format` JSON schema). Server-side refusal fallback is enabled with `fallbacks="default"`.
- If you change the schema in `stylist.py`, update `SuggestionItem` in both `apps/api/app/models.py` and `packages/shared/src/schemas.ts`.
- With no `ANTHROPIC_API_KEY`, the service returns deterministic mock suggestions so web, mobile, and tests run offline.
- Tests must override settings so they never call the real API.
