import { SHOP_URL } from "./env";
import { expect, test } from "./media";

/** TNC-16: product-link ingestion respects robots.txt and explains failures with an upload fallback. */
test("a shop page disallowed by robots.txt is refused with a clear message", async ({ page }) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(`${SHOP_URL}/private/members-only.html`);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByText("This shop doesn't allow automated access. Upload a photo of the item instead.")).toBeVisible();
});

test("a broken link shows a friendly error, not a raw API error", async ({ page }) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(`${SHOP_URL}/does-not-exist.html`);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByText(/The shop returned an error \(404\)\. Check the link, or upload a photo instead\./)).toBeVisible();
  await expect(page.getByText(/API 4\d\d/)).toHaveCount(0);
});
