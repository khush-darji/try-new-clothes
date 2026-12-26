import { expect, shot, test } from "./media";

/** TNC-89: unknown URLs get a friendly 404 page with ways back into the app. */
test("unknown URLs show the not-found page with HTTP 404", async ({ page }, testInfo) => {
  const res = await page.goto("/does-not-exist");
  expect(res?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "We couldn't find that page" })).toBeVisible();
  const links = page.getByRole("navigation", { name: "Suggested pages" });
  await expect(links.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
  await expect(links.getByRole("link", { name: "Try on" })).toHaveAttribute("href", "/try-on");
  await shot(page, testInfo, "not-found");
  await links.getByRole("link", { name: "My wardrobe" }).click();
  await expect(page).toHaveURL(/\/wardrobe$/);
});

test("deep unknown URLs get the same page", async ({ page }) => {
  const res = await page.goto("/wardrobe/not/a/real/page");
  expect(res?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "We couldn't find that page" })).toBeVisible();
});
