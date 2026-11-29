/** Clerk is enabled when a publishable key is configured; otherwise the app runs in dev auth mode. */
export const CLERK_PUBLISHABLE_KEY = process.env.EXPO_PUBLIC_CLERK_PUBLISHABLE_KEY ?? "";
export const clerkEnabled = CLERK_PUBLISHABLE_KEY.length > 0;
