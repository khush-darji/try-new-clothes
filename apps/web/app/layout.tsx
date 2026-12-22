import type { Metadata } from "next";
import Link from "next/link";
import { ClerkProvider } from "@clerk/nextjs";
import { AuthNav } from "@/components/AuthNav";
import { clerkEnabled } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Try New Clothes",
  description: "See clothes on you, get matching outfit suggestions, save looks for AR/VR.",
  // TNC-90: private by default. Only public pages (home, privacy) opt back in to indexing.
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const page = (
    <html lang="en">
      <body>
        <nav className="nav">
          <strong>Try New Clothes</strong>
          <Link href="/try-on">Try on</Link>
          <Link href="/wardrobe">My wardrobe</Link>
          <Link href="/photos">My photos</Link>
          <Link href="/looks">Saved looks</Link>
          <Link href="/profile">My profile</Link>
          <AuthNav />
        </nav>
        <main className="container">{children}</main>
        <footer className="container muted" style={{ fontSize: 14 }}>
          <Link href="/privacy">Privacy</Link>
        </footer>
      </body>
    </html>
  );
  return clerkEnabled ? <ClerkProvider>{page}</ClerkProvider> : page;
}
