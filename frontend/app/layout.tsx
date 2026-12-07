import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Claim Denial Helper",
  description: "Review a saved denial decision and the evidence behind it.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <header className="site">
          <Link href="/">Claim Denial Helper</Link>
          <span className="muted">Synthetic data only</span>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
