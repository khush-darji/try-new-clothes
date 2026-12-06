"""Turn a product link or an uploaded image into a Garment (TNC-16).

Links are fetched safely (see fetch.py), then parsed by a retailer-specific parser when we know
the shop, falling back to the generic Open Graph / JSON-LD parser for everything else.
"""

from app.config import Settings, get_settings
from app.models import Garment, GarmentSource, GarmentSourceLink
from app.services.ingest.errors import IngestError
from app.services.ingest.fetch import fetch_html
from app.services.ingest.parsers import parse_product

__all__ = ["IngestError", "ingest", "parse_product"]


async def ingest(source: GarmentSource, settings: Settings | None = None) -> Garment:
    if not isinstance(source, GarmentSourceLink):
        return Garment(imageUrl=str(source.imageUrl))
    url = str(source.productUrl)
    html, final_url = await fetch_html(url, settings or get_settings())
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
