/**
 * Only render user-image URLs we can vouch for: `blob:` object URLs created in this tab and
 * http(s) URLs on the API origin (which serves photos and renders). Anything else (`javascript:`,
 * `data:`, other origins, unparseable text) returns null, so it never reaches an <img src>.
 */
export function safeImageUrl(value: string | null | undefined, apiOrigin: string): string | null {
  if (!value) return null;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (url.protocol === "blob:") return value;
  let api: URL;
  try {
    api = new URL(apiOrigin);
  } catch {
    return null;
  }
  if ((url.protocol === "https:" || url.protocol === "http:") && url.origin === api.origin && url.protocol === api.protocol) {
    return value;
  }
  return null;
}
