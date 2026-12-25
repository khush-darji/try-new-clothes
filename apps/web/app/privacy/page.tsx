import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy · Try New Clothes", robots: { index: true, follow: true } };

/** Privacy policy (TNC-14). Plain language; keep in sync with the providers actually used. */
export default function PrivacyPage() {
  return (
    <article className="card" style={{ maxWidth: 760 }}>
      <h1 style={{ marginTop: 0 }}>Privacy</h1>
      <p className="muted">Your photos, face and body measurements are sensitive. Here is exactly what we do with them.</p>

      <h2>What we store</h2>
      <ul>
        <li>Photos you upload of yourself and of garments</li>
        <li>Your optional body measurements (height, chest, waist, hip)</li>
        <li>Try-on results, saved looks and AR/VR exports</li>
        <li>Your email address, if you sign in</li>
      </ul>

      <h2>Who processes your photos</h2>
      <p>Only to produce what you ask for, and only after you agree on your first try-on:</p>
      <ul>
        <li><strong>Google Cloud Vertex AI</strong> renders the try-on (your photo + the garment image)</li>
        <li><strong>Anthropic Claude</strong> looks at the garment image to suggest matching pieces (not your photo)</li>
        <li><strong>Clerk</strong> handles sign-in (email and login only, no photos)</li>
        <li><strong>Sentry</strong> receives crash and error reports from the app, website and server, when enabled. Reports are scrubbed first: no photos, measurements, tokens, private links or account details</li>
      </ul>
      <p>We never sell your data or use your photos for advertising. Your face is never altered, and we never change or comment on your body size.</p>

      <h2>Your controls</h2>
      <ul>
        <li>Withdraw photo-processing consent at any time. Try-on stops until you agree again.</li>
        <li>
          <strong>Delete my account</strong> (on <a href="/profile">My profile</a>) permanently removes your photos,
          measurements, garments, try-ons, looks and exports.
        </li>
      </ul>

      <h2>Security</h2>
      <p>Photos are private to your account. Image data, signed links and login tokens are scrubbed from our logs.</p>
    </article>
  );
}
