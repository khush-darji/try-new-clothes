import type { MetadataRoute } from "next";

/**
 * TNC-90: only the landing and privacy pages are for search engines. Everything else is personal
 * (photos, wardrobe, looks, profile) or private by link (/s/...), and also sends noindex.
 */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: ["/$", "/privacy"],
      disallow: ["/try-on", "/wardrobe", "/photos", "/looks", "/profile", "/admin", "/s/", "/sign-in", "/sign-up"],
    },
  };
}
