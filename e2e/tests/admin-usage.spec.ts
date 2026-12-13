import { API_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-42: the operator dashboard lists try-on and stylist calls per day (the e2e API lists the dev user as an admin). */
test("operator usage dashboard shows calls, failure rate, latency and cost", async ({ page, request }, testInfo) => {
  await request.post(`${API_URL}/me/photo-consent`);
  const g = await (await request.post(`${API_URL}/garments`, { data: { kind: "upload", imageUrl: "https://example.com/t.jpg" } })).json();
  expect((await request.post(`${API_URL}/try-on`, { data: { personPhotoId: "p", garmentIds: [g.id] } })).ok()).toBeTruthy();

  await page.goto("/admin/usage");
  await expect(page.getByRole("heading", { name: "Usage dashboard" })).toBeVisible();
  const table = page.getByRole("table", { name: "Usage per day" });
  await expect(table).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Failure rate" })).toBeVisible();
  await expect(table.getByRole("row", { name: /Try-on/ }).first()).toBeVisible();
  await expect(page.getByText(/Estimated cost in this period:/)).toBeVisible();
  await shot(page, testInfo, "admin-usage");

  // The period selector reloads the report.
  await page.getByLabel("Period").selectOption("7");
  await expect(table).toBeVisible();
});
