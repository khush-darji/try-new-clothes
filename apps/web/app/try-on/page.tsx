"use client";

import Link from "next/link";
import { useState } from "react";
import type { Garment, OutfitSuggestions, Pose, SavedLook, TryOnResult } from "@tnc/shared";
import { PhotoConsent } from "@/components/PhotoConsent";
import { useApi } from "@/lib/api";

export default function TryOnPage() {
  const api = useApi();
  const [productUrl, setProductUrl] = useState("");
  const [pose, setPose] = useState<Pose>("original");
  // TNC-22: up to 2 extra pieces; the API layers them bottom -> top -> outerwear.
  const [extraUrls, setExtraUrls] = useState<string[]>([]);
  const [garments, setGarments] = useState<Garment[]>([]);
  const [result, setResult] = useState<TryOnResult | null>(null);
  const [lookName, setLookName] = useState("");
  const [saved, setSaved] = useState<SavedLook | null>(null);
  const [askConsent, setAskConsent] = useState(false);
  const [suggestions, setSuggestions] = useState<OutfitSuggestions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    if (!(await api.me()).photoConsentAt) {
      setAskConsent(true);
      return;
    }
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const urls = [productUrl, ...extraUrls].map((u) => u.trim()).filter(Boolean);
      const ingested: Garment[] = [];
      for (const url of urls) ingested.push(await api.ingestGarment({ kind: "link", productUrl: url }));
      const garment = ingested[0]!;
      setGarments(ingested);
      setLookName(garment.title ? `Look with ${garment.title}` : "My new look");
      // TODO(TNC): replace with the signed-in user's selected photo.
      const tryOn = await api.tryOn({ personPhotoId: "demo-person", garmentIds: ingested.map((g) => g.id), pose, makeup: "none" });
      setResult(tryOn);
      setSuggestions(await api.suggest(garment.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function agreeAndRun() {
    setBusy(true);
    try {
      await api.givePhotoConsent();
      setAskConsent(false);
    } finally {
      setBusy(false);
    }
    await run();
  }

  async function saveLook() {
    if (!garments.length || !result) return;
    setBusy(true);
    setError(null);
    try {
      setSaved(
        await api.saveLook({
          name: lookName.trim() || "My new look",
          garmentIds: result.request.garmentIds,
          tryOnResultIds: [result.id],
          suggestions: suggestions?.items ?? [],
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid">
      {askConsent && <PhotoConsent busy={busy} onAgree={agreeAndRun} onCancel={() => setAskConsent(false)} />}
      <section className="card">
        <h2 style={{ marginTop: 0 }}>Try something on</h2>
        <label htmlFor="url">Product link</label>
        <input id="url" placeholder="https://shop.example.com/t-shirt" value={productUrl} onChange={(e) => setProductUrl(e.target.value)} />
        {extraUrls.map((u, i) => (
          <div key={i}>
            <label htmlFor={`extra-${i}`}>{`Extra piece ${i + 1} link`}</label>
            <input id={`extra-${i}`} placeholder="https://shop.example.com/jeans" value={u} onChange={(e) => setExtraUrls(extraUrls.map((x, j) => (j === i ? e.target.value : x)))} />
            <button type="button" className="btn" onClick={() => setExtraUrls(extraUrls.filter((_, j) => j !== i))}>
              {`Remove extra piece ${i + 1}`}
            </button>
          </div>
        ))}
        {extraUrls.length < 2 && (
          <button type="button" className="btn" style={{ marginTop: 8 }} onClick={() => setExtraUrls([...extraUrls, ""])}>
            Add another piece
          </button>
        )}
        <p className="muted" style={{ fontSize: 13 }}>Up to 3 pieces, one per layer (bottom, top, outerwear).</p>
        <label htmlFor="pose">Pose</label>
        <select id="pose" value={pose} onChange={(e) => setPose(e.target.value as Pose)}>
          <option value="original">Keep my pose</option>
          <option value="standing-front">Standing, front</option>
          <option value="standing-3q">Standing, three-quarter</option>
          <option value="walking">Walking</option>
          <option value="sitting">Sitting</option>
        </select>
        <p className="muted" style={{ fontSize: 13 }}>Your face and body size are always kept as they are.</p>
        <button className="btn" onClick={run} disabled={busy || !productUrl}>
          {busy ? "Working…" : "Try it on"}
        </button>
        {error && <p style={{ color: "var(--accent)" }}>{error}</p>}
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0 }}>Result</h2>
        {result ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={result.imageUrl} alt="You wearing the selected garment" style={{ width: "100%", borderRadius: 8 }} />
        ) : (
          <p className="muted">Your try-on will appear here.</p>
        )}
        {result &&
          (saved ? (
            <p role="status">
              Saved “{saved.name}”. <Link href="/looks">View saved looks</Link>
            </p>
          ) : (
            <>
              <label htmlFor="look-name">Look name</label>
              <input id="look-name" value={lookName} onChange={(e) => setLookName(e.target.value)} />
              <button className="btn" style={{ marginTop: 12 }} onClick={saveLook} disabled={busy}>
                Save look
              </button>
            </>
          ))}
      </section>

      {suggestions && (
        <section className="card" style={{ gridColumn: "1 / -1" }}>
          <h2 style={{ marginTop: 0 }}>Goes well with</h2>
          <div className="grid">
            {suggestions.items.map((item) => (
              <div key={item.kind + item.title} className="card">
                <small className="muted">{item.kind} · {item.season}</small>
                <h4 style={{ margin: "6px 0" }}>{item.title}</h4>
                <p className="muted">{item.reason}</p>
                {item.links.map((l) => (
                  <a key={l.url} href={l.url} target="_blank" rel="noreferrer" style={{ display: "block" }}>
                    {l.label}
                  </a>
                ))}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
