import { API_URL, PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-14: consent before photo processing, privacy policy, and deleting the account with all data. */
test("first try-on asks for photo-processing consent", { tag: "@no-consent" }, async ({ page, request }, testInfo) => {
  await request.delete(`${API_URL}/me/photo-consent`); // a user who hasn't agreed yet
  await page.goto("/try-on");
  await page.getByLabel("Product link").fill(PRODUCT_URL);
  await page.getByRole("button", { name: "Try it on" }).click();

  const dialog = page.getByRole("dialog", { name: "Before your first try-on" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Google Cloud Vertex AI")).toBeVisible();
  await expect(dialog.getByText("Anthropic Claude")).toBeVisible();
  await shot(page, testInfo, "consent");

  // "Not now" processes nothing.
  await dialog.getByRole("button", { name: "Not now" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toHaveCount(0);

  await page.getByRole("button", { name: "Try it on" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "I agree" }).click();
  await expect(page.getByRole("img", { name: "You wearing the selected garment" })).toBeVisible();
  expect((await (await request.get(`${API_URL}/me`)).json()).photoConsentAt).not.toBeNull();
});

test("privacy policy explains who processes photos", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Privacy" }).click();
  await expect(page.getByRole("heading", { name: "Privacy" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Who processes your photos" })).toBeVisible();
  await expect(page.getByText(/scrubbed from our logs/)).toBeVisible();
  // TNC-42: error reporting is listed, and says what is scrubbed.
  await expect(page.getByRole("listitem").filter({ hasText: "Sentry" })).toContainText("no photos");
});

/** TNC-42: without a DSN the website never contacts Sentry. */
test("no error-report traffic when Sentry is not configured", async ({ page }) => {
  const sentry: string[] = [];
  page.on("request", (r) => {
    if (/sentry\.io|ingest\./.test(r.url())) sentry.push(r.url());
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Privacy" }).click();
  await expect(page.getByRole("heading", { name: "Privacy" })).toBeVisible();
  expect(sentry).toEqual([]);
});

test("delete my account removes all my data", async ({ page, request }, testInfo) => {
  await request.post(`${API_URL}/garments`, { data: { kind: "upload", imageUrl: "https://example.com/tee.jpg" } });
  await request.put(`${API_URL}/me/body-profile`, { data: { heightCm: 175, measurements: { chestCm: null, waistCm: null, hipCm: null } } });

  await page.goto("/profile");
  await page.getByRole("button", { name: "Delete my account" }).click();
  await shot(page, testInfo, "delete-confirm");
  await page.getByRole("button", { name: "Yes, delete everything" }).click();
  await expect(page).toHaveURL(/\/\?deleted=1$/);
  await expect(page.getByRole("status")).toHaveText("Your account and all your data have been deleted.");

  expect(await (await request.get(`${API_URL}/garments`)).json()).toEqual([]);
  expect((await (await request.get(`${API_URL}/me/body-profile`)).json()).heightCm).toBeNull();
  expect((await (await request.get(`${API_URL}/me`)).json()).photoConsentAt).toBeNull();
});
