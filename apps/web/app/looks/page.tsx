"use client";

import type { GarmentSeason, LookSort, LooksSummary, Occasion, SavedLook } from "@tnc/shared";
import Link from "next/link";
import { useEffect, useState } from "react";
import { safeImg, useApi } from "@/lib/api";

const SORTS: { value: LookSort; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "name", label: "Name A–Z" },
];
const OCCASIONS: Occasion[] = ["casual", "work", "party", "sport", "formal", "travel"];

export default function LooksPage() {
  const api = useApi();
  const [season, setSeason] = useState<GarmentSeason | "">("");
  const [occasion, setOccasion] = useState<Occasion | "">("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<LookSort>("newest");
  const [favouritesOnly, setFavouritesOnly] = useState(false);
  const [looks, setLooks] = useState<SavedLook[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<LooksSummary | null>(null);

  useEffect(() => {
    api.looksSummary().then(setSummary).catch(() => setSummary(null));
    api
      .listLooks({ season: season || undefined, occasion: occasion || undefined, q: search.trim() || undefined, favourite: favouritesOnly || undefined, sort })
      .then(setLooks)
      .catch((e: unknown) => setError(String(e)));
  }, [api, season, occasion, search, favouritesOnly, sort]);

  const filtered = Boolean(season || occasion || search.trim() || favouritesOnly);
  const clearFilters = () => {
    setSeason("");
    setOccasion("");
    setSearch("");
    setFavouritesOnly(false);
  };

  return (
    <>
      <h1>Saved looks</h1>
      {summary && (
        <p data-testid="looks-summary">
          {summary.total} {summary.total === 1 ? "look" : "looks"} · {summary.favourites} {summary.favourites === 1 ? "favourite" : "favourites"}
          {summary.total > 0 && (
            <span className="muted">
              {" "}({(["summer", "winter", "all"] as const).filter((s) => summary.bySeason[s]).map((s) => `${summary.bySeason[s]} ${s === "all" ? "all-season" : s}`).join(", ")})
            </span>
          )}
          {summary.byOccasion && Object.keys(summary.byOccasion).length > 0 && (
            <span className="muted" data-testid="looks-summary-occasions">
              {" "}· {Object.entries(summary.byOccasion).map(([o, n]) => `${n} ${o}`).join(", ")}
            </span>
          )}
        </p>
      )}
      <div style={{ marginBottom: 16 }}>
        <label htmlFor="f-look-search">Search looks</label>
        <input id="f-look-search" type="search" maxLength={60} placeholder="Name or note…" value={search}
          onChange={(e) => setSearch(e.target.value)} />
      </div>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", marginBottom: 16 }}>
        <div>
          <label htmlFor="f-look-season">Season</label>
          <select id="f-look-season" value={season} onChange={(e) => setSeason(e.target.value as GarmentSeason | "")}>
            <option value="">Any season</option>
            <option value="summer">summer</option>
            <option value="winter">winter</option>
          </select>
        </div>
        <div>
          <label htmlFor="f-look-occasion">Occasion</label>
          <select id="f-look-occasion" value={occasion} onChange={(e) => setOccasion(e.target.value as Occasion | "")}>
            <option value="">Any occasion</option>
            {OCCASIONS.map((o) => <option key={o} value={o}>{o}</option>)}
          </select>
        </div>
        <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input type="checkbox" checked={favouritesOnly} onChange={(e) => setFavouritesOnly(e.target.checked)} />
          Favourites only
        </label>
        <div>
          <label htmlFor="f-look-sort">Sort</label>
          <select id="f-look-sort" value={sort} onChange={(e) => setSort(e.target.value as LookSort)}>
            {SORTS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="muted">Could not load looks: {error}</p>}
      {filtered && (
        <button type="button" className="secondary" onClick={clearFilters} style={{ marginBottom: 12 }}>Clear filters</button>
      )}
      {filtered && looks && summary && (
        <p className="muted" data-testid="looks-result-count" role="status">
          Showing {looks.length} of {summary.total} {summary.total === 1 ? "look" : "looks"}
        </p>
      )}
      {looks?.length === 0 && <p className="muted">No saved looks match.</p>}
      <div className="grid">
        {looks?.map((look) => (
          <Link key={look.id} href={`/looks/${look.id}`} className="card" style={{ textDecoration: "none" }} aria-label={look.name}>
            {look.thumbnailUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={safeImg(look.thumbnailUrl)} alt="" style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 8 }} />
            ) : (
              <div className="muted" style={{ aspectRatio: "1", display: "grid", placeItems: "center", background: "var(--bg)", borderRadius: 8 }}>
                No render yet
              </div>
            )}
            <h3 style={{ margin: "10px 0 4px" }}>{look.favourite ? "★ " : ""}{look.name}</h3>
            <p className="muted" style={{ margin: 0 }}>
              {look.garmentIds.length} {look.garmentIds.length === 1 ? "item" : "items"} ·{" "}
              {look.season === "all" ? "all seasons" : look.season}
              {look.occasion ? ` · ${look.occasion}` : ""} · AR/VR export: {look.export?.status ?? "not started"}
            </p>
          </Link>
        ))}
      </div>
    </>
  );
}
