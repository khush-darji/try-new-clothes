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

/** Copies the recorded video into media/ for tests tagged @video (the walkthroughs reviewers watch). */
export const test = base.extend<{ recordVideo: void }>({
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
