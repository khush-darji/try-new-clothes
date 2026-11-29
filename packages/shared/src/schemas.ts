import { z } from "zod";

/** Where a garment came from: an uploaded photo or a product page link. */
export const GarmentSource = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("upload"), imageUrl: z.string().url() }),
  z.object({ kind: z.literal("link"), productUrl: z.string().url() }),
]);

export const GarmentCategory = z.enum([
  "top",
  "bottom",
  "dress",
  "outerwear",
  "shoes",
  "accessory",
]);

export const Season = z.enum(["summer", "winter", "spring", "autumn", "all"]);

export const Garment = z.object({
  id: z.string(),
  category: GarmentCategory,
  title: z.string().optional(),
  imageUrl: z.string().url(),
  productUrl: z.string().url().optional(),
  brand: z.string().optional(),
  price: z.object({ amount: z.number(), currency: z.string() }).optional(),
  colors: z.array(z.string()).default([]),
});

/**
 * Body profile captured once per user. Measurements and shape are LOCKED:
 * the try-on pipeline must never alter them (pose may change, size may not).
 */
export const BodyProfile = z.object({
  heightCm: z.number().positive().optional(),
  measurements: z
    .object({
      chestCm: z.number().positive(),
      waistCm: z.number().positive(),
      hipCm: z.number().positive(),
    })
    .partial()
    .optional(),
  /** Reference to a fitted parametric body model (e.g. SMPL-X betas) used for AR/VR export. */
  shapeModelUrl: z.string().url().optional(),
});

export const Pose = z.enum(["original", "standing-front", "standing-3q", "walking", "sitting", "custom"]);

export const TryOnRequest = z.object({
  personPhotoId: z.string(),
  garmentIds: z.array(z.string()).min(1),
  pose: Pose.default("original"),
  /** Identity is always preserved; only a light makeup touch is allowed. */
  makeup: z.enum(["none", "light"]).default("none"),
});

export const TryOnResult = z.object({
  id: z.string(),
  imageUrl: z.string().url(),
  request: TryOnRequest,
  /** Face-identity similarity vs. source photo (0..1). Results below threshold are rejected. */
  identityScore: z.number().min(0).max(1),
  createdAt: z.string(),
});

export const SuggestionKind = z.enum([
  "bottom",
  "top",
  "outerwear",
  "shoes",
  "accessory",
  "hairstyle",
  "full-outfit",
]);

export const SuggestionItem = z.object({
  kind: SuggestionKind,
  title: z.string(),
  reason: z.string(),
  season: Season,
  colors: z.array(z.string()),
  /** Shopping links (search or product). Empty for hairstyles. */
  links: z.array(z.object({ label: z.string(), url: z.string().url() })),
});

export const OutfitSuggestions = z.object({
  anchorGarmentId: z.string(),
  items: z.array(SuggestionItem),
});

/** A saved look — everything needed to re-render later, including AR/VR export assets. */
export const SavedLook = z.object({
  id: z.string(),
  name: z.string(),
  garmentIds: z.array(z.string()),
  tryOnResultIds: z.array(z.string()),
  suggestions: z.array(SuggestionItem),
  /** glTF/GLB asset for AR (Quick Look / Scene Viewer) and VR (WebXR). Filled by the export job. */
  export: z
    .object({
      glbUrl: z.string().url().optional(),
      usdzUrl: z.string().url().optional(),
      status: z.enum(["pending", "ready", "failed"]),
    })
    .optional(),
  createdAt: z.string(),
});

export type GarmentSource = z.infer<typeof GarmentSource>;
export type GarmentCategory = z.infer<typeof GarmentCategory>;
export type Season = z.infer<typeof Season>;
export type Garment = z.infer<typeof Garment>;
export type BodyProfile = z.infer<typeof BodyProfile>;
export type Pose = z.infer<typeof Pose>;
export type TryOnRequest = z.infer<typeof TryOnRequest>;
export type TryOnResult = z.infer<typeof TryOnResult>;
export type SuggestionItem = z.infer<typeof SuggestionItem>;
export type OutfitSuggestions = z.infer<typeof OutfitSuggestions>;
export type SavedLook = z.infer<typeof SavedLook>;
