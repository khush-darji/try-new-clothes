"use client";

import Link from "next/link";
import { useEffect } from "react";

/**
 * TNC-89: a page crashed while rendering. Offer a retry and a way home; never show the error's
 * message or stack (it can contain data). The digest is an opaque reference that matches the server log.
 */
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    if (!process.env.NEXT_PUBLIC_SENTRY_DSN) return;
    void import("@sentry/nextjs").then((Sentry) => Sentry.captureException(error)); // scrubbed in beforeSend (TNC-42)
  }, [error]);

  return (
    <section className="card" role="alert" style={{ maxWidth: 560, margin: "0 auto" }}>
      <h1 style={{ marginTop: 0 }}>Something went wrong</h1>
      <p className="muted">This page hit a problem. Your photos and looks are safe. Try again, or go back home.</p>
      <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
        <button className="btn" type="button" onClick={() => reset()}>
          Try again
        </button>
        <Link href="/">Go home</Link>
      </div>
      {error.digest && <p className="muted" style={{ fontSize: 13 }}>Reference: {error.digest}</p>}
    </section>
  );
}
