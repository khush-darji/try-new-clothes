import type { Garment, GarmentSource, OutfitSuggestions, SavedLook, TryOnRequest, TryOnResult } from "./schemas";

/** Tiny typed client shared by web and mobile. */
export function createApiClient(baseUrl: string, fetchImpl: typeof fetch = fetch) {
  async function call<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await fetchImpl(`${baseUrl}${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
    return (await res.json()) as T;
  }

  return {
    health: () => call<{ status: string }>("/health"),
    ingestGarment: (source: GarmentSource) =>
      call<Garment>("/garments", { method: "POST", body: JSON.stringify(source) }),
    tryOn: (req: TryOnRequest) => call<TryOnResult>("/try-on", { method: "POST", body: JSON.stringify(req) }),
    suggest: (garmentId: string) =>
      call<OutfitSuggestions>("/suggestions", { method: "POST", body: JSON.stringify({ garmentId }) }),
    listLooks: () => call<SavedLook[]>("/looks"),
    saveLook: (look: Omit<SavedLook, "id" | "createdAt">) =>
      call<SavedLook>("/looks", { method: "POST", body: JSON.stringify(look) }),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
