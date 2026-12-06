import path from "node:path";
import { API_URL } from "./env";
import { expect, shot, test } from "./media";

const ME = path.join(__dirname, "../fixtures/me.png");

/** TNC-12: upload several photos of myself, pick the default for try-on, delete any. */
test("add photos, choose the default and delete one", async ({ page, request }, testInfo) => {
  for (const p of await (await request.get(`${API_URL}/photos`)).json()) await request.delete(`${API_URL}/photos/${p.id}`); // earlier specs may have left some
  await page.goto("/photos");
  await expect(page.getByText("No photos yet")).toBeVisible();
  await expect(page.getByText("Full body, head to feet")).toBeVisible(); // guidance

  await page.getByLabel("Add a photo of me").setInputFiles(ME);
  const first = page.getByRole("article", { name: "Default photo" });
  await expect(first).toHaveCount(1); // the first photo becomes the default
  const img = first.getByRole("img");
  await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);

  await page.getByLabel("Add a photo of me").setInputFiles(ME);
  await expect(page.getByRole("article")).toHaveCount(2);
  await expect(page.getByRole("article", { name: "Default photo" })).toHaveCount(1);
  await shot(page, testInfo, "my-photos");

  await page.getByRole("article", { name: "Photo" }).getByRole("button", { name: "Use for try-on" }).click();
  await expect(page.getByRole("article", { name: "Photo" }).getByRole("button", { name: "Use for try-on" })).toHaveCount(1);

  await page.getByRole("article", { name: "Default photo" }).getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(page.getByRole("article", { name: "Default photo" })).toHaveCount(1); // the other one is promoted

  await page.getByRole("article").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No photos yet")).toBeVisible();
});

test("a photo that is too small or not a photo is rejected with a clear message", async ({ page }) => {
  await page.goto("/photos");
  await page.getByLabel("Add a photo of me").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  await expect(page.getByText("Upload a JPEG, PNG or WebP photo.")).toBeVisible();
  await page.getByLabel("Add a photo of me").setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/too small/)).toBeVisible();
});
