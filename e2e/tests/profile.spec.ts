import { API_URL } from "./env";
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

/** TNC-42: per-user hourly limits are visible, count real calls, and block with a clear message. */
test("my usage shows hourly limits and a try-on counts against them", async ({ page, request }, testInfo) => {
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "My usage" })).toBeVisible();
  const tryOns = page.getByText(/Try-ons this hour: \d+ of \d+/);
  await expect(tryOns).toBeVisible();
  await expect(page.getByText(/Style suggestions this hour: \d+ of \d+/)).toBeVisible();
  const before = Number((await tryOns.innerText()).match(/: (\d+) of/)![1]);

  const api = API_URL;
  await request.post(`${api}/me/photo-consent`);
  const g = await (await request.post(`${api}/garments`, { data: { kind: "upload", imageUrl: "https://example.com/t.jpg" } })).json();
  expect((await request.post(`${api}/try-on`, { data: { personPhotoId: "p", garmentIds: [g.id] } })).ok()).toBeTruthy();

  await page.reload();
  await expect(page.getByText(`Try-ons this hour: ${before + 1} of 100000`)).toBeVisible();
  await shot(page, testInfo, "my-usage");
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

/** TNC-24: my body shape is fitted once, cached, and flagged out of date when my measurements change. */
test("fit my body shape and see it go stale when measurements change", async ({ page, request }, testInfo) => {
  await request.post(`${API_URL}/me/photo-consent`);
  await page.goto("/profile");
  await page.getByLabel(/Height \(cm\)/).fill("180");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status").first()).toHaveText("Profile saved");

  await expect(page.getByTestId("shape-state")).toHaveText("Not fitted yet");
  await page.getByRole("button", { name: "Fit my body shape" }).click();
  await expect(page.getByText("Body shape fitted")).toBeVisible();
  await expect(page.getByTestId("shape-state")).toHaveText("Up to date");
  await shot(page, testInfo, "profile-shape-fitted");

  await page.getByLabel(/Height \(cm\)/).fill("185");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByTestId("shape-state")).toContainText("Out of date");
  await page.getByRole("button", { name: "Fit my body shape" }).click();
  await expect(page.getByTestId("shape-state")).toHaveText("Up to date");
});
