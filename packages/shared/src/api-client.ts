import type {
  BodyProfile,
  BodyProfileInput,
  Garment,
  GarmentSource,
  Me,
  OutfitSuggestions,
  SavedLook,
  SavedLookInput,
  TryOnRequest,
  TryOnResult,
} from "./schemas";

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

/** Tiny typed client shared by web and mobile. */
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
    if (!res.ok) throw new ApiError(res.status, `API ${res.status}: ${await res.text()}`);
    return (await res.json()) as T;
  }

  return {
    health: () => call<{ status: string }>("/health"),
    me: () => call<Me>("/me"),
    getBodyProfile: () => call<BodyProfile>("/me/body-profile"),
    saveBodyProfile: (input: BodyProfileInput) =>
      call<BodyProfile>("/me/body-profile", { method: "PUT", body: JSON.stringify(input) }),
    ingestGarment: (source: GarmentSource) =>
      call<Garment>("/garments", { method: "POST", body: JSON.stringify(source) }),
    tryOn: (req: TryOnRequest) => call<TryOnResult>("/try-on", { method: "POST", body: JSON.stringify(req) }),
    suggest: (garmentId: string) =>
      call<OutfitSuggestions>("/suggestions", { method: "POST", body: JSON.stringify({ garmentId }) }),
    listLooks: () => call<SavedLook[]>("/looks"),
    saveLook: (look: SavedLookInput) =>
      call<SavedLook>("/looks", { method: "POST", body: JSON.stringify(look) }),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
