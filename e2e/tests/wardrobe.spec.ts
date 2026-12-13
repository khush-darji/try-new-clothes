import { PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-18: garments are auto-classified, listed in My wardrobe with filters, and can be corrected. */
test("a new garment is classified, filterable and correctable", async ({ page }, testInfo) => {
  // Add the fixture tee (title "Classic White Tee", white tee on a beige backdrop).
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();

  await page.getByRole("link", { name: "My wardrobe" }).click();
  await expect(page.getByRole("heading", { name: "My wardrobe" })).toBeVisible();
  const card = page.getByRole("article", { name: "Classic White Tee" }).first(); // newest first
  await expect(card.getByText("top · all seasons")).toBeVisible();
  await expect(card.locator(".chip", { hasText: /^white$/ })).toBeVisible(); // colour from the image
  await shot(page, testInfo, "wardrobe");

  // Filters: it's a top, so the shoes filter hides it.
  await page.getByLabel("Category").first().selectOption("shoes");
  await expect(page.getByRole("article", { name: "Classic White Tee" })).toHaveCount(0);
  // TNC-82: while filtering the wardrobe says how many pieces match; Clear filters resets everything.
  await expect(page.getByTestId("wardrobe-result-count")).toHaveText(/^Showing \d+ of \d+ pieces?$/);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByLabel("Category").first()).toHaveValue("");
  await expect(page.getByTestId("wardrobe-result-count")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();

  // Search (TNC-66): matches the title, ignores case, and shows an empty state.
  await page.getByLabel("Search wardrobe").fill("white TEE");
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();
  await page.getByLabel("Search wardrobe").fill("no-such-garment-xyz");
  await expect(page.getByText("No garments match.")).toBeVisible();
  await expect(page.getByRole("article", { name: "Classic White Tee" })).toHaveCount(0);
  await page.getByLabel("Search wardrobe").fill("");

  // Sort (TNC-70): the order control re-queries and keeps the garment visible.
  const sorted = page.waitForRequest((r) => r.url().includes("/garments") && r.url().includes("sort=name"));
  await page.getByLabel("Sort").selectOption("name");
  await sorted;
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();
  const oldest = page.waitForRequest((r) => r.url().includes("/garments") && r.url().includes("sort=oldest"));
  await page.getByLabel("Sort").selectOption("oldest");
  await oldest;
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();
  // Wait for the re-queried list to render before using a card, or it can be replaced mid-click.
  const newest = page.waitForResponse((r) => r.url().includes("/garments") && r.url().includes("sort=newest"));
  await page.getByLabel("Sort").selectOption("newest");
  await newest;
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();

  // Correct the detection: outerwear, winter.
  await card.getByRole("button", { name: "Correct details" }).click();
  await card.getByLabel("Category").selectOption("outerwear");
  await card.getByLabel("Season").selectOption("winter");
  await card.getByRole("button", { name: "Save" }).click();
  await page.locator("#f-category").selectOption("outerwear");
  await page.locator("#f-season").selectOption("winter");
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first().getByText("outerwear · winter")).toBeVisible();
});
