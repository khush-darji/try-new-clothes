import { z } from "zod";

/** Where a garment came from: an uploaded photo or a product page link. */
export const GarmentSource = z.discriminatedUnion("kind", [
  // Exactly one of imageUrl / uploadId (from POST /uploads); the API enforces it.
  z.object({ kind: z.literal("upload"), imageUrl: z.string().url().nullable().optional(), uploadId: z.string().nullable().optional() }),
  z.object({ kind: z.literal("link"), productUrl: z.string().url() }),
]);

/** One of the user's own photos used for try-on (TNC-12). */
export const PersonPhoto = z.object({ id: z.string(), imageUrl: z.string(), isDefault: z.boolean(), createdAt: z.string() });
export type PersonPhoto = z.infer<typeof PersonPhoto>;

/** A garment photo stored by POST /uploads. */
export const UploadResult = z.object({ id: z.string(), imageUrl: z.string() });
export type UploadResult = z.infer<typeof UploadResult>;

export const GarmentCategory = z.enum([
  "top",
  "bottom",
  "dress",
  "outerwear",
  "shoes",
  "accessory",
]);

export const Season = z.enum(["summer", "winter", "spring", "autumn", "all"]);
/** Seasons a garment is detected/corrected into (TNC-18). */
export const GarmentSeason = z.enum(["summer", "winter", "all"]);
/** TNC-70: wardrobe list order (query parameter of GET /garments). */
/** TNC-73: saved-looks list order (query parameter of GET /looks). */
/** TNC-78: saved-looks totals (GET /looks/summary). */
export const LooksSummary = z.object({
  total: z.number().int(),
  favourites: z.number().int(),
  bySeason: z.record(z.string(), z.number().int()),
  byOccasion: z.record(z.string(), z.number().int()).optional(),
});
export type LooksSummary = z.infer<typeof LooksSummary>;

export const LookSort = z.enum(["newest", "oldest", "name"]);
export const GarmentSort = z.enum(["newest", "oldest", "name", "brand"]);

export const Garment = z.object({
  id: z.string(),
  category: GarmentCategory,
  season: GarmentSeason,
  title: z.string().nullable(),
  imageUrl: z.string().url(),
  /** TNC-17: the photo as uploaded, when imageUrl is a background-free cut-out. */
  originalImageUrl: z.string().url().nullable().default(null),
  productUrl: z.string().url().nullable(),
  brand: z.string().nullable(),
  price: z.object({ amount: z.number(), currency: z.string() }).nullable(),
  colors: z.array(z.string()).default([]),
  /** TNC-68: starred by the user. */
  favourite: z.boolean().default(false),
});

/** TNC-71: wardrobe totals (GET /garments/summary). */
export const WardrobeSummary = z.object({
  total: z.number().int(),
  favourites: z.number().int(),
  byCategory: z.record(z.string(), z.number().int()),
});
export type WardrobeSummary = z.infer<typeof WardrobeSummary>;

/**
 * Body profile captured once per user. Measurements and shape are LOCKED:
 * the try-on pipeline must never alter them (pose may change, size may not).
 */
export const BodyMeasurements = z.object({
  chestCm: z.number().min(30).max(300).nullable(),
  waistCm: z.number().min(30).max(300).nullable(),
  hipCm: z.number().min(30).max(300).nullable(),
});

/** Body for PUT /me/body-profile. Every value is optional (null = not provided). */
export const BodyProfileInput = z.object({
  heightCm: z.number().min(50).max(272).nullable(),
  measurements: BodyMeasurements,
});

/** Fitted SMPL-X shape (TNC-24). Read-only: every pipeline step reads it, none writes it. */
export const BodyShape = z.object({
  betas: z.array(z.number()),
  method: z.string(),
  fittedAt: z.string(),
  /** Photo or measurements changed since the fit; call fitBodyShape to refit. */
  stale: z.boolean(),
});

export const BodyProfile = BodyProfileInput.extend({
  /** Fitted parametric body model (SMPL-X) computed from photos; system-owned, never user-editable. */
  shapeModelUrl: z.string().url().nullable(),
  shape: BodyShape.nullable(),
  updatedAt: z.string().nullable(),
});

export const Pose = z.enum(["original", "standing-front", "standing-3q", "walking", "sitting", "custom"]);

export const TryOnRequest = z.object({
  personPhotoId: z.string(),
  garmentIds: z.array(z.string()).min(1),
  pose: Pose.default("original"),
  /** Identity is always preserved; only a light makeup touch is allowed. */
  makeup: z.enum(["none", "light"]).default("none"),
});

/** TNC-32: preview a hairstyle on my photo. Only the hair changes; the face composite and identity check apply. */
export const HairstylePreviewRequest = z.object({
  personPhotoId: z.string(),
  hairstyle: z.string().min(1).max(80),
});
export type HairstylePreviewRequest = z.infer<typeof HairstylePreviewRequest>;

