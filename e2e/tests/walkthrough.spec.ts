import { expect, test } from "./media";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";

/** A paced walkthrough recorded as video for PR and Jira review. Keep it in sync with new features. */
test("walkthrough", { tag: "@video" }, async ({ page, request }, testInfo) => {
  const pause = () => page.waitForTimeout(1200);
  const name = `Walkthrough look (${testInfo.project.name}, ${new Date().toISOString().slice(11, 19)})`;

  const garment = await (
    await request.post(`${API_URL}/garments`, { data: { kind: "upload", imageUrl: "https://example.com/white-tee.jpg" } })
  ).json();
  await request.post(`${API_URL}/looks`, { data: { name, garmentIds: [garment.id], tryOnResultIds: [] } });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "See it on you before you buy it." })).toBeVisible();
  await pause();

  await page.getByRole("link", { name: "Try on", exact: true }).click();
  await expect(page.getByLabel("Product link")).toBeVisible();
  await page.getByLabel("Product link").pressSequentially("https://shop.example.com/white-tee", { delay: 40 });
  await page.getByLabel("Pose").selectOption("standing-3q");
  await pause();

  await page.getByRole("link", { name: "Saved looks" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await pause();
});
