import { expect, shot, test } from "./media";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";

test("home page explains the flow", async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "See it on you before you buy it." })).toBeVisible();
  await shot(page, testInfo, "home");
});

test("try-on page shows the form and invariants", async ({ page }, testInfo) => {
  await page.goto("/try-on");
  await expect(page.getByLabel("Product link")).toBeVisible();
  await expect(page.getByText("Your face and body size are always kept as they are.")).toBeVisible();
  await page.getByLabel("Product link").fill("https://shop.example.com/white-tee");
  await page.getByLabel("Pose").selectOption("walking");
  await shot(page, testInfo, "try-on-form");
});

test("saved looks are loaded from Postgres", async ({ page, request }, testInfo) => {
  // Seed through the real API -> Postgres.
  const name = `E2E look ${testInfo.project.name} ${Date.now()}`;
  const g = await request.post(`${API_URL}/garments`, {
    data: { kind: "upload", imageUrl: "https://example.com/white-tee.jpg" },
  });
  expect(g.ok()).toBeTruthy();
  const garment = await g.json();
  const t = await request.post(`${API_URL}/try-on`, {
    data: { personPhotoId: "demo-person", garmentIds: [garment.id], pose: "original" },
  });
  expect(t.ok()).toBeTruthy();
  const look = await request.post(`${API_URL}/looks`, {
    data: { name, garmentIds: [garment.id], tryOnResultIds: [(await t.json()).id] },
  });
  expect(look.ok()).toBeTruthy();

  await page.goto("/looks");
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await shot(page, testInfo, "saved-looks");
});

test("API docs list the endpoints", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "desktop only");
  await page.goto(`${API_URL}/docs`);
  await expect(page.getByText("Try New Clothes API")).toBeVisible();
  await expect(page.locator("#operations-default-save_look_looks_post")).toBeVisible();
  await shot(page, testInfo, "api-docs");
});
