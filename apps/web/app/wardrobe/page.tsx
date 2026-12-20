"use client";

import type { Garment, GarmentCategory, GarmentSeason, GarmentSort, GarmentUpdate, WardrobeSummary } from "@tnc/shared";
import { useCallback, useEffect, useState } from "react";
import { safeImg, useApi } from "@/lib/api";

const CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"];
const SORTS: { value: GarmentSort; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "name", label: "Name A–Z" },
  { value: "brand", label: "Brand A–Z" },
];
const SEASONS: GarmentSeason[] = ["summer", "winter", "all"];
const COLORS = ["black", "white", "grey", "navy", "blue", "light blue", "red", "pink", "green", "olive", "yellow",
  "orange", "brown", "beige", "purple"];

function GarmentCard({ garment, onSaved }: { garment: Garment; onSaved: () => void }) {
  const api = useApi();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(garment.title ?? "");
  const [brand, setBrand] = useState(garment.brand ?? "");
  const [category, setCategory] = useState(garment.category);
  const [season, setSeason] = useState(garment.season);
  const [colors, setColors] = useState(garment.colors.join(", "));
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const name = garment.title ?? "Untitled garment";

  async function remove() {
    setError(null);
    try {
      await api.deleteGarment(garment.id);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function toggleFavourite() {
    setError(null);
    try {
      await api.updateGarment(garment.id, { favourite: !garment.favourite });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function save() {
    setError(null);
    try {
      const list = colors.split(",").map((c) => c.trim().toLowerCase()).filter(Boolean).slice(0, 3);
      const change: GarmentUpdate = { category, season, colors: list };
      if (title.trim()) change.title = title.trim();
      if (brand.trim()) change.brand = brand.trim();
      await api.updateGarment(garment.id, change);
      onSaved();
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <article className="card" aria-label={name}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={safeImg(garment.imageUrl)} alt={name} style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 8 }} />
      <h3 style={{ margin: "10px 0 4px" }}>{name}</h3>
      {!editing ? (
        <>
          <p className="muted" style={{ margin: 0 }}>
            {garment.category} · {garment.season === "all" ? "all seasons" : garment.season}
          </p>
          <p style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {garment.colors.map((c) => (
              <span key={c} className="chip">{c}</span>
            ))}
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => setEditing(true)}>Correct details</button>
            <button className="btn" style={{ background: "var(--muted)" }} aria-pressed={garment.favourite}
              aria-label={`${garment.favourite ? "Unfavourite" : "Favourite"} ${name}`} onClick={toggleFavourite}>
              {garment.favourite ? "★ Favourite" : "☆ Favourite"}
            </button>
            {!confirming ? (
              <button className="btn" style={{ background: "var(--muted)" }} aria-label={`Remove ${name}`} onClick={() => setConfirming(true)}>
                Remove
              </button>
            ) : (
              <span role="group" aria-label={`Confirm removing ${name}`} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span className="muted">Remove from wardrobe?</span>
                <button className="btn" onClick={remove}>Yes, remove</button>
                <button className="btn" style={{ background: "var(--muted)" }} onClick={() => setConfirming(false)}>Keep</button>
              </span>
            )}
          </div>
          {error && <p role="alert" style={{ color: "var(--accent)" }}>{error}</p>}
        </>
      ) : (
        <>
          <label htmlFor={`name-${garment.id}`}>Name</label>
          <input id={`name-${garment.id}`} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
          <label htmlFor={`brand-${garment.id}`}>Brand</label>
          <input id={`brand-${garment.id}`} value={brand} maxLength={120} onChange={(e) => setBrand(e.target.value)} />
          <label htmlFor={`cat-${garment.id}`}>Category</label>
          <select id={`cat-${garment.id}`} value={category} onChange={(e) => setCategory(e.target.value as GarmentCategory)}>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <label htmlFor={`season-${garment.id}`}>Season</label>
          <select id={`season-${garment.id}`} value={season} onChange={(e) => setSeason(e.target.value as GarmentSeason)}>
            {SEASONS.map((s) => <option key={s} value={s}>{s === "all" ? "all seasons" : s}</option>)}
          </select>
          <label htmlFor={`colors-${garment.id}`}>Colours (up to 3, comma-separated)</label>
          <input id={`colors-${garment.id}`} value={colors} onChange={(e) => setColors(e.target.value)} />
          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <button className="btn" onClick={save}>Save</button>
            <button className="btn" style={{ background: "var(--muted)" }} onClick={() => setEditing(false)}>Cancel</button>
          </div>
          {error && <p role="alert" style={{ color: "var(--accent)" }}>{error}</p>}
        </>
      )}
    </article>
  );
}

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/** TNC-15: add a garment from a photo (file picker, or drag and drop). */
function AddGarmentPhoto({ onAdded }: { onAdded: () => void }) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function add(file: File | undefined) {
    if (!file) return;
    setError(null);
    setMessage(null);
    if (!ACCEPTED.includes(file.type)) return setError("Upload a JPEG, PNG or WebP photo.");
    setBusy(true);
    try {
      const up = await api.uploadImage(file, file.type);
      const garment = await api.ingestGarment({ kind: "upload", uploadId: up.id });
      setMessage(`Added to your wardrobe as ${garment.category}.`);
      onAdded();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="card"
      aria-labelledby="add-photo-heading"
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); void add(e.dataTransfer.files[0]); }}
      style={{ marginBottom: 16, outline: over ? "2px dashed var(--accent)" : undefined }}
    >
      <h2 id="add-photo-heading" style={{ marginTop: 0 }}>Add a garment photo</h2>
      <p className="muted">A flat-lay, a hanger shot, or a photo of someone wearing it. Drop it here or choose a file.</p>
      <label htmlFor="garment-photo">Garment photo</label>
      <input
        id="garment-photo"
        type="file"
        accept={ACCEPTED.join(",")}
        disabled={busy}
        onChange={(e) => { void add(e.target.files?.[0]); e.target.value = ""; }}
      />
      {busy && <p className="muted" role="status">Uploading…</p>}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert" style={{ color: "var(--accent)" }}>{error}</p>}
    </section>
  );
}

