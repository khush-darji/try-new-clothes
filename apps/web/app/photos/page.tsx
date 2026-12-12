"use client";

import type { PersonPhoto } from "@tnc/shared";
import { useCallback, useEffect, useState } from "react";
import { safeImg, useApi } from "@/lib/api";

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/** TNC-12: upload several photos of yourself, pick the default for try-on, delete any. */
export default function PhotosPage() {
  const api = useApi();
  const [photos, setPhotos] = useState<PersonPhoto[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listPhotos().then(setPhotos).catch((e) => setError(String(e)));
  }, [api]);
  useEffect(load, [load]);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    setBusy(true);
    try {
      await action();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function add(file: File | undefined) {
    if (!file) return;
    if (!ACCEPTED.includes(file.type)) return setError("Upload a JPEG, PNG or WebP photo.");
    await run(() => api.uploadPhoto(file, file.type));
  }

  return (
    <>
      <h1>My photos</h1>
      <p className="muted">
        Add a few photos of yourself. Your default photo is the one we dress in try-on. Your face and body stay exactly as they are.
      </p>
      <section className="card" aria-labelledby="photo-tips" style={{ marginBottom: 16 }}>
        <h2 id="photo-tips" style={{ marginTop: 0 }}>For the best result</h2>
        <ul>
          <li>Full body, head to feet, standing straight</li>
          <li>Good, even light, and only you in the photo</li>
          <li>Fitted clothes, so we can see your shape (at least 256 px on each side)</li>
        </ul>
        <label htmlFor="my-photo">Add a photo of me</label>
        <input
          id="my-photo"
          type="file"
          accept={ACCEPTED.join(",")}
          disabled={busy}
          onChange={(e) => { void add(e.target.files?.[0]); e.target.value = ""; }}
        />
      </section>
      {error && <p role="alert" style={{ color: "var(--accent)" }}>{error}</p>}
      {photos?.length === 0 && <p className="muted">No photos yet. Add one above to start trying clothes on.</p>}
      <div className="grid">
        {photos?.map((p) => (
          <article key={p.id} className="card" aria-label={p.isDefault ? "Default photo" : "Photo"}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={safeImg(p.imageUrl)} alt="One of my photos" style={{ width: "100%", borderRadius: 8 }} />
            <p>{p.isDefault ? <strong>Default for try-on</strong> : <span className="muted">Not the default</span>}</p>
            {!p.isDefault && (
              <button type="button" disabled={busy} onClick={() => void run(() => api.makeDefaultPhoto(p.id))}>
                Use for try-on
              </button>
            )}{" "}
            <button type="button" disabled={busy} onClick={() => void run(() => api.deletePhoto(p.id))}>
              Delete
            </button>
          </article>
        ))}
      </div>
    </>
  );
}
