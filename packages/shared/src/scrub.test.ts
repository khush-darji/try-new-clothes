import assert from "node:assert/strict";
import { test } from "node:test";
import { REDACTED, scrubEvent, scrubText } from "./scrub";

test("redacts signed photo URLs, bearer tokens, data URLs and long base64", () => {
  assert.equal(
    scrubText("GET https://api.example.com/uploads/abc?exp=1797000000&sig=deadbeef01 failed"),
    `GET https://api.example.com/uploads/abc?exp=1797000000&sig=${REDACTED} failed`,
  );
  assert.equal(scrubText("Authorization: Bearer eyJhbGciOi.abc.def"), `Authorization: Bearer ${REDACTED}`);
  assert.equal(scrubText("img data:image/png;base64,iVBORw0KGgo="), `img data:${REDACTED}`);
  assert.equal(scrubText(`blob: ${"A".repeat(250)} end`), `blob: ${REDACTED} end`);
  assert.equal(scrubText("https://s3/x?X-Amz-Signature=abc&ok=1"), `https://s3/x?X-Amz-Signature=${REDACTED}&ok=1`);
  assert.equal(scrubText("nothing secret here"), "nothing secret here");
});

test("scrubEvent drops bodies, cookies, auth headers and user, and scrubs nested strings", () => {
  const event = {
    message: "upload failed for https://api/uploads/1?exp=1&sig=abc",
    user: { email: "someone@example.com", ip_address: "1.2.3.4" },
    request: {
      url: "https://app/looks?token=secret",
      data: "raw photo bytes",
      cookies: { session: "s" },
      headers: { Authorization: "Bearer t0k3n", "user-agent": "test" },
    },
    breadcrumbs: [{ data: { url: "https://api/uploads/2?exp=2&sig=def" } }],
  };
  const out = scrubEvent(event);
  assert.equal(out.user, undefined);
  assert.equal(out.request?.data, undefined);
  assert.equal(out.request?.cookies, undefined);
  assert.deepEqual(out.request?.headers, { Authorization: REDACTED, "user-agent": "test" });
  assert.equal(out.request?.url, `https://app/looks?token=${REDACTED}`);
  assert.equal(out.message, `upload failed for https://api/uploads/1?exp=1&sig=${REDACTED}`);
  assert.equal(out.breadcrumbs[0]?.data.url, `https://api/uploads/2?exp=2&sig=${REDACTED}`);
  // The input is not mutated.
  assert.equal(event.request.data, "raw photo bytes");
});
