import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  transpilePackages: ["@tnc/shared"],
  images: { remotePatterns: [{ protocol: "https", hostname: "**" }] },
};

export default nextConfig;
