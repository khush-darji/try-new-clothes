import fs from "node:fs";
import path from "node:path";
import { API_URL, JACKET_URL, JEANS_URL, PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/**
 * TNC-43: the core journey through the UI with mock providers:
 * add a garment from a product link -> try it on -> matching suggestions -> save the look -> see it.
 */
test("add garment from a link, try on, get suggestions, save the look", async ({ page }, testInfo) => {
  const lookName = `E2E look ${testInfo.project.name} ${Date.now()}`;

  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("radio", { name: "Walking" }).check({ force: true });
  await page.getByRole("button", { name: "Try it on" }).click();

  // Try-on result (mock provider renders the garment image).
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  // Garment metadata came from the product page (Open Graph / JSON-LD).
  await expect(page.getByLabel("Look name")).toHaveValue("Look with Classic White Tee");

  // Matching suggestions with shop links.
  await expect(page.getByRole("heading", { name: "Goes well with" })).toBeVisible();
  const cards = page.locator("section", { has: page.getByRole("heading", { name: "Goes well with" }) }).locator(".card");
  await expect(cards).not.toHaveCount(0);
  await expect(page.getByRole("link", { name: "Search Google Shopping" }).first()).toBeVisible();
  // TNC-30: suggestions are grouped into sections; hairstyle cards show a reference image.
  for (const id of ["matching", "summer", "winter", "shoes", "accessories", "hairstyle"]) {
    await expect(page.getByTestId(`suggestions-${id}`)).toBeVisible();
  }
  await expect(page.getByTestId("suggestions-hairstyle").getByRole("img", { name: /reference/ })).toBeVisible();
  await expect(page.getByTestId("suggestions-summer").getByText(/Colours:/)).toBeVisible();
  await shot(page, testInfo, "try-on-suggestions-sections");
  await shot(page, testInfo, "try-on-result");

  // Save the look and find it in Saved looks.
  await page.getByLabel("Look name").fill(lookName);
  await page.getByRole("button", { name: "Save look" }).click();
  await expect(page.getByRole("status")).toContainText(`Saved “${lookName}”`);
  await page.getByRole("link", { name: "View saved looks" }).click();
  await expect(page.getByRole("heading", { name: lookName })).toBeVisible();
  await expect(page.getByText(/1 item · .*AR\/VR export: not started/).first()).toBeVisible();
  await shot(page, testInfo, "look-saved");
});

test("light makeup is off by default and is sent when switched on (TNC-21)", async ({ page }, testInfo) => {
  await page.goto("/try-on");
  const toggle = page.getByTestId("makeup-toggle");
  await expect(toggle).not.toBeChecked();
  await expect(page.getByText(/Your face is always kept as it is/)).toBeVisible();
  await toggle.check();
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  const req = page.waitForRequest((r) => r.url().endsWith("/try-on") && r.method() === "POST");
  await page.getByRole("button", { name: "Try it on" }).click();
  expect((await req).postDataJSON().makeup).toBe("light");
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  await shot(page, testInfo, "try-on-light-makeup");
});

test("a product page without an image shows a helpful error", async ({ page }) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL.replace("white-tee.html", "no-image.html"));
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByText("We couldn't find a product photo on that page. Upload a photo of it instead.")).toBeVisible();
});

// TNC-22: a full outfit (tee + jeans + jacket) is tried on at once, layered bottom -> top -> outerwear.
test("try on a three-piece outfit and save it as one look", async ({ page }, testInfo) => {
  const lookName = `E2E outfit ${testInfo.project.name} ${Date.now()}`;
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Add another piece" }).click();
  await page.getByLabel("Extra piece 1 link").fill(JACKET_URL);
  await page.getByRole("button", { name: "Add another piece" }).click();
  await page.getByLabel("Extra piece 2 link").fill(JEANS_URL);
  await expect(page.getByRole("button", { name: "Add another piece" })).toHaveCount(0); // max 3 pieces
  await shot(page, testInfo, "outfit-three-pieces");
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();

  await page.getByLabel("Look name").fill(lookName);
  await page.getByRole("button", { name: "Save look" }).click();
  await expect(page.getByRole("status")).toContainText(`Saved “${lookName}”`);
  await page.getByRole("link", { name: "View saved looks" }).click();
  await expect(page.getByText(/3 items/).first()).toBeVisible();
  await shot(page, testInfo, "outfit-saved");
});

// TNC-23: result screen actions: retry, jump to matches, before/after compare.
test("result screen: try again, see matching pieces, before/after slider", async ({ page }, testInfo) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByLabel("Your photo (optional, for before/after)").setInputFiles({
    name: "me.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
      "base64",
    ),
  });
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Before" })).toBeVisible();
  await page.getByLabel("Before / after").fill("20");
  await shot(page, testInfo, "result-before-after");

  await page.getByRole("link", { name: "See matching pieces" }).click();
  await expect(page.getByRole("heading", { name: "Goes well with" })).toBeInViewport();

  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
});

// TNC-31: one tap on a suggestion renders it together with the current outfit.
test("try a suggested piece with my outfit", async ({ page }, testInfo) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();

  // Clothes and shoes get the button; accessories and hairstyles do not (yet).
  await expect(page.getByTestId("suggestions-accessories").getByRole("button", { name: /^Try .* with my outfit$/ })).toHaveCount(0);
  await expect(page.getByTestId("suggestions-hairstyle").getByRole("button", { name: /^Try .* with my outfit$/ })).toHaveCount(0);
  await expect(page.getByTestId("suggestions-shoes").getByRole("button", { name: /^Try .* with my outfit$/ })).toHaveCount(1);

  // The anchor is a top, so the suggested bottom joins it.
  await page.getByRole("button", { name: "Try Straight-leg dark denim with my outfit" }).click();
  await expect(page.getByRole("status").first()).toContainText("Added “Straight-leg dark denim” to your outfit (2 pieces)");
  await shot(page, testInfo, "try-suggestion-added");

  // Shoes work too; saving then keeps all three pieces in one look.
  await page.getByRole("button", { name: "Try White leather sneakers with my outfit" }).click();
  await expect(page.getByRole("status").first()).toContainText("(3 pieces)");
  await expect(page.getByRole("button", { name: /^Try .* with my outfit$/ }).first()).toBeDisabled(); // max 3 pieces
  await page.getByRole("button", { name: "Save look" }).click();
  await page.getByRole("link", { name: "View saved looks" }).click();
  await expect(page.getByText(/3 items/).first()).toBeVisible();
});

