import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Try New Clothes",
  description: "See clothes on you, get matching outfit suggestions, save looks for AR/VR.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <nav className="nav">
          <strong>Try New Clothes</strong>
          <Link href="/try-on">Try on</Link>
          <Link href="/looks">Saved looks</Link>
        </nav>
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
