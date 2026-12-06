// Seeds a look through the API (runs in Maestro's JS engine on the host, where the API listens).
const api = "http://localhost:8000";
const json = { "Content-Type": "application/json" };
// Maestro rejects a POST without a body; the endpoint ignores it.
http.post(api + "/me/photo-consent", { headers: json, body: "{}" });
const garment = json_parse(http.post(api + "/garments", {
  headers: json, body: JSON.stringify({ kind: "link", productUrl: "http://localhost:8099/white-tee.html" }),
}).body);
const render = json_parse(http.post(api + "/try-on", {
  headers: json, body: JSON.stringify({ personPhotoId: "p", garmentIds: [garment.id] }),
}).body);
http.post(api + "/looks", {
  headers: json,
  body: JSON.stringify({ name: "Maestro gallery look", garmentIds: [garment.id], tryOnResultIds: [render.id], occasion: "party" }),
});

function json_parse(s) { return JSON.parse(s); }
