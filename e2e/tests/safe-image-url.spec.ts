import { expect, test } from "@playwright/test";
import { safeImageUrl } from "../../apps/web/lib/safe-image-url";

// TNC-61: only blob: URLs and URLs on the API origin may reach an <img src>.
const API = "http://localhost:8000";

test.describe("safeImageUrl", () => {
  test("allows blob: object URLs and API-origin URLs", () => {
    expect(safeImageUrl("blob:http://localhost:3000/1b2c", API)).toBe("blob:http://localhost:3000/1b2c");
    expect(safeImageUrl("http://localhost:8000/photos/1/file?sig=x", API)).toBe("http://localhost:8000/photos/1/file?sig=x");
  });

  test("never allows javascript:, data:, other origins or junk", () => {
    for (const bad of [
      "javascript:alert(1)",
      "JaVaScRiPt:alert(1)",
      "data:text/html,<script>alert(1)</script>",
      "https://evil.example.com/x.png",
      "http://localhost:8000.evil.example.com/x.png",
      "https://localhost:8000/x.png",
      "//evil.example.com/x.png",
      "not a url",
      "",
      null,
      undefined,
    ]) {
      expect(safeImageUrl(bad as string | null | undefined, API)).toBeNull();
    }
  });

  test("an unparseable API origin allows only blob:", () => {
    expect(safeImageUrl("http://localhost:8000/x.png", "nonsense")).toBeNull();
    expect(safeImageUrl("blob:http://localhost:3000/a", "nonsense")).not.toBeNull();
  });
});
