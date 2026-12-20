/**
 * TNC-42: scrub error-report events before they leave the web or mobile app, matching the API's
 * `app/log_scrub.py` + `app/observability.py`. Photos, tokens and signed URLs must never reach Sentry.
 */

export const REDACTED = "[redacted]";

const PATTERNS: Array<[RegExp, string]> = [
  [/data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+/g, `data:${REDACTED}`],
  [/("bytesBase64Encoded"\s*:\s*")[^"]*(")/g, `$1${REDACTED}$2`],
  [/(bearer\s+)[A-Za-z0-9._~+/=-]+/gi, `$1${REDACTED}`],
  // Signed URL credentials (our ?exp=&sig=, GCS, S3, Azure SAS, generic tokens).
  [
    /([?&](?:x-goog-signature|x-goog-credential|x-amz-signature|x-amz-credential|x-amz-security-token|signature|sig|se|sp|token|access_token|key)=)[^&\s"']+/gi,
    `$1${REDACTED}`,
  ],
  [/[A-Za-z0-9+/]{200,}={0,2}/g, REDACTED], // long base64 blobs
];

const DROPPED_HEADERS = new Set(["authorization", "cookie", "set-cookie", "x-api-key"]);

export function scrubText(text: string): string {
  let out = text;
  for (const [pattern, repl] of PATTERNS) out = out.replace(pattern, repl);
  return out;
}

export function scrubValue<T>(value: T): T {
  if (typeof value === "string") return scrubText(value) as T;
  if (Array.isArray(value)) return value.map((v) => scrubValue(v)) as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) out[k] = scrubValue(v);
    return out as T;
  }
  return value;
}

type EventLike = {
  request?: { data?: unknown; cookies?: unknown; headers?: Record<string, string> } & Record<string, unknown>;
  user?: unknown;
} & Record<string, unknown>;

/**
 * Sentry `beforeSend`: drop request bodies (photos travel there), cookies, auth headers and user
 * details (no emails or IPs), then redact every remaining string.
 */
export function scrubEvent<E extends object>(event: E): E {
  const copy: EventLike = { ...(event as EventLike) };
  if (copy.request) {
    const { data: _data, cookies: _cookies, ...request } = copy.request;
    if (request.headers) {
      request.headers = Object.fromEntries(
        Object.entries(request.headers).map(([k, v]) => [k, DROPPED_HEADERS.has(k.toLowerCase()) ? REDACTED : v]),
      );
    }
    copy.request = request;
  }
  delete copy.user;
  return scrubValue(copy) as E;
}
