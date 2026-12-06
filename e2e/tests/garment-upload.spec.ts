import path from "node:path";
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
