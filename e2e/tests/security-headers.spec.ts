import { expect, test } from "./media";

// TNC-59: the web app sends a CSP and the other baseline security headers.
test("home page sends security headers", async ({ page }) => {
  const response = await page.goto("/");
  const headers = response!.headers();
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["content-security-policy"]).toContain("default-src 'self'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(headers["strict-transport-security"]).toContain("max-age=");
  expect(headers["permissions-policy"]).toContain("camera=(self)");
  // The page still renders and hydrates under the enforced CSP.
  await expect(page.getByRole("heading", { name: "See it on you before you buy it." })).toBeVisible();
});
