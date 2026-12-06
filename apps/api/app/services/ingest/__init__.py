"""Turn a product link or an uploaded image into a Garment (TNC-16).

Links are fetched safely (see fetch.py), then parsed by a retailer-specific parser when we know
the shop, falling back to the generic Open Graph / JSON-LD parser for everything else.
"""

from app.config import Settings, get_settings
from app.models import Garment, GarmentSource, GarmentSourceLink
from app.services import classify
from app.services.ingest.errors import IngestError
from app.services.ingest.fetch import fetch_html, fetch_image
from app.services.ingest.parsers import parse_product

__all__ = ["IngestError", "ingest", "parse_product"]


async def ingest(
    source: GarmentSource,
    settings: Settings | None = None,
    upload: tuple[str, bytes] | None = None,
) -> Garment:
    """`upload` = (public image URL, bytes) for a photo the user uploaded via POST /uploads."""
    settings = settings or get_settings()
    if upload is not None:
        garment = Garment(imageUrl=upload[0])
        return await enrich(garment, settings, image=upload[1])
    garment = await _from_source(source, settings)
    return await enrich(garment, settings)


async def enrich(garment: Garment, settings: Settings, image: bytes | None = None) -> Garment:
    """Detect category, season and colours (TNC-18). Users can correct them afterwards."""
    category = classify.detect_category(garment.title) or garment.category
    image = image or await fetch_image(garment.imageUrl, settings)
    colors = (classify.detect_colors(image) if image else []) or classify.colors_from_title(garment.title)
    return garment.model_copy(
        update={
            "category": category,
            "season": classify.detect_season(garment.title, category),
            "colors": colors,
        }
    )


async def _from_source(source: GarmentSource, settings: Settings) -> Garment:
    if not isinstance(source, GarmentSourceLink):
        if source.imageUrl is None:  # uploadId sources are resolved by the router
            raise IngestError("Upload a photo first.")
        return Garment(imageUrl=str(source.imageUrl))
    url = str(source.productUrl)
    html, final_url = await fetch_html(url, settings)
    product = parse_product(html, final_url)
    if not product.image:
        raise IngestError("We couldn't find a product photo on that page. Upload a photo of it instead.")
    return Garment(
        title=product.title,
        imageUrl=product.image,
        productUrl=url,
        brand=product.brand,
        price=product.price,
    )
