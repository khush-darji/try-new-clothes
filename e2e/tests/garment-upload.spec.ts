import path from "node:path";
import { API_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-15: add a garment by uploading a photo from the wardrobe page. */
test("upload a garment photo and see it, classified, in my wardrobe", async ({ page }, testInfo) => {
  await page.goto("/wardrobe");
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();

  const card = page.getByRole("article", { name: "Untitled garment" }).first(); // newest first
  await expect(card.locator(".chip", { hasText: /^red$/ })).toBeVisible(); // colour read from the upload
  const img = card.getByRole("img");
  await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  await shot(page, testInfo, "garment-upload");
});

test("a file that isn't a photo is rejected with a clear message", async ({ page }) => {
  await page.goto("/wardrobe");
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not a photo"),
  });
  await expect(page.getByText("Upload a JPEG, PNG or WebP photo.")).toBeVisible();
});

/** TNC-17: the backdrop is removed and the cut-out is stored next to the original photo. */
test("a garment photo on a plain backdrop becomes a transparent cut-out", async ({ page, request }, testInfo) => {
  await page.goto("/wardrobe");
  await page
    .getByLabel("Garment photo", { exact: true })
    .setInputFiles(path.join(__dirname, "../fixtures/blue-tee-on-white.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();

  const card = page.getByRole("article", { name: "Untitled garment" }).first();
  const img = card.getByRole("img");
  await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(1024); // standard canvas

  const [newest] = await (await request.get(`${API_URL}/garments`)).json();
  expect(newest.originalImageUrl).toBeTruthy();
  expect(newest.imageUrl).not.toBe(newest.originalImageUrl);
  const cut = await request.get(newest.imageUrl);
  expect(cut.headers()["content-type"]).toBe("image/png");
  await shot(page, testInfo, "garment-cutout");
});

/** TNC-68: star a garment and filter the wardrobe to favourites. */
test("favourite a garment and filter to favourites only", async ({ page }, testInfo) => {
  await page.goto("/wardrobe");
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();
  const card = page.getByRole("article", { name: "Untitled garment" }).first();
  await card.getByRole("button", { name: "Favourite Untitled garment" }).click();
  await expect(card.getByRole("button", { name: "Unfavourite Untitled garment" })).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("Favourites only").check();
  await expect(page.getByRole("article").getByRole("button", { name: /^Unfavourite/ }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /^Favourite / })).toHaveCount(0);
  await shot(page, testInfo, "wardrobe-favourites");
});

/** TNC-69: rename a garment and set its brand from the "Correct details" form. */
test("rename a garment and set its brand", async ({ page }, testInfo) => {
  await page.goto("/wardrobe");
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();
  const card = page.getByRole("article", { name: "Untitled garment" }).first();
  await card.getByRole("button", { name: "Correct details" }).click();
  await card.getByLabel("Name", { exact: true }).fill("Crimson Linen Tee");
  await card.getByLabel("Brand", { exact: true }).fill("Northline Studio");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { name: "Crimson Linen Tee" })).toBeVisible();
  await page.getByPlaceholder("Name, brand, colour…").fill("northline");
  await expect(page.getByRole("article", { name: "Crimson Linen Tee" })).toBeVisible();
  await shot(page, testInfo, "wardrobe-renamed");
});

/** TNC-67: remove a garment from the wardrobe (with a confirm step). */
test("remove a garment from my wardrobe after confirming", async ({ page }, testInfo) => {
  await page.goto("/wardrobe");
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();

  const cards = page.getByRole("article", { name: "Untitled garment" });
  const before = await cards.count();
  const card = cards.first(); // newest first
  await card.getByRole("button", { name: "Remove Untitled garment" }).click();
  await expect(card.getByText("Remove from wardrobe?")).toBeVisible();
  await shot(page, testInfo, "wardrobe-remove-confirm");

  // Keep: nothing is removed.
  await card.getByRole("button", { name: "Keep" }).click();
  await expect(cards).toHaveCount(before);

  await card.getByRole("button", { name: "Remove Untitled garment" }).click();
  await card.getByRole("button", { name: "Yes, remove" }).click();
  await expect(cards).toHaveCount(before - 1);
  await shot(page, testInfo, "wardrobe-removed");
});
