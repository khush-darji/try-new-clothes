"use client";

import { POSE_BODY_NOTE, POSE_OPTIONS, type Pose } from "@tnc/shared";

/** Simple stick-figure thumbnails, one per pose. */
function Thumb({ pose }: { pose: Pose }) {
  const common = { stroke: "currentColor", strokeWidth: 3, fill: "none", strokeLinecap: "round" as const };
  return (
    <svg viewBox="0 0 60 80" width="48" height="64" aria-hidden="true">
      <circle cx="30" cy="12" r="7" {...common} />
      {pose === "sitting" ? (
        <>
          <path d="M30 20 V46 H48 M30 46 V70 M48 46 V70" {...common} />
          <path d="M30 28 L18 40 M30 28 L44 38" {...common} />
        </>
      ) : pose === "walking" ? (
        <>
          <path d="M30 20 V46 L18 72 M30 46 L44 72" {...common} />
          <path d="M30 28 L16 42 M30 28 L46 40" {...common} />
        </>
      ) : pose === "standing-3q" ? (
        <>
          <path d="M30 20 V46 L24 72 M30 46 L38 72" {...common} />
          <path d="M30 28 L20 46 M30 28 L40 44" {...common} />
        </>
      ) : pose === "standing-front" ? (
        <>
          <path d="M30 20 V46 L22 72 M30 46 L38 72" {...common} />
          <path d="M30 28 L14 40 M30 28 L46 40" {...common} />
        </>
      ) : (
        <>
          <path d="M30 20 V46 L24 72 M30 46 L36 72" {...common} />
          <path d="M30 28 L22 48 M30 28 L38 48" {...common} strokeDasharray="1 5" />
        </>
      )}
    </svg>
  );
}

export function PosePicker({ value, onChange, name = "pose" }: { value: Pose; onChange: (p: Pose) => void; name?: string }) {
  return (
    <fieldset style={{ border: 0, padding: 0, margin: "8px 0" }}>
      <legend style={{ fontWeight: 600 }}>Pose</legend>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(96px, 1fr))", gap: 8 }}>
        {POSE_OPTIONS.map((o) => (
          <label key={o.value} style={{
            display: "grid", justifyItems: "center", gap: 4, padding: 8, borderRadius: 8, cursor: "pointer", textAlign: "center",
            border: `2px solid ${value === o.value ? "var(--accent)" : "var(--border, #e7e2da)"}`,
          }}>
            <input type="radio" name={name} value={o.value} checked={value === o.value}
              onChange={() => onChange(o.value)} style={{ position: "absolute", opacity: 0, width: 1, height: 1 }} />
            <Thumb pose={o.value} />
            <span style={{ fontSize: 13 }}>{o.label}</span>
          </label>
        ))}
      </div>
      <p className="muted" style={{ fontSize: 13 }}>{POSE_BODY_NOTE}</p>
    </fieldset>
  );
}
