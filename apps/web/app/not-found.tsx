import Link from "next/link";

/** TNC-89: shown for any unknown URL (Next returns HTTP 404 with it). */
export default function NotFound() {
  return (
    <section className="card" style={{ maxWidth: 560, margin: "0 auto" }}>
      <h1 style={{ marginTop: 0 }}>We couldn&apos;t find that page</h1>
      <p className="muted">The link may be old or mistyped. Here are some places to go instead:</p>
      <nav aria-label="Suggested pages" style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <Link href="/">Home</Link>
        <Link href="/try-on">Try on</Link>
        <Link href="/wardrobe">My wardrobe</Link>
      </nav>
    </section>
  );
}
