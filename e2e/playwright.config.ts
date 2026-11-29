import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tour of the app. Besides asserting behaviour it records the screenshots and
 * video that the PR media workflow posts to the pull request and the Jira ticket.
 *
 * Needs Postgres running and migrated (npm run db:up && npm run db:migrate) and a built web app.
 */
const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
const WEB_URL = process.env.E2E_WEB_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./tests",
  outputDir: "./test-results",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "./report" }]],
  use: {
    baseURL: WEB_URL,
    video: { mode: "on", size: { width: 1280, height: 800 } },
    viewport: { width: 1280, height: 800 },
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: process.env.E2E_NO_SERVERS
    ? undefined
    : [
        {
          command: "uvicorn app.main:app --port 8000",
          cwd: "../apps/api",
          url: `${API_URL}/health`,
          reuseExistingServer: !process.env.CI,
          timeout: 60_000,
        },
        {
          command: "npm run start -w @tnc/web",
          cwd: "..",
          url: WEB_URL,
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
        },
      ],
});
