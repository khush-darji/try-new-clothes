import type {
  BodyProfile,
  BodyProfileInput,
  Garment,
  GarmentCategory,
  GarmentSeason,
  GarmentSort,
  LookSort,
  WardrobeSummary,
  LooksSummary,
  GarmentSource,
  GarmentUpdate,
  PersonPhoto,
  UploadResult,
  HairstylePreview,
  HairstylePreviewRequest,
  LookDetail,
  LookUpdate,
  Me,
  Usage,
  UsageReport,
  Occasion,
  Pose,
  OutfitSuggestions,
  SavedLook,
  SavedLookInput,
  SharedLook,
  ExportVersion,
  ShareState,
  SuggestionTryOnRequest,
  SuggestionTryOnResult,
  SuggestMode,
  TryOnRequest,
  TryOnResult,
} from "./schemas";

/** TNC-29: optional product filters for suggestions. */
export type SuggestFilters = { region?: string; currency?: string; budgetMin?: number; budgetMax?: number };

export type ApiClientOptions = {
  /** Returns the current session token (Clerk), or null when signed out / auth is disabled. */
  getToken?: () => Promise<string | null>;
  fetchImpl?: typeof fetch;
};

/** Thrown for non-2xx responses; `status` lets callers handle 401 (send the user to sign in). */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The API's user-facing `detail` message when present, else a generic status line. */
async function errorMessage(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const detail = (JSON.parse(text) as { detail?: unknown }).detail;
    if (typeof detail === "string" && detail) return detail;
  } catch {
    /* not JSON */
  }
  return `API ${res.status}: ${text.slice(0, 200)}`;
}

