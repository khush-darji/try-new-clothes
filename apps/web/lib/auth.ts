/**
 * Clerk is enabled when a publishable key is configured. Without keys (local dev, CI e2e, previews
 * without secrets) the app runs in "dev" auth mode against an API that also runs with AUTH_MODE=dev.
 * This is a build-time constant, so components may branch on it safely.
 */
export const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);
