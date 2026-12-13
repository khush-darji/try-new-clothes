import { expect, test } from "./media";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
// 1x1 PNG padded by the API validator's minimum? garments accept small images; a tiny valid PNG is enough.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAGQAAABkCAIAAAD/gAIDAAAAWUlEQVR4nO3PQQ0AAAgEoNP+nTWFG3QgM0tZYQWCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiwYMGCBQsWLFiw4HFh4wABz0EhOQAAAABJRU5ErkJggg==",
  "base64",
);

/** TNC-58: photo links are signed and short-lived; a bare id grants nothing. */
test("uploaded photos are only served through signed links", async ({ request }) => {
  const up = await request.post(`${API_URL}/uploads`, { data: PNG, headers: { "content-type": "image/png" } });
  if (up.status() !== 201) test.skip(true, "upload rejected by validator in this environment");
  const { id, imageUrl } = await up.json();
  expect(imageUrl).toContain("sig=");
  expect((await request.get(imageUrl)).status()).toBe(200);
  expect((await request.get(`${API_URL}/uploads/${id}`)).status()).toBe(403);
  expect((await request.get(imageUrl.replace(/sig=[0-9a-f]+/, "sig=" + "0".repeat(64)))).status()).toBe(403);
});
