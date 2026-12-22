import path from "node:path";
import { PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/**
 * A paced walkthrough recorded as video for PR and Jira review.
 * Keep it in sync with new features (see CLAUDE.md: "E2E tests are mandatory").
 */
test("walkthrough", { tag: "@video" }, async ({ page }, testInfo) => {
  const pause = () => page.waitForTimeout(1200);
  const name = `Walkthrough look (${testInfo.project.name}, ${new Date().toISOString().slice(11, 19)})`;

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "See it on you before you buy it." })).toBeVisible();
  await pause();

  await page.getByRole("link", { name: "Try on", exact: true }).click();
  await page.getByLabel("Product link").pressSequentially(PRODUCT_URL, { delay: 30 });
  await page.getByRole("radio", { name: "Standing, three-quarter" }).check({ force: true });
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  await pause();
  await page.getByRole("heading", { name: "Goes well with" }).scrollIntoViewIfNeeded();
  await pause();

  // One tap on a suggestion adds it to the outfit (TNC-31).
  await page.getByRole("button", { name: "Try Straight-leg dark denim with my outfit" }).click();
  await expect(page.getByRole("status").first()).toContainText("(2 pieces)");
  await pause();

  await page.getByLabel("Look name").fill(name);
  await page.getByRole("button", { name: "Save look" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved" })).toBeVisible();
  await pause();

  await page.getByRole("link", { name: "View saved looks" }).click();
  await expect(page.getByTestId("looks-summary")).toContainText(/\d+ looks? · \d+ favourites?/); // TNC-78
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await pause();

  // Share a look via a private link (TNC-36): off until the owner creates it.
  await page.getByRole("link", { name }).click();
  await page.getByRole("button", { name: "Create private link" }).click();
  await expect(page.getByLabel("Private link")).toBeVisible();
  await shot(page, testInfo, "look-share-link");
  await pause();

  // Wardrobe (TNC-18): the tee was classified automatically.
  await page.getByRole("link", { name: "My wardrobe" }).click();
  await expect(page.getByRole("article", { name: "Classic White Tee" }).first()).toBeVisible();
  // TNC-15: add a garment from a photo.
  await page.getByLabel("Garment photo", { exact: true }).setInputFiles(path.join(__dirname, "../fixtures/red-tee.png"));
  await expect(page.getByText(/Added to your wardrobe as/)).toBeVisible();
  // TNC-71: the summary line counts my pieces (the tee plus the uploaded red tee, at least).
  await expect(page.getByTestId("wardrobe-summary")).toContainText(/\d+ pieces · 0 favourites/);
  // ...and each category in the filter shows how many pieces I own in it.
  await expect(page.locator("#f-category option[value='top']")).toHaveText(/^top \(\d+\)$/);
  await shot(page, testInfo, "wardrobe-upload");
  await pause();

  // My photos (TNC-12): add a photo of myself; the first becomes the default for try-on.
  await page.getByRole("link", { name: "My photos" }).click();
  await page.getByLabel("Add a photo of me").setInputFiles(path.join(__dirname, "../fixtures/me.png"));
  await expect(page.getByRole("article", { name: "Default photo" })).toHaveCount(1);
  await shot(page, testInfo, "my-photos");
  await pause();

  // Body profile (TNC-13): optional measurements that keep the user's size locked.
  // Wait for the saved profile to load before typing, or it can overwrite what was typed.
  const profileLoaded = page.waitForResponse((r) => r.url().endsWith("/me/body-profile") && r.request().method() === "GET");
  await page.getByRole("link", { name: "My profile" }).click();
  await profileLoaded;
  await page.getByLabel(/Height \(cm\)/).fill("");
  await page.getByLabel(/Height \(cm\)/).pressSequentially("170", { delay: 60 });
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved");
  // Usage and hourly limits (TNC-42).
  await expect(page.getByRole("heading", { name: "My usage" })).toBeVisible();
  await shot(page, testInfo, "my-usage-limits");
  await pause();
  // My 3D avatar (TNC-37): body from my locked shape, my own face; viewable in 3D, AR and VR (TNC-40).
  await page.getByRole("button", { name: "Show my 3D avatar" }).click();
  await expect(page.getByTestId("avatar-viewer")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("avatar-viewer").scrollIntoViewIfNeeded();
  await shot(page, testInfo, "my-3d-avatar");
  await pause();
});
