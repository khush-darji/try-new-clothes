import type { SharedLook } from "@tnc/shared";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { safeImageUrl } from "@/lib/safe-image-url";

// TNC-36: public page behind a private link. Shows the render and item links only.
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function load(token: string): Promise<SharedLook | null> {
  const res = await fetch(`${API_URL}/shared/${encodeURIComponent(token)}`, { cache: "no-store" });
  return res.ok ? ((await res.json()) as SharedLook) : null;
}

type Props = { params: Promise<{ token: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const look = await load((await params).token);
  if (!look) return { title: "Look not available", robots: { index: false, follow: false } };
  const title = `${look.name} · Try New Clothes`;
  const description = `A look with ${look.items.length} ${look.items.length === 1 ? "piece" : "pieces"}`;
  return {
    title,
    description,
    robots: { index: false, follow: false },
    openGraph: { title, description, type: "website", images: look.imageUrl ? [look.imageUrl] : undefined },
    twitter: { card: look.imageUrl ? "summary_large_image" : "summary", title, description },
  };
}

export default async function SharedLookPage({ params }: Props) {
  const look = await load((await params).token);
  if (!look) notFound();
  return (
    <section className="card" style={{ maxWidth: 560, margin: "0 auto" }}>
      <h1 style={{ marginTop: 0 }}>{look.name}</h1>
      <p className="muted">
        {look.season === "all" ? "all seasons" : look.season}
        {look.occasion ? ` · ${look.occasion}` : ""}
      </p>
      {look.imageUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={safeImageUrl(look.imageUrl, API_URL) ?? undefined} alt={`${look.name}, shared look`} style={{ width: "100%", borderRadius: 8 }} />
      )}
      <h2>Items</h2>
      <ul>
        {look.items.map((g, i) => (
          <li key={i}>
            {g.title ?? "Untitled garment"} ({g.category})
            {g.price ? ` · ${g.price.amount} ${g.price.currency}` : ""}
            {g.productUrl && (
              <> · <a href={g.productUrl} target="_blank" rel="noreferrer">View in shop</a></>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
