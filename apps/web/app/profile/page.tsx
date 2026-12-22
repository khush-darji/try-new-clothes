"use client";

import { ApiError, type BodyProfile, type Usage } from "@tnc/shared";
import { useEffect, useState } from "react";
import { ModelViewer3D } from "@/components/ModelViewer3D";
import { useApi } from "@/lib/api";

type Field = "heightCm" | "chestCm" | "waistCm" | "hipCm";
const FIELDS: Array<{ key: Field; label: string; hint: string }> = [
  { key: "heightCm", label: "Height (cm)", hint: "50–272" },
  { key: "chestCm", label: "Chest (cm)", hint: "optional" },
  { key: "waistCm", label: "Waist (cm)", hint: "optional" },
  { key: "hipCm", label: "Hip (cm)", hint: "optional" },
];

const toForm = (p: BodyProfile): Record<Field, string> => ({
  heightCm: p.heightCm?.toString() ?? "",
  chestCm: p.measurements.chestCm?.toString() ?? "",
  waistCm: p.measurements.waistCm?.toString() ?? "",
  hipCm: p.measurements.hipCm?.toString() ?? "",
});
const num = (v: string) => (v.trim() === "" ? null : Number(v));

export default function ProfilePage() {
  const api = useApi();
  const [form, setForm] = useState<Record<Field, string>>({ heightCm: "", chestCm: "", waistCm: "", hipCm: "" });
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [shape, setShape] = useState<BodyProfile["shape"]>(null);
  const [shapeMsg, setShapeMsg] = useState<string | null>(null);
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [avatarMsg, setAvatarMsg] = useState<string | null>(null);

  // The avatar is a blob: URL held in memory only; free it when it's replaced or the page closes.
  useEffect(() => () => {
    if (avatarUrl) URL.revokeObjectURL(avatarUrl);
  }, [avatarUrl]);

  async function showAvatar() {
    setBusy(true);
    setAvatarMsg("Building your avatar…");
    try {
      const glb = await api.myAvatarGlb();
      setAvatarUrl(URL.createObjectURL(glb));
      setAvatarMsg(null);
    } catch (err) {
      setAvatarMsg(
        err instanceof ApiError && err.status === 422
          ? "Add a photo of yourself or your measurements first."
          : err instanceof ApiError && err.status === 403
            ? "Please accept photo processing first (see Privacy)."
            : "Your avatar is not available right now.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function fitShape() {
    setBusy(true);
    setShapeMsg(null);
    try {
      const p = await api.fitBodyShape();
      setShape(p.shape);
      setShapeMsg("Body shape fitted");
    } catch (err) {
      setShapeMsg(
        err instanceof ApiError && err.status === 422
          ? "Add a photo of yourself or your measurements first."
          : err instanceof ApiError && err.status === 403
            ? "Please accept photo processing first (see Privacy)."
            : "Could not fit your body shape right now.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteAccount() {
    setBusy(true);
    try {
      await api.deleteAccount();
      window.location.assign("/?deleted=1");
    } catch (err) {
      setError(String(err));
      setBusy(false);
    }
  }

  useEffect(() => {
    api.getBodyProfile().then((p) => { setForm(toForm(p)); setShape(p.shape); }).catch((e: unknown) => setError(String(e)));
  }, [api]);

  useEffect(() => {
    api.usage().then(setUsage).catch(() => setUsage(null));
  }, [api]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    setError(null);
    try {
      const saved = await api.saveBodyProfile({
        heightCm: num(form.heightCm),
        measurements: { chestCm: num(form.chestCm), waistCm: num(form.waistCm), hipCm: num(form.hipCm) },
      });
      setForm(toForm(saved));
      setShape(saved.shape);
      setStatus("Profile saved");
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? "Please check the values: height 50–272 cm, measurements 30–300 cm."
          : String(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" style={{ maxWidth: 520 }}>
      <h1 style={{ marginTop: 0 }}>My body profile</h1>
      <p className="muted">
        Optional. Try-on and AR use these to keep your size exactly as it is. We never change your body size or
        comment on it. If you leave them empty, your shape is estimated from your photos.
      </p>
      <form onSubmit={save}>
        {FIELDS.map((f) => (
          <div key={f.key}>
            <label htmlFor={f.key}>
              {f.label} <span className="muted">({f.hint})</span>
            </label>
            <input
              id={f.key}
              type="number"
              inputMode="decimal"
              step="0.1"
              value={form[f.key]}
              onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
            />
          </div>
        ))}
        <button className="btn" style={{ marginTop: 16 }} type="submit" disabled={busy}>
          {busy ? "Saving…" : "Save profile"}
        </button>
      </form>
      {status && <p role="status">{status}</p>}
      {error && (
        <p role="alert" style={{ color: "var(--accent)" }}>
          {error}
        </p>
      )}

      <section aria-labelledby="shape" style={{ marginTop: 32, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
        <h2 id="shape">My body shape</h2>
        <p className="muted">
          Estimated once from your default photo and measurements, then reused for poses and AR. It is refitted only
          when your photo or measurements change, and nothing else can change it.
        </p>
        <p data-testid="shape-state">
          {shape === null ? "Not fitted yet" : shape.stale ? "Out of date: your photo or measurements changed" : "Up to date"}
        </p>
        <button className="btn" type="button" onClick={fitShape} disabled={busy}>
          {shape === null || shape.stale ? "Fit my body shape" : "Refresh body shape"}
        </button>
        {shapeMsg && <p role="status">{shapeMsg}</p>}
      </section>

      <section aria-labelledby="avatar" style={{ marginTop: 32, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
        <h2 id="avatar">My 3D avatar</h2>
        <p className="muted">
          Built from your locked body shape, with your own face from your default photo. It is made on demand and not
          stored. View it in 3D, in AR on your phone, or in VR on a headset.
        </p>
        <button className="btn" type="button" onClick={() => void showAvatar()} disabled={busy}>
          {avatarUrl ? "Rebuild my avatar" : "Show my 3D avatar"}
        </button>
        {avatarMsg && <p role="status">{avatarMsg}</p>}
        {avatarUrl && <ModelViewer3D src={avatarUrl} alt="My 3D avatar" testId="avatar-viewer" />}
      </section>

      {usage && (
        <section aria-labelledby="usage" style={{ marginTop: 32, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
          <h2 id="usage">My usage</h2>
          <p className="muted">To keep things fast for everyone, try-ons and style suggestions have an hourly limit.</p>
          <ul>
            <li>
              Try-ons this hour: {usage.tryOn.usedLastHour} of {usage.tryOn.limitPerHour}
            </li>
            <li>
              Style suggestions this hour: {usage.suggestions.usedLastHour} of {usage.suggestions.limitPerHour}
            </li>
          </ul>
        </section>
      )}

      <section aria-labelledby="danger" style={{ marginTop: 32, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
        <h2 id="danger">Delete my account</h2>
        <p className="muted">
          Permanently deletes your photos, measurements, garments, try-ons, saved looks and AR/VR exports. This can&apos;t be undone.
        </p>
        {!confirmDelete ? (
          <button className="btn" onClick={() => setConfirmDelete(true)} disabled={busy}>Delete my account</button>
        ) : (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn" style={{ background: "#9b1c1c" }} onClick={deleteAccount} disabled={busy}>
              Yes, delete everything
            </button>
            <button className="btn" style={{ background: "var(--muted)" }} onClick={() => setConfirmDelete(false)}>Cancel</button>
          </div>
        )}
      </section>
    </div>
  );
}
