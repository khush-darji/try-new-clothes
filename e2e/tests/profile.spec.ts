import { expect, shot, test } from "./media";

/** TNC-13: optional body profile, validated, persisted, and explained without commenting on size. */
test("save, update and clear my body profile", async ({ page }, testInfo) => {
  await page.goto("/");
  await page.getByRole("link", { name: "My profile" }).click();
  await expect(page.getByRole("heading", { name: "My body profile" })).toBeVisible();
  await expect(page.getByText("We never change your body size or comment on it.")).toBeVisible();

  await page.getByLabel(/Height \(cm\)/).fill("172.5");
  await page.getByLabel(/Chest \(cm\)/).fill("96");
  await page.getByLabel(/Waist \(cm\)/).fill("80");
  await page.getByLabel(/Hip \(cm\)/).fill("");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved");
  await shot(page, testInfo, "profile-saved");

  // Persisted: survives a reload.
  await page.reload();
  await expect(page.getByLabel(/Height \(cm\)/)).toHaveValue("172.5");
  await expect(page.getByLabel(/Chest \(cm\)/)).toHaveValue("96");
  await expect(page.getByLabel(/Hip \(cm\)/)).toHaveValue("");

  // Clearing a value removes it.
  await page.getByLabel(/Chest \(cm\)/).fill("");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved");
  await page.reload();
  await expect(page.getByLabel(/Chest \(cm\)/)).toHaveValue("");
});

test("out-of-range values are rejected with a clear message", async ({ page }) => {
  await page.goto("/profile");
  await page.getByLabel(/Height \(cm\)/).fill("172.5");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved");

  await page.getByLabel(/Height \(cm\)/).fill("20");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Please check the values" })).toContainText("height 50–272 cm");
  await page.reload();
  await expect(page.getByLabel(/Height \(cm\)/)).toHaveValue("172.5"); // previous value kept
});
