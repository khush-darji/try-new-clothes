import { createClerkClient } from "@clerk/backend";
import { clerkSetup } from "@clerk/testing/playwright";
import { test as setup } from "@playwright/test";
import { TEST_USERS } from "./clerk-users";

/**
 * Runs once before the auth tests (E2E_AUTH=clerk):
 * - fetches a Clerk Testing Token so the browser bypasses bot protection
 * - makes sure the test users exist. Emails containing "+clerk_test" never receive mail; their
 *   verification code is always 424242 (Clerk development instances only).
 */
setup("prepare Clerk test users", async () => {
  await clerkSetup();
  const clerk = createClerkClient({ secretKey: process.env.CLERK_SECRET_KEY });
  for (const email of Object.values(TEST_USERS)) {
    const { data } = await clerk.users.getUserList({ emailAddress: [email] });
    if (data.length === 0) {
      await clerk.users.createUser({ emailAddress: [email], skipPasswordRequirement: true });
    }
  }
});
