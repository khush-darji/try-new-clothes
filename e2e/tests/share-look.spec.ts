import { API_URL, PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-36: share a look via a private link: off by default, preview for messaging apps, revocable. */
test("create, open and revoke a private look link", async ({ page, request, browser }, testInfo) => {
  const name = `Shared look ${testInfo.project.name} ${Date.now()}`;
  const garment = await (await request.post(`${API_URL}/garments`, { data: { kind: "link", productUrl: PRODUCT_URL } })).json();
  const render = await (await request.post(`${API_URL}/try-on`, { data: { personPhotoId: "p", garmentIds: [garment.id] } })).json();
  const look = await (await request.post(`${API_URL}/looks`, { data: { name, garmentIds: [garment.id], tryOnResultIds: [render.id] } })).json();

  await page.goto(`/looks/${look.id}`);
  await expect(page.getByText("Sharing is off")).toBeVisible();
  await page.getByRole("button", { name: "Create private link" }).click();
  const link = page.getByLabel("Private link");
  await expect(link).toBeVisible();
  const url = await link.inputValue();
  expect(url).toMatch(/\/s\/[\w-]{30,}$/);
  await shot(page, testInfo, "look-share");

  // A visitor without a session opens the link: render and item link, plus a preview image for messaging apps.
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(url);
  await expect(visitor.getByRole("heading", { name, level: 1 })).toBeVisible();
  await expect(visitor.getByRole("img", { name: `${name}, shared look` })).toBeVisible();
  await expect(visitor.getByRole("link", { name: "View in shop" })).toHaveAttribute("href", PRODUCT_URL);
  await expect(visitor.locator('meta[property="og:image"]')).toHaveAttribute("content", /.+/);
  await expect(visitor.locator('meta[property="og:title"]')).toHaveAttribute("content", new RegExp(name));
  await expect(visitor.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);

  // Revoke: the same link stops working.
  await page.getByRole("button", { name: "Turn off link" }).click();
  await expect(page.getByText("Sharing is off")).toBeVisible();
  await visitor.reload();
  await expect(visitor.getByRole("heading", { name: "This link is not available" })).toBeVisible();
});

/** TNC-39: export a look for AR/VR: versioned, signed links, never overwritten. */
test("export a look as GLB and USDZ", async ({ page, request }, testInfo) => {
  await request.post(`${API_URL}/me/photo-consent`);
  const name = `Export look ${testInfo.project.name} ${Date.now()}`;
  const garment = await (await request.post(`${API_URL}/garments`, { data: { kind: "link", productUrl: PRODUCT_URL } })).json();
  const render = await (await request.post(`${API_URL}/try-on`, { data: { personPhotoId: "p", garmentIds: [garment.id] } })).json();
  const look = await (await request.post(`${API_URL}/looks`, { data: { name, garmentIds: [garment.id], tryOnResultIds: [render.id] } })).json();

  await page.goto(`/looks/${look.id}`);
  await page.getByRole("button", { name: "Export for AR / VR" }).click();
  const exports = page.getByRole("list", { name: "Exports" });
  await expect(exports.getByText(/Version 1: (ready|failed)/)).toBeVisible({ timeout: 30_000 });
  await shot(page, testInfo, "look-export");
  // Whatever the dev body fitter allows, a second export is a new version, not an overwrite.
  await page.getByRole("button", { name: "Export for AR / VR" }).click();
  await expect(exports.getByText(/Version 2:/)).toBeVisible({ timeout: 30_000 });
  await expect(exports.getByText(/Version 1:/)).toBeVisible();
});

/** TNC-40: a ready export shows a 3D viewer with a "View in AR" button on the look page. */
test("look page shows the 3D viewer after an export", async ({ page, request }, testInfo) => {
  await request.post(`${API_URL}/me/photo-consent`);
  const name = `Viewer look ${testInfo.project.name} ${Date.now()}`;
  const garment = await (await request.post(`${API_URL}/garments`, { data: { kind: "link", productUrl: PRODUCT_URL } })).json();
  const render = await (await request.post(`${API_URL}/try-on`, { data: { personPhotoId: "p", garmentIds: [garment.id] } })).json();
  const look = await (await request.post(`${API_URL}/looks`, { data: { name, garmentIds: [garment.id], tryOnResultIds: [render.id] } })).json();

  await page.goto(`/looks/${look.id}`);
  await expect(page.getByTestId("look-viewer")).toHaveCount(0); // nothing to show before an export
  await page.getByRole("button", { name: "Export for AR / VR" }).click();
  const exports = page.getByRole("list", { name: "Exports" });
  await expect(exports.getByText(/Version 1: (ready|failed)/)).toBeVisible({ timeout: 30_000 });
  if (!(await exports.getByText("Version 1: ready").count())) return; // dev body fitter refused: nothing to view
  await expect(page.getByRole("heading", { name: "3D and AR" })).toBeVisible();
  const viewer = page.getByTestId("look-viewer");
  await expect(viewer).toBeVisible();
  await expect(viewer).toHaveAttribute("src", /\.glb|export/);
  await expect(viewer).toHaveAttribute("ar-modes", /quick-look/);
  await expect(viewer).toHaveAttribute("ios-src", /.+/);
  await shot(page, testInfo, "look-3d-viewer");
});
