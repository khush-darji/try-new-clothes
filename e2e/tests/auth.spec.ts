import { setupClerkTestingToken } from "@clerk/testing/playwright";
import { createPageObjects } from "@clerk/testing/playwright/unstable";
import type { Page } from "@playwright/test";
import { TEST_USERS } from "./clerk-users";
import { expect, shot, test } from "./media";

/**
 * Real sign-in against Clerk (runs only with E2E_AUTH=clerk and Clerk dev keys).
 * Covers TNC-11: protected pages, email-code sign-in, API calls with the session token,
 * per-user data isolation, and sign-out.
 */
const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";

async function signInWithEmailCode(page: Page, email: string) {
  await setupClerkTestingToken({ page });
  const po = createPageObjects({ page, useTestingToken: true });
  await page.goto("/sign-in");
  await po.signIn.waitForMounted();
  await po.signIn.setIdentifier(email);
  await po.signIn.continue();
  await po.signIn.enterTestOtpCode();
  await expect(page.getByRole("button", { name: "Sign in" })).toHaveCount(0); // nav switched to the avatar
  return po;
}

/** Calls the API as the signed-in browser user, using Clerk's session token. */
async function apiAs(page: Page, path: string, body?: unknown) {
  const token = await page.evaluate(() => (window as any).Clerk.session.getToken());
  const res = await page.request.fetch(`${API_URL}${path}`, {
    method: body ? "POST" : "GET",
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    data: body,
  });
  expect(res.ok(), `${path} -> ${res.status()}`).toBeTruthy();
  return res.json();
}

test("signed-out visitors are sent to sign-in and the API refuses them", async ({ page, request }, testInfo) => {
  await page.goto("/looks");
  await expect(page).toHaveURL(/\/sign-in/);
  await shot(page, testInfo, "signed-out-redirect");
  expect((await request.get(`${API_URL}/looks`)).status()).toBe(401);
});

test("sign in with an email code, see my looks, sign out", { tag: "@video" }, async ({ page }, testInfo) => {
  const po = await signInWithEmailCode(page, TEST_USERS.alice);
  await shot(page, testInfo, "signed-in-home");

  const me = await apiAs(page, "/me");
  expect(me.authMode).toBe("clerk");
  expect(me.email).toBe(TEST_USERS.alice);

  const name = `Alice's look ${Date.now()}`;
  const garment = await apiAs(page, "/garments", { kind: "upload", imageUrl: "https://example.com/tee.jpg" });
  await apiAs(page, "/looks", { name, garmentIds: [garment.id], tryOnResultIds: [] });

  await page.getByRole("link", { name: "Saved looks" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await shot(page, testInfo, "signed-in-looks");

  await po.userButton.waitForMounted();
  await po.userButton.toggleTrigger();
  await po.userButton.triggerSignOut();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.goto("/looks");
  await expect(page).toHaveURL(/\/sign-in/);
});

test("users only see their own looks", async ({ browser }) => {
  const alice = await browser.newPage();
  await signInWithEmailCode(alice, TEST_USERS.alice);
  const name = `Private look ${Date.now()}`;
  const g = await apiAs(alice, "/garments", { kind: "upload", imageUrl: "https://example.com/a.jpg" });
  await apiAs(alice, "/looks", { name, garmentIds: [g.id], tryOnResultIds: [] });

  const bob = await browser.newPage();
  await signInWithEmailCode(bob, TEST_USERS.bob);
  await bob.goto("/looks");
  await expect(bob.getByRole("heading", { name: "Saved looks" })).toBeVisible();
  await expect(bob.getByRole("heading", { name })).toHaveCount(0);
  const bobsLooks: Array<{ name: string }> = await apiAs(bob, "/looks");
  expect(bobsLooks.map((l) => l.name)).not.toContain(name);

  await alice.close();
  await bob.close();
});
