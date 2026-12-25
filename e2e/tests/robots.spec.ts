import { expect, test } from "./media";

/** TNC-90: keep private pages out of search engines. */
test("robots.txt allows only the public pages", async ({ request }) => {
  const res = await request.get("/robots.txt");
  expect(res.ok()).toBeTruthy();
  const body = await res.text();
  expect(body).toContain("Allow: /privacy");
  for (const path of ["/try-on", "/wardrobe", "/photos", "/looks", "/profile", "/admin", "/s/", "/sign-in", "/sign-up"]) {
    expect(body).toContain(`Disallow: ${path}`);
  }
});

const robotsMeta = 'meta[name="robots"]';

for (const path of ["/wardrobe", "/profile", "/photos", "/looks", "/try-on"]) {
  test(`${path} is noindex`, async ({ page }) => {
    await page.goto(path);
    await expect(page.locator(robotsMeta)).toHaveAttribute("content", /noindex/);
  });
}

for (const path of ["/", "/privacy"]) {
  test(`${path} can be indexed`, async ({ page }) => {
    await page.goto(path);
    await expect(page.locator(robotsMeta)).not.toHaveAttribute("content", /noindex/);
  });
}