export default function WardrobePage() {
  const api = useApi();
  const [category, setCategory] = useState<GarmentCategory | "">("");
  const [season, setSeason] = useState<GarmentSeason | "">("");
  const [color, setColor] = useState("");
  const [search, setSearch] = useState("");
  const [favouritesOnly, setFavouritesOnly] = useState(false);
  const [sort, setSort] = useState<GarmentSort>("newest");
  const [garments, setGarments] = useState<Garment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<WardrobeSummary | null>(null);

  const load = useCallback(() => {
    api.wardrobeSummary().then(setSummary).catch(() => setSummary(null));
    api
      .listGarments({ category: category || undefined, season: season || undefined, color: color || undefined, q: search.trim() || undefined, favourite: favouritesOnly || undefined, sort })
      .then(setGarments)
      .catch((e: unknown) => setError(String(e)));
  }, [api, category, season, color, search, favouritesOnly, sort]);
  useEffect(load, [load]);

  const filtered = Boolean(category || season || color || search.trim() || favouritesOnly);
  const clearFilters = () => {
    setCategory("");
    setSeason("");
    setColor("");
    setSearch("");
    setFavouritesOnly(false);
  };

  return (
    <>
      <h1>My wardrobe</h1>
      <p className="muted">Category, season and colours are detected automatically. Correct them anytime.</p>
      {summary && (
        <p data-testid="wardrobe-summary">
          {summary.total} {summary.total === 1 ? "piece" : "pieces"} · {summary.favourites} {summary.favourites === 1 ? "favourite" : "favourites"}
          {summary.total > 0 && (
            <span className="muted">
              {" "}({CATEGORIES.filter((c) => summary.byCategory[c]).map((c) => `${summary.byCategory[c]} ${c}`).join(", ")})
            </span>
          )}
        </p>
      )}
      <AddGarmentPhoto onAdded={load} />
      <div style={{ marginBottom: 16 }}>
        <label htmlFor="f-search">Search wardrobe</label>
        <input id="f-search" type="search" maxLength={60} placeholder="Name, brand, colour…" value={search}
          onChange={(e) => setSearch(e.target.value)} />
      </div>
      <label style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 16 }}>
        <input type="checkbox" checked={favouritesOnly} onChange={(e) => setFavouritesOnly(e.target.checked)} />
        Favourites only
      </label>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", marginBottom: 16 }}>
        <div>
          <label htmlFor="f-category">Category</label>
          <select id="f-category" value={category} onChange={(e) => setCategory(e.target.value as GarmentCategory | "")}>
            <option value="">All categories</option>
            {/* TNC-71: how many pieces I own in each category */}
            {CATEGORIES.map((c) => <option key={c} value={c}>{summary?.byCategory[c] ? `${c} (${summary.byCategory[c]})` : c}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-season">Season</label>
          <select id="f-season" value={season} onChange={(e) => setSeason(e.target.value as GarmentSeason | "")}>
            <option value="">Any season</option>
            <option value="summer">summer</option>
            <option value="winter">winter</option>
          </select>
        </div>
        <div>
          <label htmlFor="f-color">Colour</label>
          <select id="f-color" value={color} onChange={(e) => setColor(e.target.value)}>
            <option value="">Any colour</option>
            {COLORS.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-sort">Sort</label>
          <select id="f-sort" value={sort} onChange={(e) => setSort(e.target.value as GarmentSort)}>
            {SORTS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="muted">Could not load your wardrobe: {error}</p>}
      {filtered && (
        <button type="button" className="btn" onClick={clearFilters} style={{ marginBottom: 12 }}>Clear filters</button>
      )}
      {filtered && garments && summary && (
        <p className="muted" data-testid="wardrobe-result-count" role="status">
          Showing {garments.length} of {summary.total} {summary.total === 1 ? "piece" : "pieces"}
        </p>
      )}
      {garments?.length === 0 && <p className="muted">No garments match. Add a photo above, or a product link on the Try on page.</p>}
      <div className="grid">
        {garments?.map((g) => (
          <GarmentCard key={`${g.id}-${g.category}-${g.season}-${g.colors.join()}-${g.favourite}-${g.title}-${g.brand}`} garment={g} onSaved={load} />
        ))}
      </div>
    </>
  );
}
