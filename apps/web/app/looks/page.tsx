"use client";

import { useEffect, useState } from "react";
import type { SavedLook } from "@tnc/shared";
import { useApi } from "@/lib/api";

export default function LooksPage() {
  const api = useApi();
  const [looks, setLooks] = useState<SavedLook[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listLooks().then(setLooks).catch((e: unknown) => setError(String(e)));
  }, [api]);

  return (
    <>
      <h1>Saved looks</h1>
      {error && <p className="muted">Could not load looks: {error}</p>}
      {looks?.length === 0 && <p className="muted">No saved looks yet.</p>}
      <div className="grid">
        {looks?.map((look) => (
          <div key={look.id} className="card">
            <h3 style={{ marginTop: 0 }}>{look.name}</h3>
            <p className="muted">{look.garmentIds.length} {look.garmentIds.length === 1 ? "item" : "items"} · AR/VR export: {look.export?.status ?? "not started"}</p>
          </div>
        ))}
      </div>
    </>
  );
}
