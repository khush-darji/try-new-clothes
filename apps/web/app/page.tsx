import type { Metadata } from "next";
import Link from "next/link";

/** TNC-90: the landing page is public; everything else is noindex (root layout). */
export const metadata: Metadata = { robots: { index: true, follow: true } };

const steps = [
  { title: "1. Upload your photos", body: "Your face stays exactly as it is. Optional light makeup only." },
  { title: "2. Add a garment", body: "Upload a photo of the item or paste a product link." },
  { title: "3. See it on you", body: "Change pose if you like. Your body size is never altered." },
  { title: "4. Get matching pieces", body: "Bottoms, layers, shoes, hairstyles and accessories, with shop links." },
  { title: "5. Save the look", body: "Saved looks can be exported for AR and VR later." },
];

export default async function Home({ searchParams }: { searchParams: Promise<{ deleted?: string }> }) {
  const { deleted } = await searchParams;
  return (
    <>
      {deleted && (
        <p role="status" className="card">
          Your account and all your data have been deleted.
        </p>
      )}
      <h1>See it on you before you buy it.</h1>
      <p className="muted">Virtual try-on and outfit pairing, on web and mobile.</p>
      <div className="grid" style={{ margin: "24px 0" }}>
        {steps.map((s) => (
          <div key={s.title} className="card">
            <h3 style={{ marginTop: 0 }}>{s.title}</h3>
            <p className="muted">{s.body}</p>
          </div>
        ))}
      </div>
      <Link href="/try-on" className="btn" style={{ textDecoration: "none" }}>
        Start a try-on
      </Link>
    </>
  );
}
