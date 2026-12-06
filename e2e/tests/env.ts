/** Shared e2e endpoints (must match playwright.config.ts). */
export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
/** Fixture "shop" (e2e/fixtures/shop) so product-link ingestion works offline. */
export const SHOP_URL = "http://localhost:8099";
export const PRODUCT_URL = `${SHOP_URL}/white-tee.html`;
export const JEANS_URL = `${SHOP_URL}/blue-jeans.html`;
export const JACKET_URL = `${SHOP_URL}/denim-jacket.html`;
