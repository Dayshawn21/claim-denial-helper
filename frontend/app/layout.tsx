import type { Metadata } from "next";
import { Archivo_Narrow, Courier_Prime, Public_Sans } from "next/font/google";
import Link from "next/link";
import { intakeEnabled } from "@/lib/intake";
import "./globals.css";

const sans = Public_Sans({ subsets: ["latin"], variable: "--font-sans", display: "swap" });
const label = Archivo_Narrow({ subsets: ["latin"], variable: "--font-label", display: "swap" });
const carbon = Courier_Prime({
  subsets: ["latin"],
  weight: ["400", "700"],
  variable: "--font-carbon",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Claim Denial Helper",
  description: "Replay saved denial decisions and the evidence behind them.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${label.variable} ${carbon.variable}`}>
      <body>
        <div className="shell">
          <aside className="rail">
            <Link href="/" className="brand">
              Claim Denial Helper
            </Link>
            <p className="brand-sub">Medicare CO-50 &middot; LCD L39240</p>
            <nav aria-label="Main">
              <Link href="/" className="nav-item">
                Cases
              </Link>
              <Link href="/runs" className="nav-item">
                All saved runs
              </Link>
              {intakeEnabled(process.env) && (
                <Link href="/intake" className="nav-item">
                  Local intake
                </Link>
              )}
            </nav>
            <p className="badge">Synthetic data only</p>
          </aside>
          <main>{children}</main>
        </div>
      </body>
    </html>
  );
}
