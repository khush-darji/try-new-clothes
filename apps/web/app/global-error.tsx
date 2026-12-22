"use client";

import { useEffect } from "react";
import "./globals.css";

/**
 * TNC-89: an error in the root layout itself. It replaces the whole document, so it renders its own
 * <html> and <body> and doesn't rely on the app's navigation.
 */
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    if (!process.env.NEXT_PUBLIC_SENTRY_DSN) return;
    void import("@sentry/nextjs").then((Sentry) => Sentry.captureException(error));
  }, [error]);

  return (
    <html lang="en">
      <body>
        <main className="container">
          <section className="card" role="alert" style={{ maxWidth: 560, margin: "40px auto" }}>
            <h1 style={{ marginTop: 0 }}>Something went wrong</h1>
            <p className="muted">Try New Clothes couldn&apos;t load. Try again in a moment.</p>
            <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
              <button className="btn" type="button" onClick={() => reset()}>
                Try again
              </button>
              {/* A full page load, since the app shell itself failed. */}
              <button type="button" className="btn" onClick={() => window.location.assign("/")}>
                Go home
              </button>
            </div>
            {error.digest && <p className="muted" style={{ fontSize: 13 }}>Reference: {error.digest}</p>}
          </section>
        </main>
      </body>
    </html>
  );
}
