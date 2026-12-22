import { API_URL } from "./env";
import { expect, shot, test } from "./media";

/** The avatar needs photo consent and something to fit the body shape from (height is enough). */
async function readyForAvatar(request: import("@playwright/test").APIRequestContext) {
  await request.post(`${API_URL}/me/photo-consent`);
  await request.put(`${API_URL}/me/body-profile`, { data: { heightCm: 175, measurements: { chestCm: null, waistCm: null, hipCm: null } } });
}

/** TNC-37: my 3D avatar on the profile page, fetched with my session and shown in the 3D viewer. */
test("profile shows my 3D avatar", async ({ page, request }, testInfo) => {
  await readyForAvatar(request);
  await page.goto("/profile");
  await page.getByRole("button", { name: "Show my 3D avatar" }).click();
  const viewer = page.getByTestId("avatar-viewer");
  await expect(viewer).toBeVisible({ timeout: 30_000 });
  // Loaded through the API client (with the session token), so the viewer gets a local blob: URL.
  await expect(viewer).toHaveAttribute("src", /^blob:/);
  await expect(viewer).toHaveAttribute("ar-modes", /scene-viewer/);
  await expect(page.getByRole("button", { name: "Rebuild my avatar" })).toBeVisible();
  // No headset in this browser: no VR button.
  await expect(page.getByRole("button", { name: "Enter VR" })).toHaveCount(0);
  await shot(page, testInfo, "profile-avatar");
});

/** TNC-40: on a WebXR headset, "Enter VR" starts an immersive-VR session (not an AR one). */
test("Enter VR asks the headset for an immersive-VR session", async ({ page, request }) => {
  await readyForAvatar(request);
  // A fake headset: reports VR support and records the session mode it is asked for.
  await page.addInitScript(() => {
    const w = window as unknown as { __xrModes: string[] };
    w.__xrModes = [];
    Object.defineProperty(navigator, "xr", {
      configurable: true,
      value: {
        isSessionSupported: async (mode: string) => mode === "immersive-vr",
        requestSession: async (mode: string) => {
          w.__xrModes.push(mode);
          throw new Error("test headset is not connected");
        },
      },
    });
  });
  await page.goto("/profile");
  await page.getByRole("button", { name: "Show my 3D avatar" }).click();
  await expect(page.getByTestId("avatar-viewer")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Enter VR" }).click();
  await expect(page.getByTestId("avatar-viewer-vr-status")).toHaveText("Couldn't start VR: test headset is not connected");
  expect(await page.evaluate(() => (window as unknown as { __xrModes: string[] }).__xrModes)).toEqual(["immersive-vr"]);
});
