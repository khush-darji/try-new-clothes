"use client";

import type { ExportVersion, LookDetail, Occasion, Pose, ShareState } from "@tnc/shared";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LookViewer } from "@/components/LookViewer";
import { PosePicker } from "@/components/PosePicker";
import { safeImg, useApi } from "@/lib/api";

const OCCASIONS: Occasion[] = ["casual", "work", "party", "sport", "formal", "travel"];

export default function LookPage() {
  const api = useApi();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [detail, setDetail] = useState<LookDetail | null>(null);
  const [name, setName] = useState("");
  const [occasion, setOccasion] = useState<Occasion | "">("");
  const [note, setNote] = useState("");
  const [pose, setPose] = useState<Pose>("original");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [share, setShare] = useState<ShareState | null>(null);
  const [exports, setExports] = useState<ExportVersion[]>([]);

  const show = (d: LookDetail) => {
    setDetail(d);
    setName(d.look.name);
    setOccasion(d.look.occasion ?? "");
    setNote(d.look.note ?? "");
  };
  useEffect(() => {
    api.getLook(id).then(show).catch((e: unknown) => setError(String(e)));
    api.getShare(id).then(setShare).catch(() => undefined);
    api.listExports(id).then(setExports).catch(() => undefined);
  }, [api, id]);

  // TNC-74: copy this look (private, no exports) and open the copy.
  async function duplicate() {
    setBusy(true);
    setError(null);
    try {
      const copy = await api.duplicateLook(id);
      router.push(`/looks/${copy.id}`);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  // TNC-39: queue an export, then poll until it is ready or failed.
  async function startExport() {
    setBusy(true);
    setError(null);
    try {
      let v = await api.startExport(id);
      setExports((list) => [v, ...list]);
      for (let i = 0; i < 60 && v.status === "pending"; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        v = await api.getExport(id, v.version);
      }
      setExports((list) => [v, ...list.filter((e) => e.version !== v.version)]);
      setStatus(v.status === "ready" ? "Export ready" : null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function toggleShare(on: boolean) {
    setBusy(true);
    setError(null);
    try {
      setShare(on ? await api.enableShare(id) : await api.revokeShare(id));
      setStatus(on ? "Link created" : "Link turned off");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function act(fn: () => Promise<LookDetail | void>, done: string) {
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const d = await fn();
      if (d) show(d);
      setStatus(done);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (error && !detail) return <p className="muted">{error}</p>;
  if (!detail) return <p className="muted">Loading…</p>;
  const { look, garments, tryOns } = detail;
  const latestReady = exports.find((e) => e.status === "ready" && e.glbUrl);

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)" }}>
      <section className="card">
        <p><Link href="/looks">← All looks</Link></p>
        <h1 style={{ marginTop: 0 }}>{look.name}</h1>
        <button className="btn" style={{ background: "var(--muted)" }} disabled={busy} aria-pressed={look.favourite}
          onClick={() => act(() => api.updateLook(id, { favourite: !look.favourite }), look.favourite ? "Removed from favourites" : "Added to favourites")}>
          {look.favourite ? "★ Favourite" : "☆ Favourite"}
        </button>
        <p className="muted">
          {look.season === "all" ? "all seasons" : look.season}
          {look.occasion ? ` · ${look.occasion}` : ""} · AR/VR export: {look.export?.status ?? "not started"}
        </p>
        <h2>Renders</h2>
        <p className="muted">Every render is kept, so you can compare poses side by side.</p>
        {tryOns.length === 0 && <p className="muted">No renders yet. Render one below.</p>}
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))" }}>
          {tryOns.map((r) => (
            <figure key={r.id} style={{ margin: 0 }}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={safeImg(r.imageUrl)} alt={`Render, pose ${r.request.pose}`} style={{ width: "100%", borderRadius: 8 }} />
              <figcaption className="muted">{r.request.pose}</figcaption>
            </figure>
          ))}
        </div>
        {latestReady && (
          <>
            <h2>3D and AR</h2>
            <LookViewer exp={latestReady} name={look.name} />
          </>
        )}
        <h2>Items</h2>
        <ul>
          {garments.map((g) => (
            <li key={g.id}>
              {g.title ?? "Untitled garment"} ({g.category})
              {g.price ? ` · ${g.price.amount} ${g.price.currency}` : ""}
              {g.productUrl && (
                <> · <a href={g.productUrl} target="_blank" rel="noreferrer">View in shop</a></>
              )}
            </li>
          ))}
        </ul>
      </section>

      <aside className="card">
        <h2 style={{ marginTop: 0 }}>Edit</h2>
        <label htmlFor="look-name">Name</label>
        <input id="look-name" value={name} onChange={(e) => setName(e.target.value)} />
        <label htmlFor="look-occasion">Occasion</label>
        <select id="look-occasion" value={occasion} onChange={(e) => setOccasion(e.target.value as Occasion | "")}>
          <option value="">None</option>
          {OCCASIONS.map((o) => <option key={o} value={o}>{o}</option>)}
        </select>
        <button className="btn" style={{ marginTop: 12 }} disabled={busy}
          onClick={() => act(() => api.updateLook(id, { name, occasion: occasion || null }), "Saved")}>
          Save changes
        </button>

        <h2>My note</h2>
        <p className="muted">Only you can see this. It is never on the shared link.</p>
        <label htmlFor="look-note">Note</label>
        <textarea id="look-note" rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        <button className="btn" style={{ marginTop: 8 }} disabled={busy}
          onClick={() => act(() => api.updateLook(id, { note }), "Note saved")}>
          Save note
        </button>

        <h2>Re-render</h2>
        <PosePicker name="look-pose" value={pose} onChange={setPose} />
        <button className="btn" style={{ marginTop: 12 }} disabled={busy}
          onClick={() => act(() => api.rerenderLook(id, pose), "New render added")}>
          {busy ? "Working…" : "Re-render with this pose"}
        </button>

        <h2>AR / VR export</h2>
        <p className="muted">A 3D model of you wearing this look. Download links are private and expire after a few minutes.</p>
        <button className="btn" disabled={busy} onClick={startExport}>Export for AR / VR</button>
        <ul aria-label="Exports" style={{ listStyle: "none", padding: 0 }}>
          {exports.map((e) => (
            <li key={e.version}>
              Version {e.version}: {e.status}
              {e.status === "ready" && e.glbUrl && (
                <> · <a href={e.glbUrl}>GLB (web, Android)</a> · <a href={e.usdzUrl ?? "#"}>USDZ (iPhone)</a></>
              )}
              {e.status === "failed" && e.error && <> · {e.error}</>}
            </li>
          ))}
        </ul>

        <h2>Share</h2>
        {!share?.enabled ? (
          <>
            <p className="muted">Sharing is off. Only you can see this look.</p>
            <button className="btn" disabled={busy} onClick={() => toggleShare(true)}>Create private link</button>
          </>
        ) : (
          <>
            <p className="muted">Anyone with this link sees the render and item links, nothing else.</p>
            <input aria-label="Private link" readOnly value={`${window.location.origin}${share.path}`}
              onFocus={(e) => e.currentTarget.select()} />
            <button className="btn" style={{ marginTop: 8, background: "var(--muted)" }} disabled={busy}
              onClick={() => toggleShare(false)}>Turn off link</button>
          </>
        )}

        <h2>Duplicate</h2>
        <button className="btn" disabled={busy} onClick={duplicate}>Duplicate look</button>

        <h2>Delete</h2>
        {!confirmDelete ? (
          <button className="btn" onClick={() => setConfirmDelete(true)}>Delete look</button>
        ) : (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn" style={{ background: "#9b1c1c" }} disabled={busy}
              onClick={async () => { await api.deleteLook(id); router.push("/looks"); }}>
              Yes, delete look
            </button>
            <button className="btn" style={{ background: "var(--muted)" }} onClick={() => setConfirmDelete(false)}>Cancel</button>
          </div>
        )}
        {status && <p role="status">{status}</p>}
        {error && <p role="alert" style={{ color: "var(--accent)" }}>{error}</p>}
      </aside>
    </div>
  );
}
