---
name: garment-ingestion
description: Use when handling how users add clothes — uploaded garment photos or product page links — in apps/api/app/services/ingest/ (fetch.py guards, parsers.py retailer parsers), including scraping product metadata (Open Graph, JSON-LD), extracting the product image, price, and brand, background removal, or categorising garments.
---

# Garment ingestion

Input is a `GarmentSource`: `{kind:"upload", imageUrl}` or `{kind:"link", productUrl}`. Output is a `Garment`.

## Link flow

1. Fetch the page with a generic user agent, follow redirects, 15 s timeout.
2. Read `og:title` and `og:image`, then JSON-LD `@type: Product` (name, image, offers.price, priceCurrency, brand).
3. If no image is found, return 422 with a message asking the user to upload a photo.
4. Then (TODO) remove the background from the product image, detect the category and dominant colours, and store a normalised PNG.

## Rules

- Respect robots.txt and retailer terms. Prefer official product feeds or affiliate APIs when available.
- Never store retailer pages; keep only the metadata and the normalised garment image.
- Treat fetched HTML as untrusted: no script execution, and cap the download size.
- Add retailer-specific parsers as small functions keyed by domain, each with a saved HTML fixture test.