export const HairstylePreview = z.object({
  hairstyle: z.string(),
  imageUrl: z.string(),
  originalImageUrl: z.string(),
  identityScore: z.number().min(0).max(1),
});
export type HairstylePreview = z.infer<typeof HairstylePreview>;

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

/** TNC-29: a real product found for a suggestion. */
export const Product = z.object({
  title: z.string(),
  imageUrl: z.string().nullable().default(null),
  price: z.number().nullable().default(null),
  currency: z.string(),
  url: z.string().url(),
  retailer: z.string().nullable().default(null),
});

export const SuggestionItem = z.object({
  kind: SuggestionKind,
  title: z.string(),
  reason: z.string(),
  season: Season,
  colors: z.array(z.string()),
  /** Shopping links (search or product); hairstyles link to reference photos. */
  links: z.array(z.object({ label: z.string(), url: z.string().url() })),
  /** TNC-29: 0-3 real products; the search link in `links` stays as the fallback when empty. */
  products: z.array(Product).default([]),
  /** Reference image for hairstyle cards (TNC-30). */
  referenceImageUrl: z.string().nullable().default(null),
  /** TNC-33: set when the piece is already in the user's wardrobe ("You own this"). */
  ownedGarmentId: z.string().nullable().default(null),
});

export const OutfitSuggestions = z.object({
  anchorGarmentId: z.string(),
  items: z.array(SuggestionItem),
});

export const Occasion = z.enum(["casual", "work", "party", "sport", "formal", "travel"]);

/** Latest AR/VR export of a saved look. */
export const LookExport = z.object({
  glbUrl: z.string().url().nullable(),
  usdzUrl: z.string().url().nullable(),
  status: z.enum(["pending", "ready", "failed"]),
});

/** A saved look — everything needed to re-render later, including AR/VR export assets. */
export const SavedLook = z.object({
  id: z.string(),
  name: z.string(),
  garmentIds: z.array(z.string()),
  tryOnResultIds: z.array(z.string()),
  suggestions: z.array(SuggestionItem),
  /** glTF/GLB asset for AR (Quick Look / Scene Viewer) and VR (WebXR). Filled by the export job. */
  export: LookExport.nullable(),
  occasion: Occasion.nullable(),
  createdAt: z.string(),
  /** Latest render (gallery thumbnail) and the season the outfit suits, derived by the API. */
  thumbnailUrl: z.string().nullable(),
  season: GarmentSeason,
  /** TNC-75: starred by the user. */
  favourite: z.boolean().default(false),
  /** TNC-76: private note, never shown on the shared link. */
  note: z.string().nullable().default(null),
});

/** Body for POST /looks (suggestions and export are optional when saving). */
export const SavedLookInput = SavedLook.omit({ id: true, createdAt: true, thumbnailUrl: true, season: true, favourite: true, note: true }).extend({
  occasion: Occasion.nullable().optional(),
  suggestions: z.array(SuggestionItem).default([]),
  export: LookExport.partial({ glbUrl: true, usdzUrl: true }).nullable().optional(),
});

/** Body for PATCH /garments/{id}: correct detected values; only provided fields change. */
export const GarmentUpdate = z.object({
  favourite: z.boolean().nullable().optional(),
  brand: z.string().min(1).max(120).nullable().optional(),
  title: z.string().min(1).max(200).nullable().optional(),
  category: GarmentCategory.nullable().optional(),
  season: GarmentSeason.nullable().optional(),
  colors: z.array(z.string()).max(3).nullable().optional(),
});

/** PATCH /looks/{id}: rename or set the occasion. */
export const LookUpdate = z.object({
  name: z.string().min(1).max(200).nullable().optional(),
  occasion: Occasion.nullable().optional(),
  favourite: z.boolean().nullable().optional(),
  note: z.string().max(500).nullable().optional(),
});

/** POST /looks/{id}/render: render the look again with a new pose. */
export const RenderRequest = z.object({ pose: Pose.default("original") });

/** GET /looks/{id}: the look, its items (with shop links) and every render (newest first). */
export const LookDetail = z.object({
  look: SavedLook,
  garments: z.array(Garment),
  tryOns: z.array(TryOnResult),
});

/** TNC-39: one AR/VR export version of a look. Links are short-lived signed URLs, set once `status` is ready. */
export const ExportVersion = z.object({
  version: z.number().int(),
  status: z.enum(["pending", "ready", "failed"]),
  glbUrl: z.string().nullable(),
  usdzUrl: z.string().nullable(),
  expiresAt: z.number().int().nullable(),
  error: z.string().nullable(),
});

/** TNC-36: a look's private link. Off by default; `path` is appended to the web origin. */
export const ShareState = z.object({
  enabled: z.boolean(),
  token: z.string().nullable(),
  path: z.string().nullable(),
});

