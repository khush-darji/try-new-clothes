import * as Sentry from "@sentry/react-native";
import { scrubEvent, scrubValue } from "@tnc/shared";

/**
 * TNC-42: crash and error reporting for the app. Off unless EXPO_PUBLIC_SENTRY_DSN is set at build
 * time. Every event is scrubbed (photos, tokens, signed URLs) before it leaves the device, and no
 * user details are attached.
 */
export function initSentry(): boolean {
  const dsn = process.env.EXPO_PUBLIC_SENTRY_DSN;
  if (!dsn) return false;
  Sentry.init({
    dsn,
    environment: process.env.EXPO_PUBLIC_SENTRY_ENVIRONMENT ?? "development",
    tracesSampleRate: 0,
    beforeSend: (event) => scrubEvent(event),
    beforeBreadcrumb: (crumb) => scrubValue(crumb),
  });
  return true;
}