/** Tiny typed client shared by web and mobile. */
/** "?a=1" or "" — avoids URLSearchParams.size, which Hermes (React Native) does not implement. */
function query(params: URLSearchParams): string {
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function createApiClient(baseUrl: string, options: ApiClientOptions = {}) {
  const fetchImpl = options.fetchImpl ?? fetch;

  async function call<T>(path: string, init?: RequestInit): Promise<T> {
    const token = options.getToken ? await options.getToken() : null;
    const res = await fetchImpl(`${baseUrl}${path}`, {
      ...init,
      headers: {
        "content-type": "application/json",
        ...(token ? { authorization: `Bearer ${token}` } : {}),
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }

  /** Binary responses (GLB), with the same auth as JSON calls: <model-viewer> can't send a token itself. */
  async function blob(path: string): Promise<Blob> {
    const token = options.getToken ? await options.getToken() : null;
    const res = await fetchImpl(`${baseUrl}${path}`, { headers: token ? { authorization: `Bearer ${token}` } : {} });
    if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
    return await res.blob();
  }

  return {
    health: () => call<{ status: string }>("/health"),
    me: () => call<Me>("/me"),
    usage: () => call<Usage>("/me/usage"),
    /** Operator dashboard; 403 unless the user is listed in ADMIN_USER_IDS. */
    adminUsage: (days = 14) => call<UsageReport>(`/admin/usage?days=${days}`),
    givePhotoConsent: () => call<Me>("/me/photo-consent", { method: "POST" }),
    withdrawPhotoConsent: () => call<Me>("/me/photo-consent", { method: "DELETE" }),
    /** Permanently deletes the account and all data. */
    deleteAccount: () => call<void>("/me", { method: "DELETE" }),
    getBodyProfile: () => call<BodyProfile>("/me/body-profile"),
    saveBodyProfile: (input: BodyProfileInput) =>
      call<BodyProfile>("/me/body-profile", { method: "PUT", body: JSON.stringify(input) }),
    fitBodyShape: () => call<BodyProfile>("/me/body-profile/fit", { method: "POST" }),
    /** TNC-37: my rigged A-pose avatar (GLB), built from my locked body shape and my own photo. */
    myAvatarGlb: () => blob("/me/avatar.glb"),
    listGarments: (filters: { category?: GarmentCategory; season?: GarmentSeason; color?: string; q?: string; favourite?: boolean; sort?: GarmentSort } = {}) => {
      const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v).map(([k, v]) => [k, String(v)]));
      return call<Garment[]>(`/garments${query(q)}`);
    },
    /** TNC-71: total pieces, favourites and count per category. */
    wardrobeSummary: () => call<WardrobeSummary>("/garments/summary"),
    updateGarment: (id: string, update: GarmentUpdate) =>
      call<Garment>(`/garments/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(update) }),
    /** TNC-67: remove a garment and its stored images; saved looks that used it stay. */
    deleteGarment: (id: string) => call<void>(`/garments/${encodeURIComponent(id)}`, { method: "DELETE" }),
    /** TNC-15: upload a garment photo (jpeg/png/webp, max 8 MB); then add it with ingestGarment({kind:"upload", uploadId}). */
    uploadImage: (data: Blob, contentType: string) =>
      call<UploadResult>("/uploads", { method: "POST", body: data, headers: { "content-type": contentType } }),
    /** TNC-12: my photos for try-on. The first upload becomes the default. */
    listPhotos: () => call<PersonPhoto[]>("/photos"),
    uploadPhoto: (data: Blob, contentType: string) =>
      call<PersonPhoto>("/photos", { method: "POST", body: data, headers: { "content-type": contentType } }),
    makeDefaultPhoto: (id: string) => call<PersonPhoto>(`/photos/${encodeURIComponent(id)}/default`, { method: "POST" }),
    deletePhoto: (id: string) => call<void>(`/photos/${encodeURIComponent(id)}`, { method: "DELETE" }),
    ingestGarment: (source: GarmentSource) =>
      call<Garment>("/garments", { method: "POST", body: JSON.stringify(source) }),
    hairstylePreview: (req: HairstylePreviewRequest) =>
      call<HairstylePreview>("/hairstyle-preview", { method: "POST", body: JSON.stringify(req) }),
    tryOn: (req: TryOnRequest) => call<TryOnResult>("/try-on", { method: "POST", body: JSON.stringify(req) }),
    suggest: (garmentId: string, mode: SuggestMode = "shop", filters: SuggestFilters = {}) =>
      call<OutfitSuggestions>("/suggestions", { method: "POST", body: JSON.stringify({ garmentId, mode, ...filters }) }),
    /** TNC-31: render a suggested piece together with the current outfit (max 2 existing pieces). */
    trySuggestion: (req: SuggestionTryOnRequest) =>
      call<SuggestionTryOnResult>("/suggestions/try-on", { method: "POST", body: JSON.stringify(req) }),
    listLooks: (filters: { season?: GarmentSeason; occasion?: Occasion; q?: string; favourite?: boolean; sort?: LookSort } = {}) => {
      const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v).map(([k, v]) => [k, String(v)]));
      return call<SavedLook[]>(`/looks${query(q)}`);
    },
    /** TNC-78: total saved looks, favourites and count per season. */
    looksSummary: () => call<LooksSummary>("/looks/summary"),
    getLook: (id: string) => call<LookDetail>(`/looks/${encodeURIComponent(id)}`),
    updateLook: (id: string, update: LookUpdate) =>
      call<LookDetail>(`/looks/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(update) }),
    deleteLook: (id: string) => call<void>(`/looks/${encodeURIComponent(id)}`, { method: "DELETE" }),
    /** TNC-74: copy a look as "<name> (copy)"; the copy is private and has no exports. */
    duplicateLook: (id: string) => call<SavedLook>(`/looks/${encodeURIComponent(id)}/duplicate`, { method: "POST" }),
    rerenderLook: (id: string, pose: Pose) =>
      call<LookDetail>(`/looks/${encodeURIComponent(id)}/render`, { method: "POST", body: JSON.stringify({ pose }) }),
    /** TNC-36: private link. Off by default; revoke any time. */
    getShare: (id: string) => call<ShareState>(`/looks/${encodeURIComponent(id)}/share`),
    enableShare: (id: string) => call<ShareState>(`/looks/${encodeURIComponent(id)}/share`, { method: "POST" }),
    revokeShare: (id: string) => call<ShareState>(`/looks/${encodeURIComponent(id)}/share`, { method: "DELETE" }),
    /** TNC-39: queue a GLB/USDZ export (new version), then poll getExport until ready or failed. */
    startExport: (id: string) => call<ExportVersion>(`/looks/${encodeURIComponent(id)}/export`, { method: "POST" }),
    getExport: (id: string, version: number) =>
      call<ExportVersion>(`/looks/${encodeURIComponent(id)}/export/v${version}`),
    listExports: (id: string) => call<ExportVersion[]>(`/looks/${encodeURIComponent(id)}/export`),
    getSharedLook: (token: string) => call<SharedLook>(`/shared/${encodeURIComponent(token)}`),
    saveLook: (look: SavedLookInput) =>
      call<SavedLook>("/looks", { method: "POST", body: JSON.stringify(look) }),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