/** GET /shared/{token} (public): only the render and item links of a look. */
export const SharedLook = z.object({
  name: z.string(),
  occasion: Occasion.nullable(),
  season: z.enum(["summer", "winter", "all"]),
  imageUrl: z.string().nullable(),
  items: z.array(
    z.object({
      title: z.string().nullable(),
      category: GarmentCategory,
      brand: z.string().nullable(),
      price: z.object({ amount: z.number(), currency: z.string() }).nullable(),
      productUrl: z.string().nullable(),
    }),
  ),
});

/** Body for POST /suggestions. */
export const SuggestMode = z.enum(["shop", "mixed", "wardrobe"]);
export const SuggestRequest = z.object({
  garmentId: z.string(),
  mode: SuggestMode.default("shop"),
  /** TNC-29: product filters (ISO country, ISO 4217 currency, budget in that currency). */
  region: z.string().length(2).nullable().default(null),
  currency: z.string().length(3).nullable().default(null),
  budgetMin: z.number().min(0).nullable().default(null),
  budgetMax: z.number().min(0).nullable().default(null),
});

/** Body for POST /suggestions/try-on (TNC-31): the current outfit plus one suggested piece. */
export const SuggestionTryOnRequest = z.object({
  garmentIds: z.array(z.string()).min(1).max(2),
  suggestion: SuggestionItem,
  pose: Pose.default("original"),
  makeup: z.enum(["none", "light"]).default("none"),
});

/** Response of POST /suggestions/try-on: the new wardrobe garment and the combined render. */
export const SuggestionTryOnResult = z.object({
  garment: Garment,
  result: TryOnResult,
});

/** GET /me: the acting user. */
export const Me = z.object({
  id: z.string(),
  email: z.string().nullable(),
  authMode: z.enum(["dev", "clerk"]),
  /** When the user accepted photo processing (null = not yet / withdrawn). Try-on requires it. */
  photoConsentAt: z.string().nullable(),
});

/** GET /me/usage: my try-on and stylist calls, latency, estimated cost and hourly limits (TNC-42). */
export const UsageKind = z.object({
  usedLastHour: z.number().int(),
  limitPerHour: z.number().int(),
  callsToday: z.number().int(),
  failuresToday: z.number().int(),
  avgLatencyMs: z.number().int(),
  costTodayUsd: z.number(),
});
export const Usage = z.object({ tryOn: UsageKind, suggestions: UsageKind });

/** GET /admin/usage: operator dashboard rows, one per day and kind (TNC-42). */
export const UsageDay = z.object({
  date: z.string(),
  kind: z.enum(["try_on", "suggestions"]),
  calls: z.number().int(),
  failures: z.number().int(),
  failureRate: z.number(),
  avgLatencyMs: z.number().int(),
  costUsd: z.number(),
});
export const UsageReport = z.object({ days: z.array(UsageDay) });

export type GarmentSource = z.infer<typeof GarmentSource>;
export type GarmentCategory = z.infer<typeof GarmentCategory>;
export type Season = z.infer<typeof Season>;
export type Garment = z.infer<typeof Garment>;
export type UsageKind = z.infer<typeof UsageKind>;
export type Usage = z.infer<typeof Usage>;
export type UsageDay = z.infer<typeof UsageDay>;
export type UsageReport = z.infer<typeof UsageReport>;
export type GarmentSeason = z.infer<typeof GarmentSeason>;
export type LookSort = z.infer<typeof LookSort>;
export type GarmentSort = z.infer<typeof GarmentSort>;
export type GarmentUpdate = z.infer<typeof GarmentUpdate>;
export type BodyShape = z.infer<typeof BodyShape>;
export type BodyProfile = z.infer<typeof BodyProfile>;
export type BodyProfileInput = z.infer<typeof BodyProfileInput>;
export type Pose = z.infer<typeof Pose>;
export type TryOnRequest = z.infer<typeof TryOnRequest>;
export type TryOnResult = z.infer<typeof TryOnResult>;
export type SuggestionItem = z.infer<typeof SuggestionItem>;
export type OutfitSuggestions = z.infer<typeof OutfitSuggestions>;
export type LookExport = z.infer<typeof LookExport>;
export type SavedLook = z.infer<typeof SavedLook>;
export type Occasion = z.infer<typeof Occasion>;
export type LookUpdate = z.infer<typeof LookUpdate>;
export type LookDetail = z.infer<typeof LookDetail>;
export type ExportVersion = z.infer<typeof ExportVersion>;
export type ShareState = z.infer<typeof ShareState>;
export type SharedLook = z.infer<typeof SharedLook>;
export type SavedLookInput = z.input<typeof SavedLookInput>;
export type SuggestRequest = z.infer<typeof SuggestRequest>;
export type SuggestMode = z.infer<typeof SuggestMode>;
export type SuggestionTryOnRequest = z.input<typeof SuggestionTryOnRequest>;
export type SuggestionTryOnResult = z.infer<typeof SuggestionTryOnResult>;
export type Me = z.infer<typeof Me>;
