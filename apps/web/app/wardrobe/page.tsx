"use client";

import type { Garment, GarmentCategory, GarmentSeason } from "@tnc/shared";
import { useCallback, useEffect, useState } from "react";
import { useApi } from "@/lib/api";

const CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"];
const SEASONS: GarmentSeason[] = ["summer", "winter", "all"];
const COLORS = ["black", "white", "grey", "navy", "blue", "light blue", "red", "pink", "green", "olive", "yellow",
  "orange", "brown", "beige", "purple"];

function GarmentCard({ garment, onSaved }: { garment: Garment; onSaved: (g: Garment) => void }) {
  const api = useApi();
  const [editing, setEditing] = useState(false);
  const [category, setCategory] = useState(garment.category);
  const [season, setSeason] = useState(garment.season);
  const [colors, setColors] = useState(garment.colors.join(", "));
  const [error, setError] = useState<string | null>(null);
  const name = garment.title ?? "Untitled garment";

  async function save() {
    setError(null);
    try {
      const list = colors.split(",").map((c) => c.trim().toLowerCase()).filter(Boolean).slice(0, 3);
      onSaved(await api.updateGarment(garment.id, { category, season, colors: list }));
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <article className="card" aria-label={name}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={garment.imageUrl} alt={name} style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 8 }} />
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
          <button className="btn" onClick={() => setEditing(true)}>Correct details</button>
        </>
      ) : (
        <>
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

export default function WardrobePage() {
  const api = useApi();
  const [category, setCategory] = useState<GarmentCategory | "">("");
  const [season, setSeason] = useState<GarmentSeason | "">("");
  const [color, setColor] = useState("");
  const [garments, setGarments] = useState<Garment[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .listGarments({ category: category || undefined, season: season || undefined, color: color || undefined })
      .then(setGarments)
      .catch((e: unknown) => setError(String(e)));
  }, [api, category, season, color]);
  useEffect(load, [load]);

  return (
    <>
      <h1>My wardrobe</h1>
      <p className="muted">Category, season and colours are detected automatically. Correct them anytime.</p>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", marginBottom: 16 }}>
        <div>
          <label htmlFor="f-category">Category</label>
          <select id="f-category" value={category} onChange={(e) => setCategory(e.target.value as GarmentCategory | "")}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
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
      </div>
      {error && <p className="muted">Could not load your wardrobe: {error}</p>}
      {garments?.length === 0 && <p className="muted">No garments match. Add one from the Try on page.</p>}
      <div className="grid">
        {garments?.map((g) => (
          <GarmentCard key={`${g.id}-${g.category}-${g.season}-${g.colors.join()}`} garment={g} onSaved={load} />
        ))}
      </div>
    </>
  );
}
