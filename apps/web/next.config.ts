import type { NextConfig } from "next";

// Only our own API/storage origin may go through /_next/image. Product images from arbitrary
// retailers are fetched by the API's guarded fetch, never by the optimizer (TNC-56).
const apiUrl = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

// Security headers (TNC-59). Next.js and Clerk need inline scripts, so script-src allows
// 'unsafe-inline' until a nonce-based CSP lands; everything else is locked to self, the API
// origin and Clerk. frame-ancestors blocks clickjacking.
const isDev = process.env.NODE_ENV !== "production";
const apiOrigin = apiUrl.origin;
// TNC-42: the browser may send (scrubbed) error reports to Sentry's ingest host, only when a DSN is set.
const sentryDsn = process.env.NEXT_PUBLIC_SENTRY_DSN;
const sentryOrigin = sentryDsn ? ` ${new URL(sentryDsn).origin}` : "";
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""} https://*.clerk.accounts.dev https://*.clerk.com https://challenges.cloudflare.com`,
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' blob: data: ${apiOrigin} https://img.clerk.com`,
  `connect-src 'self' blob: ${apiOrigin}${sentryOrigin} https://*.clerk.accounts.dev https://*.clerk.com${isDev ? " ws:" : ""}`,
  "frame-src https://challenges.cloudflare.com https://*.clerk.accounts.dev",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Permissions-Policy", value: "camera=(self), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  transpilePackages: ["@tnc/shared"],
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  images: {
    remotePatterns: [
      {
        protocol: apiUrl.protocol === "https:" ? "https" : "http",
        hostname: apiUrl.hostname,
        ...(apiUrl.port ? { port: apiUrl.port } : {}),
      },
    ],
  },
};

export default nextConfig;
