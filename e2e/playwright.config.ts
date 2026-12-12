import { defineConfig, devices, type Project } from "@playwright/test";

/**
 * End-to-end tests for the full stack (Postgres + API + web). Besides asserting behaviour they
 * record the screenshots and video posted to PRs and Jira (see tests/media.ts).
 *
 * Modes:
 * - default (dev auth): no sign-in, API AUTH_MODE=dev. Needs: npm run db:up && npm run db:migrate,
 *   npm run build -w @tnc/web.
 * - E2E_AUTH=clerk: real Clerk sign-in tests. Needs Clerk *development* keys
 *   (NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY, CLERK_SECRET_KEY), the web app built with them, and the API
 *   started with AUTH_MODE=clerk + CLERK_ISSUER.
 */
const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
const WEB_URL = process.env.E2E_WEB_URL ?? "http://localhost:3000";
const clerkMode = process.env.E2E_AUTH === "clerk";
/** Local "shop" serving fixture product pages (e2e/fixtures/shop) for product-link ingestion. */
const SHOP_URL = "http://localhost:8099";

const devProjects: Project[] = [
  { name: "desktop", testIgnore: /auth\.spec|clerk\.setup/, use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
  { name: "mobile", testIgnore: /auth\.spec|clerk\.setup/, use: { ...devices["Pixel 7"] } },
];

const clerkProjects: Project[] = [
  { name: "clerk-setup", testMatch: /clerk\.setup\.ts/ },
  {
    name: "auth",
    testMatch: /auth\.spec\.ts/,
    dependencies: ["clerk-setup"],
    use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
  },
];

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
  projects: clerkMode ? clerkProjects : devProjects,
  webServer: process.env.E2E_NO_SERVERS
    ? undefined
    : [
        {
          command: "uvicorn app.main:app --port 8000",
          cwd: "../apps/api",
          url: `${API_URL}/health`,
          reuseExistingServer: !process.env.CI,
          timeout: 60_000,
          env: { AUTH_MODE: clerkMode ? "clerk" : "dev", INGEST_ALLOW_PRIVATE_HOSTS: "true", TRY_ON_PER_HOUR: "100000", SUGGESTIONS_PER_HOUR: "100000", ADMIN_USER_IDS: '["00000000-0000-4000-8000-000000000001"]' },
        },
        {
          command: "python3 -m http.server 8099 --bind 127.0.0.1 --directory fixtures/shop",
          url: `${SHOP_URL}/white-tee.html`,
          reuseExistingServer: !process.env.CI,
          timeout: 30_000,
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