test("a suggestion for a layer that is already taken shows a helpful error", async ({ page }) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  // The anchor is already a top, and the summer suggestion is another top.
  await page.getByRole("button", { name: "Try Linen short-sleeve shirt with my outfit" }).click();
  await expect(page.getByText(/at most one garment per layer/i)).toBeVisible();
});

// TNC-33: suggestions can use what the user already owns.
test("suggestions use my wardrobe: You own this, wardrobe first, only my wardrobe", async ({ page, request }, testInfo) => {
  const jeans = await (await request.post(`${API_URL}/garments`, { data: { kind: "link", productUrl: JEANS_URL } })).json();
  expect(jeans.category).toBe("bottom");

  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();

  // Default: shop ideas only, nothing marked as owned.
  await expect(page.getByRole("button", { name: "Shop new items" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("owned-badge")).toHaveCount(0);

  // Wardrobe first: the owned jeans replace the shop idea for the bottom.
  await page.getByRole("button", { name: "Wardrobe first" }).click();
  await expect(page.getByRole("button", { name: "Wardrobe first" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("suggestions-matching").getByTestId("owned-badge").first()).toBeVisible();
  await expect(page.getByTestId("suggestions-accessories")).toBeVisible(); // shop ideas stay for what I don't own
  await shot(page, testInfo, "suggestions-wardrobe-first");

  // Only my wardrobe: nothing to buy.
  await page.getByRole("button", { name: "Only my wardrobe" }).click();
  await expect(page.getByTestId("suggestions-accessories")).toHaveCount(0);
  await expect(page.getByTestId("owned-badge").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Search Google Shopping" })).toHaveCount(0);
  await shot(page, testInfo, "suggestions-only-wardrobe");

  // Trying an owned piece reuses it (no duplicate in the wardrobe) and adds it to the outfit.
  const before = (await (await request.get(`${API_URL}/garments`)).json()).length;
  await page.getByTestId("suggestions-matching").getByRole("button", { name: /^Try .* with my outfit$/ }).first().click();
  await expect(page.getByRole("status").first()).toContainText("(2 pieces)");
  expect((await (await request.get(`${API_URL}/garments`)).json()).length).toBe(before);
});

test("suggestions show real products and respect currency and budget filters (TNC-29)", async ({ page }, testInfo) => {
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("heading", { name: "Goes well with" })).toBeVisible();

  // Products (2-3 per shop suggestion) with price and link; the search link stays as a fallback.
  const products = page.getByTestId("suggestions-shoes").getByTestId("product");
  await expect(products.first()).toContainText("$");
  expect(await products.count()).toBeGreaterThanOrEqual(2);
  await expect(page.getByTestId("suggestions-shoes").getByRole("link", { name: "Search Google Shopping" })).toBeVisible();
  await shot(page, testInfo, "suggestions-products");

  // Currency filter.
  await page.getByLabel("Currency").selectOption("GBP");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByTestId("suggestions-shoes").getByTestId("product").first()).toContainText("£");

  // A budget nothing fits: no products, only the search link.
  await page.getByLabel("Max price").fill("1");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByTestId("product")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Search Google Shopping" }).first()).toBeVisible();
  await shot(page, testInfo, "suggestions-products-fallback");
});

/** TNC-32: preview a suggested hairstyle on my photo; only the hair changes and I can toggle back. */
test("preview a hairstyle on my photo and toggle back to the original (TNC-32)", async ({ page, request }, testInfo) => {
  const clearPhotos = async () => {
    for (const p of await (await request.get(`${API_URL}/photos`)).json()) await request.delete(`${API_URL}/photos/${p.id}`);
  };
  await clearPhotos();
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();
  const block = page.getByTestId("suggestions-hairstyle");
  await expect(block).toBeVisible();
  // No photo yet: a clear message, nothing is rendered.
  await block.getByRole("button", { name: /^Preview .* on my photo$/ }).click();
  await expect(block.getByTestId("hairstyle-error")).toContainText("Add a photo of yourself first.");

  // With a photo: the new hairstyle shows, and Original / New hairstyle toggles.
  const me = fs.readFileSync(path.join(__dirname, "../fixtures/me.png"));
  expect((await request.post(`${API_URL}/photos`, { data: me, headers: { "content-type": "image/png" } })).ok()).toBeTruthy();
  await block.getByRole("button", { name: /^Preview .* on my photo$/ }).click();
  await expect(block.getByTestId("hairstyle-new")).toBeVisible();
  await expect(block.getByText("Only your hair changed")).toBeVisible();
  await shot(page, testInfo, "hairstyle-preview-new");
  await block.getByRole("button", { name: "Original" }).click();
  await expect(block.getByTestId("hairstyle-original")).toBeVisible();
  await expect(block.getByTestId("hairstyle-new")).toHaveCount(0);
  await shot(page, testInfo, "hairstyle-preview-original");
  await block.getByRole("button", { name: "New hairstyle" }).click();
  await expect(block.getByTestId("hairstyle-new")).toBeVisible();
  await clearPhotos();
});
