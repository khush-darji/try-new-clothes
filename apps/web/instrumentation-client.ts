// TNC-42: browser error reporting. Off unless NEXT_PUBLIC_SENTRY_DSN is set, and Sentry is only
// downloaded then. Every event is scrubbed (photos, tokens, signed URLs) before it leaves the page.
import { scrubEvent, scrubValue } from "@tnc/shared";

const dsn = process.env.NEXT_PUBLIC_SENTRY_DSN;
if (dsn) {
  void import("@sentry/nextjs").then((Sentry) =>
    Sentry.init({
      dsn,
      environment: process.env.NEXT_PUBLIC_SENTRY_ENVIRONMENT ?? "development",
      tracesSampleRate: 0,
      beforeSend: (event) => scrubEvent(event),
      beforeBreadcrumb: (crumb) => scrubValue(crumb),
    }),
  );
}
