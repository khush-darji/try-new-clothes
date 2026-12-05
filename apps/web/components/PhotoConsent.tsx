"use client";

/** Shown before the first try-on: which AI providers process photos, with a link to the policy (TNC-14). */
export function PhotoConsent({ onAgree, onCancel, busy }: { onAgree: () => void; onCancel: () => void; busy: boolean }) {
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="consent-title" className="card"
      style={{ gridColumn: "1 / -1", borderColor: "var(--accent)" }}>
      <h2 id="consent-title" style={{ marginTop: 0 }}>Before your first try-on</h2>
      <p>To show the clothes on you, your photo and the garment image are processed by:</p>
      <ul>
        <li><strong>Google Cloud Vertex AI</strong>, which creates the try-on image</li>
        <li><strong>Anthropic Claude</strong>, which suggests matching pieces from the garment image</li>
      </ul>
      <p className="muted">
        Your face stays as it is and your body size never changes. Withdraw anytime or delete everything from My profile.{" "}
        <a href="/privacy">Read the privacy policy</a>.
      </p>
      <div style={{ display: "flex", gap: 8 }}>
        <button className="btn" onClick={onAgree} disabled={busy}>I agree</button>
        <button className="btn" style={{ background: "var(--muted)" }} onClick={onCancel} disabled={busy}>Not now</button>
      </div>
    </div>
  );
}
