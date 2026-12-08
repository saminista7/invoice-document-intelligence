import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Invoice Document Intelligence",
  description: "Upload invoices, check the extracted data and search past documents",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <Link href="/" className="brand">
            DocIntel
          </Link>
          <nav>
            <Link href="/">Documents</Link>
            <Link href="/invoices">Invoices</Link>
            <Link href="/search">Search</Link>
            <Link href="/cross-check">Cross-check</Link>
          </nav>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
