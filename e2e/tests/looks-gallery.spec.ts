import { API_URL, PRODUCT_URL } from "./env";
import { expect, shot, test } from "./media";

/** TNC-35: looks gallery with filters, detail page, rename, re-render with a new pose, delete. */
test("browse, open, rename, re-render and delete a look", async ({ page, request }, testInfo) => {
  const name = `Gallery look ${testInfo.project.name} ${Date.now()}`;
  const garment = await (await request.post(`${API_URL}/garments`, { data: { kind: "link", productUrl: PRODUCT_URL } })).json();
  const render = await (await request.post(`${API_URL}/try-on`, { data: { personPhotoId: "p", garmentIds: [garment.id] } })).json();
  await request.post(`${API_URL}/looks`, { data: { name, garmentIds: [garment.id], tryOnResultIds: [render.id], occasion: "party" } });

  await page.goto("/looks");
  await page.getByLabel("Occasion").selectOption("party");
  const card = page.getByRole("link", { name });
  await expect(card).toBeVisible();
  await expect(card.getByText(/party/)).toBeVisible();
  await page.getByLabel("Occasion").selectOption("sport");
  await expect(page.getByRole("link", { name })).toHaveCount(0);
  await page.getByLabel("Occasion").selectOption("party");
  // TNC-78: the summary line counts my looks.
  await expect(page.getByTestId("looks-summary")).toContainText(/\d+ looks? · \d+ favourites?/);
  // TNC-79: ...and shows how many are for each occasion.
  await expect(page.getByTestId("looks-summary-occasions")).toContainText(/\d+ party/);
  await shot(page, testInfo, "looks-gallery");

  // TNC-72: search by name (case-insensitive, combines with filters).
  await page.getByLabel("Search looks").fill(name.toUpperCase());
  await expect(page.getByRole("link", { name })).toBeVisible();
  await page.getByLabel("Search looks").fill("no such look");
  await expect(page.getByText("No saved looks match.")).toBeVisible();
  // TNC-81: while a filter is active the gallery says how many looks match out of my total.
  await expect(page.getByTestId("looks-result-count")).toHaveText(/^Showing 0 of \d+ looks?$/);
  // TNC-80: Clear filters resets search, season, occasion and favourites in one click.
  await page.getByLabel("Season").selectOption("winter");
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByLabel("Search looks")).toHaveValue("");
  await expect(page.getByLabel("Season")).toHaveValue("");
  await expect(page.getByLabel("Occasion")).toHaveValue("");
  await expect(page.getByRole("link", { name })).toBeVisible();
  await expect(page.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
  await expect(page.getByTestId("looks-result-count")).toHaveCount(0);
  await page.getByLabel("Occasion").selectOption("party");

  // TNC-73: sort re-queries and keeps the look visible.
  const byName = page.waitForRequest((r) => r.url().includes("/looks") && r.url().includes("sort=name"));
  await page.getByLabel("Sort").selectOption("name");
  await byName;
  await expect(page.getByRole("link", { name })).toBeVisible();
  const oldest = page.waitForRequest((r) => r.url().includes("/looks") && r.url().includes("sort=oldest"));
  await page.getByLabel("Sort").selectOption("oldest");
  await oldest;
  await expect(page.getByRole("link", { name })).toBeVisible();
  await page.getByLabel("Sort").selectOption("newest");

  // Detail: renders and items with a shop link.
  await page.getByRole("link", { name }).click();
  await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
  await expect(page.getByRole("img", { name: "Render, pose original" })).toBeVisible();
  await expect(page.getByRole("link", { name: "View in shop" })).toHaveAttribute("href", PRODUCT_URL);

  // Rename.
  const renamed = `${name} (renamed)`;
  await page.getByLabel("Name").fill(renamed);
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("heading", { name: renamed, level: 1 })).toBeVisible();

  // Re-render with a new pose.
  await expect(page.getByRole("radio", { name: "Keep my pose" })).toBeChecked();
  await expect(page.getByText(/body size and shape always stay/)).toBeVisible();
  await page.getByRole("radio", { name: "Walking" }).check({ force: true });
  await page.getByRole("button", { name: "Re-render with this pose" }).click();
  await expect(page.getByRole("status")).toHaveText("New render added");
  await expect(page.getByRole("img", { name: "Render, pose walking" })).toBeVisible();
  // The earlier render is kept for comparison.
  await expect(page.getByRole("img", { name: "Render, pose original" })).toBeVisible();
  await shot(page, testInfo, "look-detail");

  // TNC-75: star the look, then filter the gallery to favourites.
  await page.getByRole("button", { name: "☆ Favourite" }).click();
  await expect(page.getByRole("button", { name: "★ Favourite" })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/looks");
  await page.getByLabel("Favourites only").check();
  await expect(page.getByRole("link", { name: renamed })).toBeVisible();
  await shot(page, testInfo, "looks-favourites");
  await page.getByLabel("Favourites only").uncheck();
  await page.getByRole("link", { name: renamed }).first().click();

  // TNC-76: private note survives a reload.
  await page.getByLabel("Note", { exact: true }).fill("wear with white sneakers");
  await page.getByRole("button", { name: "Save note" }).click();
  await page.reload();
  await expect(page.getByLabel("Note", { exact: true })).toHaveValue("wear with white sneakers");
  await shot(page, testInfo, "look-note");

  // TNC-77: the gallery search also finds the look by a word in its note.
  await page.goto("/looks");
  await page.getByLabel("Search looks").fill("sneakers");
  await expect(page.getByRole("link", { name: renamed })).toBeVisible();
  await page.getByLabel("Search looks").fill("flip-flops");
  await expect(page.getByText("No saved looks match.")).toBeVisible();
  await page.getByLabel("Search looks").fill("");
  await page.getByRole("link", { name: renamed }).first().click();

  // TNC-74: duplicate opens a private copy; deleting the copy leaves the original.
  await page.getByRole("button", { name: "Duplicate look" }).click();
  await expect(page.getByRole("heading", { name: `${renamed} (copy)`, level: 1 })).toBeVisible();
  await expect(page.getByRole("img", { name: "Render, pose original" })).toBeVisible();
  await shot(page, testInfo, "look-duplicated");
  await page.getByRole("button", { name: "Delete look" }).click();
  await page.getByRole("button", { name: "Yes, delete look" }).click();
  await expect(page).toHaveURL(/\/looks$/);
  await expect(page.getByRole("link", { name: renamed, exact: true })).toBeVisible();

  // Delete the original.
  await page.getByRole("link", { name: renamed, exact: true }).click();
  await page.getByRole("button", { name: "Delete look" }).click();
  await page.getByRole("button", { name: "Yes, delete look" }).click();
  await expect(page).toHaveURL(/\/looks$/);
  await expect(page.getByRole("link", { name: renamed })).toHaveCount(0);
});
