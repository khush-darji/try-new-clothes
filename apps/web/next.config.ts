import type { NextConfig } from "next";

// Only our own API/storage origin may go through /_next/image. Product images from arbitrary
// retailers are fetched by the API's guarded fetch, never by the optimizer (TNC-56).
const apiUrl = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

const nextConfig: NextConfig = {
  transpilePackages: ["@tnc/shared"],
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
