import { test as base, type Page, type TestInfo } from "@playwright/test";
import { mkdirSync, copyFileSync } from "node:fs";
import path from "node:path";

/** Directory the PR media workflow publishes (screenshots + videos). */
export const MEDIA_DIR = path.resolve(__dirname, "../media");

function slug(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
}

/** Save a named full-page screenshot into media/ (prefixed with the project, e.g. desktop/mobile). */
export async function shot(page: Page, testInfo: TestInfo, name: string): Promise<void> {
  mkdirSync(MEDIA_DIR, { recursive: true });
  await page.screenshot({ path: path.join(MEDIA_DIR, `${testInfo.project.name}-${slug(name)}.png`), fullPage: true });
}

const API = process.env.E2E_API_URL ?? "http://localhost:8000";

/**
 * - recordVideo: copies the recorded video into media/ for tests tagged @video.
 * - photoConsent: in dev-auth mode, the (shared) dev user has accepted photo processing before each test,
 *   unless the test is tagged @no-consent (TNC-14). Clerk-mode tests sign in fresh users instead.
 */
export const test = base.extend<{ recordVideo: void; photoConsent: void }>({
  photoConsent: [
    async ({ request }, use, testInfo) => {
      if (process.env.E2E_AUTH !== "clerk" && !testInfo.tags.includes("@no-consent")) {
        await request.post(`${API}/me/photo-consent`);
      }
      await use();
    },
    { auto: true },
  ],
  recordVideo: [
    async ({ page }, use, testInfo) => {
      await use();
      const video = page.video();
      await page.context().close();
      if (video && testInfo.tags.includes("@video") && testInfo.status !== "skipped") {
        mkdirSync(MEDIA_DIR, { recursive: true });
        copyFileSync(await video.path(), path.join(MEDIA_DIR, `${testInfo.project.name}-${slug(testInfo.title)}.webm`));
      }
    },
    { auto: true },
  ],
});

export { expect } from "@playwright/test";
