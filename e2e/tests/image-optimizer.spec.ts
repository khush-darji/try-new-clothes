import { expect, test } from "./media";

/** TNC-56: the Next.js image optimizer must not be an open proxy for arbitrary hosts. */
test("image optimizer rejects hosts that are not allow-listed", async ({ request }) => {
  const res = await request.get(`/_next/image?url=${encodeURIComponent("https://example.com/x.png")}&w=64&q=75`);
  expect(res.status()).toBe(400);
});
