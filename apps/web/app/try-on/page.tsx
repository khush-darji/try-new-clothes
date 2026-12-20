"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { canPreviewHairstyle, canTrySuggestion, groupSuggestions } from "@tnc/shared";
import type { Garment, HairstylePreview, OutfitSuggestions, Pose, SavedLook, SuggestionItem, SuggestMode, TryOnResult } from "@tnc/shared";
import { PhotoConsent } from "@/components/PhotoConsent";
import { PosePicker } from "@/components/PosePicker";
import { safeImg, useApi } from "@/lib/api";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function TryOnPage() {
  const api = useApi();
  // TNC-32: hairstyle preview on my photo, with an original/new toggle (hair only, face unchanged).
  const [hair, setHair] = useState<HairstylePreview | null>(null);
  const [hairOriginal, setHairOriginal] = useState(false);
  const [hairBusy, setHairBusy] = useState(false);
  const [hairError, setHairError] = useState<string | null>(null);

  async function previewHairstyle(item: SuggestionItem) {
    if (!(await api.me()).photoConsentAt) {
      setAskConsent(true);
      return;
    }
    setHairBusy(true);
    setHairError(null);
    try {
      setHair(await api.hairstylePreview({ personPhotoId: "default", hairstyle: item.title }));
      setHairOriginal(false);
    } catch (e) {
      setHairError(e instanceof Error ? e.message : String(e));
    } finally {
      setHairBusy(false);
    }
  }
  const [productUrl, setProductUrl] = useState("");
  const [pose, setPose] = useState<Pose>("original");
  const [lightMakeup, setLightMakeup] = useState(false);
  // TNC-22: up to 2 extra pieces; the API layers them bottom -> top -> outerwear.
  const [extraUrls, setExtraUrls] = useState<string[]>([]);
  const [garments, setGarments] = useState<Garment[]>([]);
  const [result, setResult] = useState<TryOnResult | null>(null);
  const [lookName, setLookName] = useState("");
  const [saved, setSaved] = useState<SavedLook | null>(null);
  const [askConsent, setAskConsent] = useState(false);
  const [suggestions, setSuggestions] = useState<OutfitSuggestions | null>(null);
  // TNC-33: shop new items, wardrobe pieces first, or only what I own.
  const [suggestMode, setSuggestMode] = useState<SuggestMode>("shop");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // TNC-23: the "before" photo is previewed locally only (never uploaded) to compare with the render.
  const [beforeFile, setBeforeFile] = useState<File | null>(null);
  const [split, setSplit] = useState(50);
  // TNC-29: product filters for suggestions (currency + max budget in that currency).
  const [currency, setCurrency] = useState("USD");
  const [budgetMax, setBudgetMax] = useState("");
  const filters = () => ({ currency, ...(budgetMax && Number(budgetMax) >= 0 ? { budgetMax: Number(budgetMax) } : {}) });

  async function run() {
    if (!(await api.me()).photoConsentAt) {
      setAskConsent(true);
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    setSaved(null);
    try {
      const urls = [productUrl, ...extraUrls].map((u) => u.trim()).filter(Boolean);
      const ingested: Garment[] = [];
      for (const url of urls) ingested.push(await api.ingestGarment({ kind: "link", productUrl: url }));
      const garment = ingested[0]!;
      setGarments(ingested);
      setLookName(garment.title ? `Look with ${garment.title}` : "My new look");
      // TODO(TNC): replace with the signed-in user's selected photo.
      const tryOn = await api.tryOn({ personPhotoId: "default", garmentIds: ingested.map((g) => g.id), pose, makeup: lightMakeup ? "light" : "none" });
      setResult(tryOn);
      setSuggestions(await api.suggest(garment.id, "shop", filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function applyFilters() {
    if (!garments[0]) return;
    setError(null);
    try {
      setSuggestions(await api.suggest(garments[0].id, suggestMode, filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function changeSuggestMode(mode: SuggestMode) {
    if (!garments[0]) return;
    setSuggestMode(mode);
    setError(null);
    try {
      setSuggestions(await api.suggest(garments[0].id, mode, filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  // TNC-31: render a suggested piece together with the pieces already on.
  async function trySuggestion(item: SuggestionItem) {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const res = await api.trySuggestion({ garmentIds: garments.map((g) => g.id), suggestion: item, pose, makeup: lightMakeup ? "light" : "none" });
      setGarments([...garments, res.garment]);
      setResult(res.result);
      setNotice(`Added “${res.garment.title ?? item.title}” to your outfit (${garments.length + 1} pieces).`);
      window.scrollTo({ top: 0, behavior: "smooth" });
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
        <label htmlFor="before-photo">Your photo (optional, for before/after)</label>
        <input
          id="before-photo"
          type="file"
          accept="image/*"
          onChange={(e) => {
            const f = e.target.files?.[0];
            setBeforeFile(f ?? null);
          }}
        />
        <PosePicker value={pose} onChange={setPose} />
        <label style={{ display: "flex", gap: 8, alignItems: "center", margin: "8px 0" }}>
          <input type="checkbox" data-testid="makeup-toggle" checked={lightMakeup} onChange={(e) => setLightMakeup(e.target.checked)} />
          <span>Light makeup (subtle skin evening, lip tint, brows)</span>
        </label>
        <p className="muted" style={{ fontSize: 13 }}>Your face is always kept as it is. Makeup only changes colour, never the shape of your face.</p>
        <button className="btn" onClick={run} disabled={busy || !productUrl}>
          {busy ? "Working…" : "Try it on"}
        </button>
        {busy && <p role="status" className="muted">Rendering your try-on…</p>}
        {error && <p style={{ color: "var(--accent)" }}>{error}</p>}
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0 }}>Result</h2>
        {result ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={safeImg(result.imageUrl)} alt="You wearing the selected garment" style={{ width: "100%", borderRadius: 8 }} />
            {beforeFile && (
              <div style={{ marginTop: 8 }}>
                <div style={{ position: "relative" }}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={safeImg(result.imageUrl)} alt="After" style={{ width: "100%", borderRadius: 8, display: "block" }} />
                  <BeforeCanvas file={beforeFile} clip={100 - split} />
                </div>
                <label htmlFor="compare">Before / after</label>
                <input id="compare" type="range" min={0} max={100} value={split} onChange={(e) => setSplit(Number(e.target.value))} />
              </div>
            )}
            {notice && <p role="status">{notice}</p>}
            <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
              <button className="btn" onClick={run} disabled={busy}>
                Try again
              </button>
              {suggestions && (
                <a className="btn" href="#matching-pieces">
                  See matching pieces
                </a>
              )}
            </div>
          </>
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
        <section id="matching-pieces" className="card" style={{ gridColumn: "1 / -1" }}>
          <h2 style={{ marginTop: 0 }}>Goes well with</h2>
          <div role="group" aria-label="Suggestion source" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {(
              [
                ["shop", "Shop new items"],
                ["mixed", "Wardrobe first"],
                ["wardrobe", "Only my wardrobe"],
              ] as const
            ).map(([mode, label]) => (
              <button
                key={mode}
                type="button"
                className="btn"
                aria-pressed={suggestMode === mode}
                style={{ fontWeight: suggestMode === mode ? 700 : 400 }}
                onClick={() => changeSuggestMode(mode)}
              >
                {label}
              </button>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end", marginTop: 8 }}>
            <div>
              <label htmlFor="shop-currency">Currency</label>
              <select id="shop-currency" value={currency} onChange={(e) => setCurrency(e.target.value)}>
                {["USD", "GBP", "EUR", "INR"].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="shop-budget">Max price</label>
              <input id="shop-budget" type="number" min={0} inputMode="decimal" placeholder="No limit" value={budgetMax} onChange={(e) => setBudgetMax(e.target.value)} />
            </div>
            <button type="button" className="btn" onClick={applyFilters}>Apply filters</button>
          </div>
          {suggestMode === "wardrobe" && suggestions.items.every((i) => !i.ownedGarmentId) && (
            <p className="muted">Nothing in your wardrobe matches this piece yet. Add more clothes or switch to “Shop new items”.</p>
          )}
          {groupSuggestions(suggestions.items).map((section) => (
            <div key={section.id} data-testid={`suggestions-${section.id}`} style={{ marginTop: 16 }}>
              <h3 style={{ marginBottom: 8 }}>{section.title}</h3>
              <div className="grid">
                {section.items.map((item) => (
                  <div key={item.kind + item.title} className="card">
                    {item.referenceImageUrl && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={item.referenceImageUrl} alt={`${item.title} reference`} style={{ width: "100%", borderRadius: 8 }} />
                    )}
                    {item.ownedGarmentId && <strong data-testid="owned-badge">You own this</strong>}
                    <small className="muted" style={{ display: "block" }}>{item.kind} · {item.season}</small>
                    <h4 style={{ margin: "6px 0" }}>{item.title}</h4>
                    {item.colors.length > 0 && <small className="muted">Colours: {item.colors.join(", ")}</small>}
                    <p className="muted">{item.reason}</p>
                    {item.products.map((p) => (
                      <a key={p.url} data-testid="product" href={p.url} target="_blank" rel="noreferrer" style={{ display: "flex", gap: 8, alignItems: "center", margin: "6px 0" }}>
                        {p.imageUrl?.startsWith("data:image/") && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={p.imageUrl} alt="" width={48} height={60} style={{ borderRadius: 6 }} />
                        )}
                        <span>
                          {p.title}
                          {p.price !== null && <strong style={{ display: "block" }}>{new Intl.NumberFormat(undefined, { style: "currency", currency: p.currency }).format(p.price)}</strong>}
                        </span>
                      </a>
                    ))}
                    {item.links.map((l) => (
                      <a key={l.url} href={l.url} target="_blank" rel="noreferrer" style={{ display: "block" }}>
                        {l.label}
                      </a>
                    ))}
                    {canPreviewHairstyle(item) && (
                      <div data-testid="hairstyle-preview-block" style={{ marginTop: 8 }}>
                        <button type="button" className="btn" disabled={hairBusy} onClick={() => previewHairstyle(item)} aria-label={`Preview ${item.title} on my photo`}>
                          {hairBusy ? "Previewing…" : "Preview on my photo"}
                        </button>
                        {hairError && <p role="alert" data-testid="hairstyle-error" style={{ color: "#b4532a" }}>{hairError}</p>}
                        {hair && hair.hairstyle === item.title && (
                          <div data-testid="hairstyle-preview" style={{ marginTop: 8 }}>
                            <div role="group" aria-label="Compare hairstyle" style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                              <button type="button" className="btn" aria-pressed={hairOriginal} onClick={() => setHairOriginal(true)}>Original</button>
                              <button type="button" className="btn" aria-pressed={!hairOriginal} onClick={() => setHairOriginal(false)}>New hairstyle</button>
                            </div>
                            {!hairOriginal && hair.imageUrl.startsWith("data:image/") && (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img data-testid="hairstyle-new" src={hair.imageUrl} alt={`You with ${item.title}`} style={{ width: "100%", borderRadius: 8 }} />
                            )}
                            {hairOriginal && hair.originalImageUrl.startsWith(`${API_URL}/`) && (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img data-testid="hairstyle-original" src={hair.originalImageUrl} alt="Your original photo" style={{ width: "100%", borderRadius: 8 }} />
                            )}
                            <small className="muted">Only your hair changed. Your face is kept as it is.</small>
                          </div>
                        )}
                      </div>
                    )}
                    {canTrySuggestion(item) && (
                      <button
                        type="button"
                        className="btn"
                        style={{ marginTop: 8 }}
                        disabled={busy || !result || garments.length >= 3}
                        onClick={() => trySuggestion(item)}
                        aria-label={`Try ${item.title} with my outfit`}
                      >
                        Try this with my outfit
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

/**
 * TNC-61: draws the local "before" photo onto a canvas instead of putting a URL into an <img src>.
 * The file never leaves the browser and no URL is built from it (so nothing can be reinterpreted as HTML).
 */
function BeforeCanvas({ file, clip }: { file: File; clip: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let cancelled = false;
    createImageBitmap(file)
      .then((bmp) => {
        const canvas = ref.current;
        const ctx = canvas?.getContext("2d");
        if (cancelled || !canvas || !ctx) return;
        canvas.width = bmp.width;
        canvas.height = bmp.height;
        ctx.drawImage(bmp, 0, 0);
        bmp.close();
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [file]);
  return (
    <canvas
      ref={ref}
      role="img"
      aria-label="Before"
      style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", borderRadius: 8, clipPath: `inset(0 ${clip}% 0 0)` }}
    />
  );
}
